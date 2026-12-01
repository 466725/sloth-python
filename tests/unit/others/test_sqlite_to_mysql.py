"""Offline migration tests: SQLite data paths and MySQL dialect DDL."""

import json
import sqlite3
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError, OperationalError

from utils.data_base.sqlite_to_mysql import (
    MigrationError,
    _canonical,
    build_migration_plan,
    copy_data,
    create_mysql_schema,
    main,
    migrate_sqlite_to_mysql,
    open_sqlite_snapshot,
    validate_data,
    validate_schema,
)


@pytest.fixture
def snapshot(tmp_path):
    path = tmp_path / "snapshot.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            "CREATE TABLE parents (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR(100) NOT NULL UNIQUE);"
            "CREATE TABLE children (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parents(id), "
            "payload TEXT, data BLOB, created_at DATETIME, active BOOLEAN);"
            "CREATE INDEX ix_parent ON children(parent_id);"
            "INSERT INTO parents VALUES (1, '中文'), (2, 'Ada'), (99, 'deleted');"
            "DELETE FROM parents WHERE id=99;"
            "INSERT INTO children VALUES (0, 1, 'first', X'00FF', '2026-01-01 01:02:03.123456', 1);"
            "INSERT INTO children VALUES (2, 2, NULL, NULL, NULL, 0);"
        )
    return path


@pytest.fixture
def destination():
    engine = create_engine("sqlite://")
    try:
        with engine.connect() as connection:
            yield connection
    finally:
        engine.dispose()


def _create_offline_destination(plan, target):
    """Keep the original SQLite DDL for offline data-transfer tests."""
    plan.source.create_all(target)
    target.commit()


def test_mysql_ddl_preserves_schema_and_deleted_sequence_high_watermark(snapshot):
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        ddl = "\n".join(plan.ddl())
    assert "AUTO_INCREMENT=100" in ddl
    assert "FOREIGN KEY(parent_id) REFERENCES parents (id)" in ddl
    assert "CREATE INDEX ix_parent" in ddl
    assert "UNIQUE (name)" in ddl
    assert "LONGTEXT" in ddl
    assert "LONGBLOB" in ddl
    assert "DATETIME(6)" in ddl
    assert "utf8mb4_0900_bin" in ddl
    assert "ENGINE=InnoDB" in ddl


def test_read_only_source_is_not_created_or_modified(snapshot, tmp_path):
    before = snapshot.read_bytes()
    with open_sqlite_snapshot(snapshot) as source:
        with pytest.raises(OperationalError):
            source.execute(text("DELETE FROM parents"))
    assert snapshot.read_bytes() == before
    with pytest.raises(FileNotFoundError):
        with open_sqlite_snapshot(tmp_path / "missing.sqlite"):
            pytest.fail("A missing source should never be created")


def test_copy_and_validate_all_values_in_batches(snapshot, destination):
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        _create_offline_destination(plan, destination)
        with destination.begin():
            assert copy_data(source, destination, plan, batch_size=1) == {
                "parents": 2,
                "children": 2,
            }
            assert validate_data(source, destination, plan, batch_size=1) == {
                "parents": 2,
                "children": 2,
            }
        assert destination.scalar(text("SELECT MIN(id) FROM children")) == 0
        assert destination.scalar(text("SELECT name FROM parents WHERE id=1")) == "中文"


def test_validation_detects_changed_values_with_unchanged_counts(snapshot, destination):
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        _create_offline_destination(plan, destination)
        with pytest.raises(MigrationError, match="content differs"):
            with destination.begin():
                copy_data(source, destination, plan)
                destination.execute(text("UPDATE parents SET name='changed' WHERE id=1"))
                validate_data(source, destination, plan)
        assert destination.scalar(text("SELECT COUNT(*) FROM parents")) == 0


def test_copy_failure_rolls_back_earlier_batches(snapshot, destination):
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        _create_offline_destination(plan, destination)
        destination.execute(text("INSERT INTO parents VALUES (2, 'existing')"))
        destination.commit()
        with pytest.raises(IntegrityError):
            with destination.begin():
                copy_data(source, destination, plan, batch_size=1)
        assert destination.scalar(text("SELECT COUNT(*) FROM parents")) == 1


def test_validation_checks_duplicate_multiplicity(tmp_path, destination):
    path = tmp_path / "duplicates.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            "CREATE TABLE items(value TEXT); INSERT INTO items VALUES ('a'), ('a'), ('b');"
        )
    with open_sqlite_snapshot(path) as source:
        plan = build_migration_plan(source)
        _create_offline_destination(plan, destination)
        copy_data(source, destination, plan)
        destination.execute(text("UPDATE items SET value='b' WHERE rowid=1"))
        with pytest.raises(MigrationError, match="content differs"):
            validate_data(source, destination, plan, batch_size=1)


@pytest.mark.parametrize(
    ("ddl", "message"),
    [
        ("CREATE TRIGGER t AFTER INSERT ON parents BEGIN SELECT 1; END;", "triggers"),
        ("CREATE INDEX ix_partial ON parents(name) WHERE name IS NOT NULL", "partial"),
        ("CREATE INDEX ix_collation ON parents(name COLLATE NOCASE)", "collated"),
        ("CREATE TABLE generated (id INT, other INT GENERATED ALWAYS AS (id+1))", "generated"),
        ("CREATE TABLE defaults (value INT DEFAULT (abs(-1)))", "default"),
        ("CREATE TABLE checked (id INT CHECK (id > 0))", "CHECK checked.0"),
        ("CREATE TABLE long_url (url VARCHAR(1000) UNIQUE)", "3072-byte"),
        ("CREATE TABLE text_key (value TEXT UNIQUE)", "unbounded text"),
    ],
)
def test_unsupported_schema_stops_before_writing(snapshot, ddl, message):
    with sqlite3.connect(snapshot) as connection:
        connection.execute(ddl)
    with open_sqlite_snapshot(snapshot) as source:
        with pytest.raises(MigrationError, match=message):
            build_migration_plan(source)


def test_reviewed_lengths_and_check_expressions(snapshot):
    with sqlite3.connect(snapshot) as connection:
        connection.executescript(
            "CREATE TABLE links (url VARCHAR(1000) UNIQUE, score INT CHECK (score>=0));"
            "INSERT INTO links VALUES ('https://example.test', 1);"
        )
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(
            source, column_lengths={"links.url": 700}, checks={"links.0": "score >= 0"}
        )
        assert "VARCHAR(700)" in "\n".join(plan.ddl())
        assert "CHECK (score >= 0)" in "\n".join(plan.ddl())
        with pytest.raises(MigrationError, match="exceeds target length"):
            build_migration_plan(
                source,
                column_lengths={"parents.name": 1, "links.url": 700},
                checks={"links.0": "score >= 0"},
            )


def test_views_require_reviewed_sql_and_are_validated(snapshot, destination):
    with sqlite3.connect(snapshot) as connection:
        connection.execute("CREATE VIEW names AS SELECT id, name FROM parents")
    with open_sqlite_snapshot(snapshot) as source:
        with pytest.raises(MigrationError, match="exactly these views"):
            build_migration_plan(source)
        plan = build_migration_plan(source, views={"names": "SELECT id, name FROM parents"})
        _create_offline_destination(plan, destination)
        destination.execute(text("CREATE VIEW names AS SELECT id, name FROM parents"))
        copy_data(source, destination, plan)
        assert validate_data(source, destination, plan)["names"] == 2
        destination.execute(text("DROP VIEW names"))
        destination.execute(
            text("CREATE VIEW names AS SELECT id, name AS different_name FROM parents")
        )
        with pytest.raises(MigrationError, match="columns differ"):
            validate_data(source, destination, plan)


def test_destination_requires_mysql_and_clean_transaction(snapshot, destination):
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        with pytest.raises(MigrationError, match="Destination must be MySQL"):
            create_mysql_schema(destination, plan)
    destination.begin()
    with pytest.raises(MigrationError, match="active transaction"):
        migrate_sqlite_to_mysql(snapshot, destination)


def test_schema_validation_detects_missing_index(snapshot, destination):
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        _create_offline_destination(plan, destination)
        # SQLite reports INTEGER PRIMARY KEY as nullable; the target MySQL plan does not.
        for table in plan.target.tables.values():
            for column in table.primary_key.columns:
                column.nullable = True
        validate_schema(destination, plan)
        destination.execute(text("DROP INDEX ix_parent"))
        with pytest.raises(MigrationError, match="missing indexes"):
            validate_schema(destination, plan)


def test_canonical_numeric_values_do_not_round_large_decimals():
    assert _canonical(Decimal("123456789012345678901234567890.1")) != _canonical(
        Decimal("123456789012345678901234567890.2")
    )
    assert _canonical(1) == _canonical(1.0) == _canonical(Decimal("1.000"))
    assert _canonical("1") != _canonical(1)
    assert _canonical(datetime(2026, 1, 1, microsecond=123456)) == [
        "datetime",
        "2026-01-01T00:00:00.123456",
    ]


def test_mysql_float_precision_is_preserved_in_validation(snapshot):
    with sqlite3.connect(snapshot) as connection:
        connection.execute("CREATE TABLE metrics (value FLOAT)")
        connection.execute("INSERT INTO metrics VALUES (?)", (0.12345678901234567,))
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        value = source.exec_driver_sql("SELECT value FROM metrics").scalar_one()
        target_type = plan.target.tables["metrics"].c.value.type
        processor = target_type.result_processor(mysql.dialect(), None)
        returned = processor(value) if processor else value
        assert _canonical(returned) == _canonical(value)


def test_cli_dry_run_never_connects_to_mysql(snapshot, capsys):
    with patch("utils.data_base.sqlite_to_mysql.connect_mysql") as connect:
        assert main([str(snapshot)]) == 0
    connect.assert_not_called()
    assert "CREATE TABLE parents" in capsys.readouterr().out


def test_cli_rejects_bad_override_document(snapshot, tmp_path):
    path = tmp_path / "overrides.json"
    path.write_text(json.dumps({"views": []}), encoding="utf-8")
    assert main([str(snapshot), "--overrides", str(path)]) == 1


@pytest.mark.parametrize(
    ("ddl", "message"),
    [
        ("CREATE TABLE flags (active BOOLEAN); INSERT INTO flags VALUES (2);", "BOOLEAN"),
        (
            "CREATE TABLE prices (value NUMERIC(10,2)); INSERT INTO prices VALUES (1.234);",
            "rounded",
        ),
        ("CREATE TABLE prices (value NUMERIC);", "precision"),
    ],
)
def test_source_type_coercions_are_not_silently_copied(snapshot, ddl, message):
    with sqlite3.connect(snapshot) as connection:
        connection.executescript(ddl)
    with open_sqlite_snapshot(snapshot) as source:
        with pytest.raises(MigrationError, match=message):
            build_migration_plan(source)


def test_large_text_defaults_compile_as_mysql_expressions(snapshot):
    with sqlite3.connect(snapshot) as connection:
        connection.execute("CREATE TABLE defaults (value TEXT DEFAULT 'empty')")
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        assert "LONGTEXT DEFAULT ('empty')" in "\n".join(plan.ddl())
        assert str(plan.source.tables["defaults"].c.value.server_default.arg) == "'empty'"


@pytest.mark.parametrize(
    ("version", "tables", "foreign_keys", "mode", "message"),
    [
        ((5, 7, 44), [], 1, "STRICT_TRANS_TABLES", "8.0.16"),
        ((8, 0, 35), ["existing"], 1, "STRICT_TRANS_TABLES", "must be empty"),
        ((8, 0, 35), [], 0, "STRICT_TRANS_TABLES", "foreign_key_checks"),
        ((8, 0, 35), [], 1, "", "strict SQL mode"),
        ((8, 0, 35), [], 1, "STRICT_TRANS_TABLES", None),
    ],
)
def test_mysql_creation_safety_preflight(snapshot, version, tables, foreign_keys, mode, message):
    target = Mock(spec=Connection)
    target.in_transaction.return_value = False
    target.dialect = mysql.dialect()
    target.dialect.server_version_info = version
    inspector = Mock()
    inspector.get_table_names.return_value = tables
    inspector.get_view_names.return_value = []
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        with (
            patch("utils.data_base.sqlite_to_mysql.inspect", return_value=inspector),
            patch("utils.data_base.sqlite_to_mysql.fetch_value", side_effect=[foreign_keys, mode]),
            patch.object(plan.target, "create_all") as create,
        ):
            if message:
                with pytest.raises(MigrationError, match=message):
                    create_mysql_schema(target, plan)
                create.assert_not_called()
                target.execute.assert_not_called()
            else:
                create_mysql_schema(target, plan)
                create.assert_called_once_with(target, checkfirst=False)
                assert "NO_AUTO_VALUE_ON_ZERO" in target.execute.call_args.args[1]["modes"]


def test_orchestration_rolls_back_on_validation_failure(snapshot, destination):
    with open_sqlite_snapshot(snapshot) as source:
        plan = build_migration_plan(source)
        _create_offline_destination(plan, destination)
    with (
        patch("utils.data_base.sqlite_to_mysql.create_mysql_schema"),
        patch("utils.data_base.sqlite_to_mysql.validate_schema"),
        patch(
            "utils.data_base.sqlite_to_mysql.validate_data",
            side_effect=MigrationError("changed data"),
        ),
        pytest.raises(MigrationError, match="changed data"),
    ):
        migrate_sqlite_to_mysql(snapshot, destination)
    assert destination.scalar(text("SELECT COUNT(*) FROM parents")) == 0
