"""Inspect, migrate, and validate a SQLite snapshot against an empty MySQL database.

Run with ``python -m utils.data_base.sqlite_to_mysql --help``.
This does not change DSA's runtime database configuration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import re
import sqlite3
import warnings
from collections import Counter
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    Time,
    UniqueConstraint,
    create_engine,
    func,
    inspect,
    select,
    text,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SAWarning, SQLAlchemyError
from sqlalchemy.schema import CreateIndex, CreateTable, DefaultClause

from utils.data_base.sqlalchemy_wrapper import connect_mysql, fetch_value

logger = logging.getLogger(__name__)


class MigrationError(ValueError):
    """The source, target, or copied data cannot be migrated safely."""


@dataclass
class MigrationPlan:
    """Reflected source schema and reviewed MySQL equivalents."""

    source: MetaData
    target: MetaData
    views: dict[str, str]

    def ddl(self) -> list[str]:
        """Return MySQL DDL without connecting to a MySQL server."""
        dialect = mysql.dialect()
        statements = []
        for table in self.target.sorted_tables:
            statements.append(str(CreateTable(table).compile(dialect=dialect)).strip())
            statements.extend(
                str(CreateIndex(index).compile(dialect=dialect))
                for index in sorted(table.indexes, key=lambda item: item.name or "")
            )
        quote = dialect.identifier_preparer.quote_identifier
        statements.extend(f"CREATE VIEW {quote(name)} AS {sql}" for name, sql in self.views.items())
        return statements


@contextmanager
def open_sqlite_snapshot(path: str | Path) -> Generator[Connection]:
    """Open an existing snapshot read-only and hold one explicit read transaction."""
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise MigrationError("SQLite source must be an existing database file")
    uri = f"{path.as_uri()}?mode=ro"
    engine = create_engine(
        "sqlite://",
        creator=lambda: sqlite3.connect(uri, uri=True),
        hide_parameters=True,
    )
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA query_only=ON")
            connection.exec_driver_sql("BEGIN")
            if fetch_value(connection, "PRAGMA integrity_check") != "ok":
                raise MigrationError("SQLite integrity check failed")
            with connection.exec_driver_sql("PRAGMA foreign_key_check") as result:
                if result.first() is not None:
                    raise MigrationError("SQLite contains foreign-key violations")
            yield connection
    finally:
        engine.dispose()


def build_migration_plan(
    source: Connection,
    *,
    views: Mapping[str, str] | None = None,
    column_lengths: Mapping[str, int] | None = None,
    checks: Mapping[str, str] | None = None,
) -> MigrationPlan:
    """Reflect tables and preflight MySQL compatibility before creating anything.

    Views require reviewed SELECT definitions, in dependency order. CHECK
    expressions require reviewed replacements keyed by ``table.index`` (zero
    based in inspector order). Column length changes are explicit, not inferred.
    """
    if source.dialect.name != "sqlite":
        raise MigrationError("Source must be SQLite")
    for label, overrides in (
        ("views", views),
        ("column_lengths", column_lengths),
        ("checks", checks),
    ):
        if overrides is not None and not isinstance(overrides, Mapping):
            raise MigrationError(f"{label} overrides must be an object")
    inspector = inspect(source)
    tables = inspector.get_table_names()
    view_names = set(inspector.get_view_names())
    view_sql = dict(views or {})
    if set(view_sql) != view_names:
        raise MigrationError(
            f"Provide reviewed MySQL SELECT definitions for exactly these views: {sorted(view_names)}"
        )
    for name, sql in view_sql.items():
        if (
            not isinstance(sql, str)
            or not re.match(r"^\s*(SELECT|WITH)\b", sql, re.IGNORECASE)
            or ";" in sql
        ):
            raise MigrationError(
                f"View {name}: provide a single SELECT/WITH query without semicolons"
            )
    with source.exec_driver_sql("SELECT name FROM sqlite_master WHERE type = 'trigger'") as result:
        if result.first():
            raise MigrationError("SQLite triggers require a separate reviewed migration")
    unique_columns: dict[str, list[tuple[str, ...]]] = {}
    for name in tables:
        quoted = source.dialect.identifier_preparer.quote_identifier(name)
        ddl = source.execute(
            text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :name"),
            {"name": name},
        ).scalar_one()
        if re.search(r"\b(VIRTUAL|COLLATE)\b|\bON\s+CONFLICT\b", ddl or "", re.IGNORECASE):
            raise MigrationError(
                f"Table {name}: virtual tables, explicit collations and conflict policies require manual migration"
            )
        for index in inspector.get_indexes(name):
            if index.get("dialect_options", {}).get("sqlite_where") is not None:
                raise MigrationError(f"Table {name}: partial indexes require manual migration")
        with source.exec_driver_sql(f"PRAGMA table_xinfo({quoted})") as result:
            if any(row[6] != 0 for row in result):
                raise MigrationError(f"Table {name}: generated columns require manual migration")
        with source.exec_driver_sql(f"PRAGMA index_list({quoted})") as result:
            index_names = [(row[1], row[3]) for row in result]
        unique_columns[name] = []
        for index_name, origin in index_names:
            index_quote = source.dialect.identifier_preparer.quote_identifier(index_name)
            with source.exec_driver_sql(f"PRAGMA index_xinfo({index_quote})") as result:
                indexed = []
                for row in result:
                    if row[5] and (row[1] < 0 or row[3] or row[4] != "BINARY"):
                        raise MigrationError(
                            f"Table {name}: expression, descending, or collated indexes require manual migration"
                        )
                    if row[5]:
                        indexed.append(row[2])
                if origin == "u":
                    unique_columns[name].append(tuple(indexed))

    metadata = MetaData()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", SAWarning)
            metadata.reflect(source, only=tables)
            list(metadata.sorted_tables)
    except SAWarning as exc:
        raise MigrationError("Schema reflection was incomplete or foreign keys are cyclic") from exc
    for table in metadata.tables.values():
        reflected_unique = {
            tuple(constraint.columns.keys())
            for constraint in table.constraints
            if isinstance(constraint, UniqueConstraint)
        }
        for columns in unique_columns[table.name]:
            if columns not in reflected_unique:
                table.append_constraint(UniqueConstraint(*columns))
        _check_source_values(source, table)
    target = MetaData()
    lengths = dict(column_lengths or {})
    check_sql = dict(checks or {})
    used_lengths: set[str] = set()
    used_checks: set[str] = set()
    sequences = {}
    if source.scalar(text("SELECT count(*) FROM sqlite_master WHERE name = 'sqlite_sequence'")):
        with source.exec_driver_sql("SELECT name, seq FROM sqlite_sequence") as result:
            sequences = {row[0]: row[1] for row in result}
    for original in metadata.sorted_tables:
        table = original.to_metadata(target)
        table.dialect_options["mysql"].update(
            engine="InnoDB", charset="utf8mb4", collate="utf8mb4_0900_bin"
        )
        if sequences.get(table.name):
            table.dialect_options["mysql"]["auto_increment"] = str(int(sequences[table.name]) + 1)
        for column in table.columns:
            key = f"{table.name}.{column.name}"
            if column.computed is not None:
                raise MigrationError(f"Column {key}: generated columns require manual migration")
            if isinstance(column.type, Text):
                column.type = mysql.LONGTEXT()
            elif isinstance(column.type, LargeBinary):
                column.type = mysql.LONGBLOB()
            elif isinstance(column.type, Integer):
                column.type = BigInteger()
            elif isinstance(column.type, Float):
                column.type = mysql.DOUBLE(asdecimal=False)
            elif isinstance(column.type, DateTime):
                column.type = mysql.DATETIME(fsp=6)
            elif isinstance(column.type, Time):
                column.type = mysql.TIME(fsp=6)
            elif not isinstance(column.type, (String, Boolean, Numeric, Date)):
                raise MigrationError(f"Column {key}: unsupported SQLite type {column.type}")
            if isinstance(column.type, String) and not isinstance(
                column.type, (Text, mysql.LONGTEXT)
            ):
                if key in lengths:
                    length = lengths[key]
                    if isinstance(length, bool) or not isinstance(length, int) or length < 1:
                        raise MigrationError(f"Column {key}: length must be a positive integer")
                    column.type = String(length)
                    used_lengths.add(key)
                elif not column.type.length:
                    column.type = mysql.LONGTEXT()
            if column.primary_key:
                column.nullable = False
            if (
                isinstance(column.type, String)
                and not isinstance(column.type, Text)
                and column.type.length
            ):
                longest = source.scalar(select(func.max(func.length(original.c[column.name]))))
                if longest is not None and longest > column.type.length:
                    raise MigrationError(f"Column {key}: source data exceeds target length")
            if column.server_default is not None:
                default = str(column.server_default.arg).strip()
                if "\\" in default or not re.fullmatch(
                    r"(?:NULL|TRUE|FALSE|CURRENT_TIMESTAMP(?:\(\))?|[-+]?\d+(?:\.\d+)?|'(?:[^']|'')*')",
                    default,
                    re.IGNORECASE,
                ):
                    raise MigrationError(
                        f"Column {key}: default expression requires manual translation"
                    )
                if isinstance(column.type, (Text, LargeBinary, mysql.LONGTEXT, mysql.LONGBLOB)):
                    column.server_default = DefaultClause(text(f"({default})"))
        original_checks = inspector.get_check_constraints(table.name)
        for constraint in list(table.constraints):
            if isinstance(constraint, CheckConstraint):
                table.constraints.remove(constraint)
        for index, constraint in enumerate(original_checks):
            key = f"{table.name}.{index}"
            if key not in check_sql:
                raise MigrationError(
                    f"CHECK {key}: supply reviewed MySQL SQL for {constraint['sqltext']}"
                )
            if (
                not isinstance(check_sql[key], str)
                or not check_sql[key].strip()
                or ";" in check_sql[key]
            ):
                raise MigrationError(f"CHECK {key}: provide one reviewed SQL expression")
            table.append_constraint(
                CheckConstraint(check_sql[key], name=f"ck_{table.name}_{index}")
            )
            used_checks.add(key)
        for constraint in table.foreign_key_constraints:
            if constraint.deferrable or constraint.initially:
                raise MigrationError(
                    f"Table {table.name}: deferred foreign keys are unsupported by MySQL"
                )
            if constraint.ondelete == "SET DEFAULT" or constraint.onupdate == "SET DEFAULT":
                raise MigrationError(
                    f"Table {table.name}: SET DEFAULT foreign keys are unsupported by InnoDB"
                )
            constraint.name = None
        _check_index_sizes(table)
    if used_lengths != set(lengths) or used_checks != set(check_sql):
        raise MigrationError("Unused column_lengths or checks override; check table/column names")
    plan = MigrationPlan(metadata, target, view_sql)
    plan.ddl()
    return plan


def _check_source_values(source: Connection, table: Table) -> None:
    """Reject SQLite values that SQLAlchemy would coerce before validation."""
    for column in table.columns:
        key = f"{table.name}.{column.name}"
        if column.primary_key and source.scalar(
            select(func.count()).select_from(table).where(column.is_(None))
        ):
            raise MigrationError(f"Column {key}: MySQL primary keys cannot contain NULL")
        numeric = isinstance(column.type, Numeric) and not isinstance(column.type, Float)
        if numeric:
            precision, scale = column.type.precision, column.type.scale
            if (
                precision is None
                or scale is None
                or not 0 <= scale <= min(precision, 30)
                or not 1 <= precision <= 65
            ):
                raise MigrationError(
                    f"Column {key}: NUMERIC requires explicit MySQL-compatible precision and scale"
                )
        if not (numeric or isinstance(column.type, Boolean)):
            continue
        quote = source.dialect.identifier_preparer.quote_identifier
        processor = column.type.dialect_impl(source.dialect).result_processor(source.dialect, None)
        with source.exec_driver_sql(
            f"SELECT {quote(column.name)} FROM {quote(table.name)}"
        ) as result:
            for batch in result.partitions(1000):
                for (value,) in batch:
                    if value is None:
                        continue
                    if isinstance(column.type, Boolean):
                        if not isinstance(value, int) or value not in (0, 1):
                            raise MigrationError(
                                f"Column {key}: BOOLEAN contains values other than 0/1/NULL"
                            )
                    elif not isinstance(value, (int, float)) or (
                        processor is not None and _canonical(value) != _canonical(processor(value))
                    ):
                        raise MigrationError(
                            f"Column {key}: NUMERIC data would be coerced or rounded"
                        )


def _check_index_sizes(table: Table) -> None:
    keys = [list(table.primary_key.columns)]
    keys.extend(
        list(constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    )
    keys.extend(list(index.columns) for index in table.indexes)
    keys.extend(list(constraint.columns) for constraint in table.foreign_key_constraints)
    for columns in keys:
        size = 0
        for column in columns:
            if isinstance(column.type, (Text, LargeBinary, mysql.LONGTEXT, mysql.LONGBLOB)):
                raise MigrationError(
                    f"Index on {table.name}.{column.name}: unbounded text/binary keys require manual design"
                )
            if isinstance(column.type, String):
                size += (column.type.length or 0) * 4
            else:
                size += 16
        if size > 3072:
            raise MigrationError(
                f"Table {table.name}: index {','.join(column.name for column in columns)} "
                "exceeds the conservative 3072-byte InnoDB limit; supply reviewed column_lengths "
                "or redesign the index (no prefix truncation is performed)"
            )


def create_mysql_schema(target: Connection, plan: MigrationPlan) -> None:
    """Create tables, indexes, constraints and reviewed views in an empty schema."""
    if target.dialect.name != "mysql":
        raise MigrationError("Destination must be MySQL 8.0.16 or later")
    if target.in_transaction():
        raise MigrationError("Destination connection must not have an active transaction")
    version = target.dialect.server_version_info
    if not version or version < (8, 0, 16) or getattr(target.dialect, "is_mariadb", False):
        raise MigrationError("Destination must be MySQL 8.0.16 or later (not MariaDB)")
    inspector = inspect(target)
    if inspector.get_table_names() or inspector.get_view_names():
        raise MigrationError(
            "Destination schema must be empty; existing objects are never overwritten"
        )
    if not fetch_value(target, "SELECT @@foreign_key_checks"):
        raise MigrationError("MySQL foreign_key_checks must be enabled")
    modes = str(fetch_value(target, "SELECT @@sql_mode") or "").split(",")
    if "STRICT_ALL_TABLES" not in modes and "STRICT_TRANS_TABLES" not in modes:
        raise MigrationError("MySQL strict SQL mode is required to prevent silent truncation")
    modes = sorted(set(modes) | {"NO_AUTO_VALUE_ON_ZERO"})
    target.execute(text("SET SESSION sql_mode = :modes"), {"modes": ",".join(modes)})
    target.commit()
    plan.target.create_all(target, checkfirst=False)
    quote = target.dialect.identifier_preparer.quote_identifier
    for name, sql in plan.views.items():
        target.exec_driver_sql(f"CREATE VIEW {quote(name)} AS {sql}")
    target.commit()


def validate_schema(target: Connection, plan: MigrationPlan) -> None:
    """Verify created columns, primary/unique/foreign keys, indexes and CHECK counts."""
    inspector = inspect(target)
    if set(inspector.get_table_names()) != set(plan.target.tables):
        raise MigrationError("Destination table names differ from the migration plan")
    if set(inspector.get_view_names()) != set(plan.views):
        raise MigrationError("Destination view names differ from the migration plan")
    for table in plan.target.tables.values():
        columns = inspector.get_columns(table.name)
        if [column["name"] for column in columns] != list(table.columns.keys()):
            raise MigrationError(f"Schema validation failed for {table.name}: columns differ")
        for column in columns:
            if bool(column["nullable"]) != bool(table.c[column["name"]].nullable):
                raise MigrationError(
                    f"Schema validation failed for {table.name}: nullability differs"
                )
        pk = inspector.get_pk_constraint(table.name)
        if pk["constrained_columns"] != list(table.primary_key.columns.keys()):
            raise MigrationError(f"Schema validation failed for {table.name}: primary key differs")
        indexes = inspector.get_indexes(table.name)
        actual_unique = {
            tuple(constraint["column_names"])
            for constraint in inspector.get_unique_constraints(table.name)
        } | {tuple(index["column_names"]) for index in indexes if index["unique"]}
        expected_unique = {
            tuple(constraint.columns.keys())
            for constraint in table.constraints
            if isinstance(constraint, UniqueConstraint)
        } | {tuple(index.columns.keys()) for index in table.indexes if index.unique}
        if actual_unique != expected_unique:
            raise MigrationError(f"Schema validation failed for {table.name}: unique keys differ")
        actual_indexes = {tuple(index["column_names"]) for index in indexes}
        if not {tuple(index.columns.keys()) for index in table.indexes} <= actual_indexes:
            raise MigrationError(f"Schema validation failed for {table.name}: missing indexes")
        expected_fk = {
            (
                tuple(constraint.columns.keys()),
                tuple(element.target_fullname for element in constraint.elements),
            )
            for constraint in table.foreign_key_constraints
        }
        actual_fk = {
            (
                tuple(constraint["constrained_columns"]),
                tuple(
                    f"{constraint['referred_table']}.{column}"
                    for column in constraint["referred_columns"]
                ),
            )
            for constraint in inspector.get_foreign_keys(table.name)
        }
        if expected_fk != actual_fk:
            raise MigrationError(f"Schema validation failed for {table.name}: foreign keys differ")
        if len(inspector.get_check_constraints(table.name)) != sum(
            isinstance(constraint, CheckConstraint) for constraint in table.constraints
        ):
            raise MigrationError(f"Schema validation failed for {table.name}: CHECK count differs")


def copy_data(
    source: Connection, target: Connection, plan: MigrationPlan, *, batch_size: int = 1000
) -> dict[str, int]:
    """Copy all columns and explicit IDs; the caller owns the target transaction."""
    if batch_size < 1:
        raise MigrationError("batch_size must be positive")
    counts = {}
    for original in plan.source.sorted_tables:
        destination = plan.target.tables[original.name]
        count = 0
        with source.execute(select(original)) as result:
            for batch in result.mappings().partitions(batch_size):
                rows = [dict(row) for row in batch]
                for row in rows:
                    for column in destination.columns:
                        value = row[column.name]
                        _canonical(value)
                        if isinstance(column.type, String) and value is not None:
                            if not isinstance(value, str):
                                raise MigrationError(
                                    f"Non-text SQLite value in {destination.name}.{column.name}"
                                )
                            if (
                                value is not None
                                and column.type.length
                                and len(value) > column.type.length
                            ):
                                raise MigrationError(
                                    f"Value exceeds target length in {destination.name}.{column.name}"
                                )
                target.execute(destination.insert(), rows)
                count += len(rows)
        counts[original.name] = count
        logger.info("Copied table %s: %d rows", original.name, count)
    return counts


def _canonical(value: Any) -> Any:
    if value is None:
        return ["null"]
    if isinstance(value, bool):
        return ["number", str(int(value))]
    if isinstance(value, (int, float, Decimal)):
        if isinstance(value, float) and not math.isfinite(value):
            raise MigrationError("Non-finite floating point values require manual conversion")
        number = Decimal(str(value))
        if not number.is_finite():
            raise MigrationError("Non-finite decimal values require manual conversion")
        normalized = format(number, "f")
        if "." in normalized:
            normalized = normalized.rstrip("0").rstrip(".")
        return ["number", normalized if number else "0"]
    if isinstance(value, str):
        return ["string", value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        return ["bytes", bytes(value).hex()]
    if isinstance(value, (datetime, time)):
        if value.tzinfo is not None:
            raise MigrationError(
                "Timezone-aware values require explicit conversion before migration"
            )
        return [type(value).__name__, value.isoformat(timespec="microseconds")]
    if isinstance(value, date):
        return ["date", value.isoformat()]
    raise MigrationError(f"Unsupported data value type: {type(value).__name__}")


def validate_data(
    source: Connection, target: Connection, plan: MigrationPlan, *, batch_size: int = 1000
) -> dict[str, int]:
    """Compare counts and SHA-256 row multisets, including duplicates and NULLs.

    Digest balances are stored in a temporary local SQLite database so validation
    does not retain every row in memory. Row order is irrelevant.
    """
    if batch_size < 1:
        raise MigrationError("batch_size must be positive")
    counts = {}
    objects = list(plan.source.tables) + list(plan.views)
    with TemporaryDirectory(prefix="sloth-migration-") as directory:
        ledger = sqlite3.connect(str(Path(directory) / "validation.sqlite"))
        try:
            ledger.execute(
                "CREATE TABLE hashes (digest BLOB PRIMARY KEY, balance INTEGER NOT NULL)"
            )
            for name in objects:
                ledger.execute("DELETE FROM hashes")
                totals = []
                expected_columns = None
                for connection, delta, metadata in (
                    (source, 1, plan.source),
                    (target, -1, plan.target),
                ):
                    if name in metadata.tables:
                        statement = select(metadata.tables[name])
                    else:
                        quote = connection.dialect.identifier_preparer.quote_identifier
                        statement = text(f"SELECT * FROM {quote(name)}")
                    count = 0
                    with connection.execute(statement) as result:
                        columns = list(result.keys())
                        if expected_columns is not None and columns != expected_columns:
                            raise MigrationError(
                                f"Data validation failed for {name}; columns differ"
                            )
                        expected_columns = columns
                        for batch in result.partitions(batch_size):
                            digests = Counter(
                                hashlib.sha256(
                                    json.dumps(
                                        [_canonical(value) for value in row],
                                        ensure_ascii=False,
                                        separators=(",", ":"),
                                    ).encode("utf-8")
                                ).digest()
                                for row in batch
                            )
                            ledger.executemany(
                                "INSERT INTO hashes VALUES (?, ?) ON CONFLICT(digest) "
                                "DO UPDATE SET balance = balance + excluded.balance",
                                [
                                    (digest, delta * occurrences)
                                    for digest, occurrences in digests.items()
                                ],
                            )
                            count += len(batch)
                    totals.append(count)
                mismatch = ledger.execute(
                    "SELECT 1 FROM hashes WHERE balance != 0 LIMIT 1"
                ).fetchone()
                if totals[0] != totals[1] or mismatch:
                    raise MigrationError(
                        f"Data validation failed for {name}; row count or content differs"
                    )
                counts[name] = totals[0]
        finally:
            ledger.close()
    return counts


def migrate_sqlite_to_mysql(
    source_path: str | Path,
    target: Connection,
    *,
    batch_size: int = 1000,
    views: Mapping[str, str] | None = None,
    column_lengths: Mapping[str, int] | None = None,
    checks: Mapping[str, str] | None = None,
) -> dict[str, int]:
    """Create schema, copy and validate before committing data. Never drop objects.

    MySQL DDL is not transactional. A failure can leave empty/partial schema
    objects; use a fresh schema for the next attempt.
    """
    if batch_size < 1:
        raise MigrationError("batch_size must be positive")
    if target.in_transaction():
        raise MigrationError("Destination connection must not have an active transaction")
    with open_sqlite_snapshot(source_path) as source:
        plan = build_migration_plan(
            source, views=views, column_lengths=column_lengths, checks=checks
        )
        create_mysql_schema(target, plan)
        validate_schema(target, plan)
        target.commit()
        with target.begin():
            copy_data(source, target, plan, batch_size=batch_size)
            counts = validate_data(source, target, plan, batch_size=batch_size)
        return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Existing SQLite snapshot (opened read-only)")
    parser.add_argument(
        "--execute", action="store_true", help="Write to the empty SLOTH_MYSQL_DB database"
    )
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument(
        "--overrides", type=Path, help="Reviewed JSON with views, column_lengths, checks maps"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        overrides = json.loads(args.overrides.read_text(encoding="utf-8")) if args.overrides else {}
        if not isinstance(overrides, dict) or set(overrides) - {
            "views",
            "column_lengths",
            "checks",
        }:
            raise MigrationError(
                "Overrides must be an object containing views, column_lengths and/or checks"
            )
        if args.batch_size < 1:
            raise MigrationError("batch_size must be positive")
        if not args.execute:
            with open_sqlite_snapshot(args.source) as source:
                plan = build_migration_plan(source, **overrides)
                print(";\n\n".join(plan.ddl()) + ";")
            logger.info("Dry run only. No MySQL connection was opened.")
        else:
            with connect_mysql() as target:
                counts = migrate_sqlite_to_mysql(
                    args.source, target, batch_size=args.batch_size, **overrides
                )
            logger.info("Migration committed; validated rows: %s", counts)
    except (MigrationError, OSError, json.JSONDecodeError) as exc:
        logger.error("%s", exc)
        return 1
    except SQLAlchemyError as exc:
        logger.error(
            "Database operation failed (%s). No successful migration was reported. "
            "Inspect the destination schema before retrying.",
            type(exc).__name__,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
