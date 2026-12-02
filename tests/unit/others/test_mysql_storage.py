"""Offline coverage for MySQL configuration, schema and atomic writes."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import OperationalError
from sqlalchemy.schema import CreateIndex, CreateTable

from ai_stock.config import Config, resolve_database_url
from ai_stock.storage import Base, DatabaseManager


def test_mysql_url_takes_precedence_without_creating_sqlite_directory(tmp_path):
    directory = tmp_path / "unused"
    url = "mysql+mysqlconnector://test:synthetic-password@localhost/dsa_test?charset=utf8mb4"
    config = Config(database_url=url, database_path=str(directory / "unused.db"))
    assert config.get_db_url() == url
    assert not directory.exists()
    assert "synthetic-password" not in repr(config)


def test_docker_url_uses_runtime_env_file_even_without_compose_interpolation():
    values = {
        "DATABASE_URL": "mysql+mysqlconnector://test:placeholder@localhost/dsa",
        "DOCKER_DATABASE_URL": "mysql+mysqlconnector://test:placeholder@mysql/dsa",
    }
    assert resolve_database_url(values) == values["DATABASE_URL"]
    values["DSA_IN_DOCKER"] = "true"
    assert resolve_database_url(values) == values["DOCKER_DATABASE_URL"]
    values.pop("DATABASE_URL")
    assert resolve_database_url(values) == values["DOCKER_DATABASE_URL"]


@pytest.mark.parametrize(
    "url",
    ["not-a-url", "postgresql://test:synthetic-password@localhost/test", "mysql+mysqlconnector://"],
)
def test_invalid_database_url_never_falls_back_to_sqlite(url, tmp_path):
    directory = tmp_path / "unused"
    config = Config(database_url=url, database_path=str(directory / "unused.db"))
    with pytest.raises(ValueError) as error:
        config.get_db_url()
    assert "synthetic-password" not in str(error.value)
    assert not directory.exists()


def test_mysql_schema_preserves_migrated_types_and_index_budget():
    dialect = mysql.dialect()
    ddl = "\n".join(
        str(CreateTable(table).compile(dialect=dialect)) for table in Base.metadata.sorted_tables
    )
    for table in Base.metadata.tables.values():
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect))
    assert "LONGTEXT" in ddl
    assert "DOUBLE" in ddl
    assert "DATETIME(6)" in ddl
    assert "BIGINT" in ddl
    assert "utf8mb4_0900_bin" in ddl
    for name in ("news_intel", "intelligence_items"):
        assert Base.metadata.tables[name].c.url.type.dialect_impl(dialect).length == 600
        assert Base.metadata.tables[name].c.url.type.length == 1000
    assert not Base.metadata.tables["stock_daily"].c.close.type.dialect_impl(dialect).asdecimal


@pytest.fixture
def db(mysql_db_url):
    DatabaseManager.reset_instance()
    with patch("ai_stock.storage.get_config", return_value=Config()):
        instance = DatabaseManager(mysql_db_url)
    try:
        yield instance
    finally:
        DatabaseManager.reset_instance()


def test_mysql_conversation_writes_use_duplicate_key_syntax(db):
    db._is_mysql_engine = True
    session = MagicMock()
    session.get.return_value = None
    session.execute.return_value.scalar.return_value = None
    session.execute.return_value.scalar_one.return_value = "test-session"
    with (
        patch.object(db, "session_scope") as scope,
        patch.object(db, "_trim_analysis_conversation"),
    ):
        scope.return_value.__enter__.return_value = session
        assert db.resolve_analysis_conversation("600519", "default", ["test"]) == "test-session"
        db.upsert_conversation_summary("test-session", "summary", 1, 2, 3)
    statements = [
        str(call.args[0].compile(dialect=mysql.dialect()))
        for call in session.execute.call_args_list
    ]
    assert sum("ON DUPLICATE KEY UPDATE" in statement for statement in statements) == 2
    assert not any("ON CONFLICT" in statement for statement in statements)


def test_mysql_deadlock_retries_the_whole_transaction(db):
    db._is_sqlite_engine = False
    db._is_mysql_engine = True
    sessions = [Mock(), Mock()]
    deadlock = OperationalError("write", {}, SimpleNamespace(errno=1213))
    operation = Mock(side_effect=[deadlock, 42])
    with (
        patch.object(db, "get_session", side_effect=sessions),
        patch("ai_stock.storage.time.sleep"),
    ):
        assert db._run_write_transaction("mysql-test", operation) == 42
    sessions[0].rollback.assert_called_once()
    sessions[0].close.assert_called_once()
    sessions[1].commit.assert_called_once()
    sessions[1].close.assert_called_once()
