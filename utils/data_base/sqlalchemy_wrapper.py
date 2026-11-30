"""SQLAlchemy equivalents of the DB-API helpers in ``db_wrapper``.

SQL strings use the connected driver's parameter style, just like the original
wrapper. Connections returned by ``connect_mysql`` are SQLAlchemy connections.
"""

from __future__ import annotations

from collections.abc import Generator, Mapping
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL, Connection, CursorResult
from sqlalchemy.pool import NullPool

from utils.config.config import settings
from utils.data_base.db_wrapper import (
    DatabaseConfig,
    SqlParams,
    connection_scope,
    transactional,
    with_connection,
)
from utils.data_base.db_wrapper import (
    cursor_scope as _dbapi_cursor_scope,
)

__all__ = [
    "DatabaseConfig",
    "connect_mysql",
    "connection_scope",
    "cursor_scope",
    "execute_sql",
    "fetch_all",
    "fetch_one",
    "fetch_value",
    "show_tables",
    "transactional",
    "with_connection",
]


def connect_mysql(config: DatabaseConfig | None = None, **overrides: Any) -> Connection:
    """Open a SQLAlchemy MySQL connection using the shared database settings."""
    kwargs = (config or settings.database).as_mysql_kwargs()
    kwargs.update(overrides)
    engine = create_engine(
        URL.create("mysql+mysqlconnector"),
        connect_args=kwargs,
        poolclass=NullPool,
    )
    return engine.connect()


@contextmanager
def cursor_scope(connection: Connection, **cursor_kwargs: Any) -> Generator[Any]:
    """Expose the driver's cursor within a SQLAlchemy-managed transaction."""
    # Native cursor calls do not trigger SQLAlchemy's automatic transaction start.
    if not connection.in_transaction():
        connection.begin()
    with _dbapi_cursor_scope(connection.connection, **cursor_kwargs) as cursor:
        yield cursor


def _execute(
    connection: Connection,
    sql: str,
    params: SqlParams = None,
    *,
    many: bool = False,
) -> CursorResult[Any]:
    if many:
        if isinstance(params, Mapping):
            raise TypeError("many=True requires a sequence of parameter sets")
        parameters = [
            dict(row) if isinstance(row, Mapping) else tuple(row)
            for row in (params if params is not None else [])
        ]
        return connection.exec_driver_sql(sql, parameters)
    if isinstance(params, Mapping):
        return connection.exec_driver_sql(sql, dict(params))
    return connection.exec_driver_sql(sql, tuple(params) if params is not None else ())


def execute_sql(
    connection: Connection,
    sql: str,
    params: SqlParams = None,
    *,
    many: bool = False,
    commit: bool = False,
) -> int:
    """Run DDL or DML and return the affected row count."""
    if many and not params:
        rowcount = 0
    else:
        with _execute(connection, sql, params, many=many) as result:
            rowcount = result.rowcount
    if commit:
        connection.commit()
    return rowcount


def fetch_all(
    connection: Connection,
    sql: str,
    params: SqlParams = None,
    *,
    as_dict: bool = False,
) -> list[Any]:
    """Return all rows as tuples, or dictionaries when requested."""
    with _execute(connection, sql, params) as result:
        if as_dict:
            return [dict(row) for row in result.mappings()]
        return [tuple(row) for row in result]


def fetch_one(
    connection: Connection,
    sql: str,
    params: SqlParams = None,
    *,
    as_dict: bool = False,
) -> Any | None:
    """Return one row as a tuple/dictionary, or ``None`` if none matches."""
    with _execute(connection, sql, params) as result:
        row = result.fetchone()
        if row is None:
            return None
        return dict(row._mapping) if as_dict else tuple(row)


def fetch_value(
    connection: Connection, sql: str, params: SqlParams = None, default: Any = None
) -> Any:
    """Return the first column of the first row, or the default for no rows."""
    with _execute(connection, sql, params) as result:
        row = result.fetchone()
        return default if row is None else row[0]


def show_tables(connection: Connection) -> list[str]:
    """Return table names using SQLAlchemy's database-specific inspector."""
    return inspect(connection).get_table_names()
