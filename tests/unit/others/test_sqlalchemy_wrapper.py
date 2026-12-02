"""Tests for the SQLAlchemy database helper alternative."""

from unittest.mock import MagicMock, patch

import pytest
from mysql.connector.errors import ProgrammingError
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from utils.data_base import sqlalchemy_wrapper as db


@pytest.fixture
def engine(mysql_db_url):
    engine = create_engine(mysql_db_url)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(255) UNIQUE)"
        )
    try:
        yield engine
    finally:
        engine.dispose()


def test_mysql_connection_uses_shared_settings_and_overrides():
    config = db.DatabaseConfig("localhost", 3306, "demo", "user", "password")
    with patch.object(db, "create_engine") as create:
        connection = db.connect_mysql(config, port=3307, connection_timeout=5)
    assert connection is create.return_value.connect.return_value
    args, kwargs = create.call_args
    assert args[0].drivername == "mysql+mysqlconnector"
    assert kwargs["poolclass"] is NullPool
    assert kwargs["connect_args"] == {
        "host": "localhost",
        "port": 3307,
        "database": "demo",
        "user": "user",
        "password": "password",
        "connection_timeout": 5,
    }


def test_query_helpers_preserve_row_shapes_and_parameters(engine):
    with engine.connect() as connection:
        assert (
            db.execute_sql(
                connection,
                "INSERT INTO users VALUES (%s, %s)",
                [(1, "Ada"), (2, "Grace")],
                many=True,
                commit=True,
            )
            == 2
        )
        assert db.execute_sql(connection, "INSERT INTO users VALUES (%s, %s)", [], many=True) == 0
        assert (
            db.execute_sql(
                connection,
                "UPDATE users SET name = %(name)s WHERE id = %(id)s",
                {"name": "Katherine", "id": 2},
            )
            == 1
        )
        assert db.fetch_all(connection, "SELECT name FROM users ORDER BY id") == [
            ("Ada",),
            ("Katherine",),
        ]
        assert db.fetch_all(connection, "SELECT name FROM users ORDER BY id", as_dict=True) == [
            {"name": "Ada"},
            {"name": "Katherine"},
        ]
        assert db.fetch_one(connection, "SELECT name FROM users WHERE id = %s", [1]) == ("Ada",)
        assert db.fetch_one(
            connection, "SELECT name FROM users WHERE id = %(id)s", {"id": 2}, as_dict=True
        ) == {"name": "Katherine"}
        assert db.fetch_one(connection, "SELECT name FROM users WHERE id = 9") is None
        assert (
            db.fetch_value(connection, "SELECT name FROM users WHERE id = 9", default="none")
            == "none"
        )
        assert db.fetch_value(connection, "SELECT NULL", default="none") is None
        assert db.fetch_value(connection, "SELECT COUNT(*) FROM users") == 2
        assert db.show_tables(connection) == ["users"]


def test_many_named_parameter_sets(engine):
    with engine.connect() as connection:
        assert (
            db.execute_sql(
                connection,
                "INSERT INTO users VALUES (%(id)s, %(name)s)",
                [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}],
                many=True,
            )
            == 2
        )


def test_connection_scope_commits_rolls_back_and_closes(engine):
    with db.connection_scope(engine.connect, commit=True) as connection:
        db.execute_sql(connection, "INSERT INTO users VALUES (%s, %s)", (1, "Ada"))
    assert connection.closed
    with pytest.raises(IntegrityError):
        with db.connection_scope(engine.connect, commit=True) as connection:
            db.execute_sql(connection, "INSERT INTO users VALUES (%s, %s)", (2, "Grace"))
            db.execute_sql(connection, "INSERT INTO users VALUES (%s, %s)", (3, "Ada"))
    assert connection.closed
    with engine.connect() as connection:
        assert db.fetch_all(connection, "SELECT name FROM users") == [("Ada",)]


def test_connection_scope_can_leave_connection_open_without_committing(engine):
    connection = engine.connect()
    try:
        with db.connection_scope(lambda: connection, close=False):
            db.execute_sql(connection, "INSERT INTO users VALUES (%s, %s)", (1, "Ada"))
        assert not connection.closed
        assert connection.in_transaction()
        connection.rollback()
        assert db.fetch_value(connection, "SELECT COUNT(*) FROM users") == 0
    finally:
        connection.close()


def test_cursor_scope_tracks_transaction_and_closes_cursor(engine):
    with db.connection_scope(engine.connect, commit=True) as connection:
        with db.cursor_scope(connection) as cursor:
            cursor.execute("INSERT INTO users VALUES (%s, %s)", (1, "Ada"))
            cursor.execute("SELECT name FROM users")
            assert list(cursor) == [("Ada",)]
        with pytest.raises(ProgrammingError, match="Cursor is not connected"):
            cursor.execute("SELECT 1")
    with engine.connect() as connection:
        assert db.fetch_value(connection, "SELECT name FROM users") == "Ada"


def test_cursor_scope_forwards_driver_options():
    connection = MagicMock()
    with db.cursor_scope(connection, dictionary=True) as cursor:
        assert cursor is connection.connection.cursor.return_value
    connection.connection.cursor.assert_called_once_with(dictionary=True)
    cursor.close.assert_called_once()


def test_decorators_commit_rollback_and_preserve_injected_connection(engine):
    @db.transactional(engine.connect)
    def insert_user(identifier, name, *, connection):
        db.execute_sql(connection, "INSERT INTO users VALUES (%s, %s)", (identifier, name))
        if name == "fail":
            raise ValueError("boom")

    insert_user(1, "Ada")
    with pytest.raises(ValueError, match="boom"):
        insert_user(2, "fail")
    with engine.connect() as connection:
        assert db.fetch_all(connection, "SELECT name FROM users") == [("Ada",)]
        factory = MagicMock()

        @db.with_connection(factory, connection_arg="db_connection")
        def count_users(*, db_connection):
            return db.fetch_value(db_connection, "SELECT COUNT(*) FROM users")

        assert count_users(db_connection=connection) == 1
        factory.assert_not_called()
        assert not connection.closed
