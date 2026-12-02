import builtins

import pytest

from utils.data_base import (
    DatabaseConfig,
    connect_mysql,
    connection_scope,
    cursor_scope,
    execute_sql,
    fetch_all,
    fetch_one,
    fetch_value,
    transactional,
    with_connection,
)
from utils.data_base.sql_queries import GET_ACTIVE_USER_BY_NAME


@pytest.fixture
def users_connection(db_conn):
    execute_sql(
        db_conn,
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTO_INCREMENT,
            name VARCHAR(100) NOT NULL,
            active BOOLEAN NOT NULL DEFAULT TRUE
        )
        """,
    )
    yield db_conn


@pytest.mark.unit
def test_missing_mysql_connector_recommends_uv(monkeypatch: pytest.MonkeyPatch):
    original_import = builtins.__import__

    def import_without_mysql(name, *args, **kwargs):
        if name == "mysql.connector":
            raise ImportError("mysql.connector unavailable")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_mysql)
    with pytest.raises(RuntimeError, match="uv sync --locked"):
        connect_mysql()


@pytest.mark.unit
def test_database_config_loads_from_environment(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SLOTH_MYSQL_HOST", "db.example.test")
    monkeypatch.setenv("SLOTH_MYSQL_PORT", "3307")
    monkeypatch.setenv("SLOTH_MYSQL_DB", "demo")
    monkeypatch.setenv("SLOTH_MYSQL_USER", "demo_user")
    monkeypatch.setenv("SLOTH_MYSQL_PASSWORD", "secret")
    config = DatabaseConfig.from_env()
    assert (config.host, config.port, config.database, config.user, config.password) == (
        "db.example.test",
        3307,
        "demo",
        "demo_user",
        "secret",
    )
    assert config.as_mysql_kwargs()["database"] == "demo"


@pytest.mark.unit
def test_execute_sql_supports_parameters_and_fetch_helpers(users_connection):
    execute_sql(users_connection, "INSERT INTO users (name, active) VALUES (%s, %s)", ("Ada", 1))
    execute_sql(users_connection, "INSERT INTO users (name, active) VALUES (%s, %s)", ("Grace", 0))
    assert fetch_value(users_connection, "SELECT COUNT(*) FROM users") == 2
    assert fetch_one(
        users_connection, GET_ACTIVE_USER_BY_NAME.format(table_name="users"), ("Ada",)
    ) == ("Ada", 1)
    assert fetch_all(users_connection, "SELECT name FROM users ORDER BY name") == [
        ("Ada",),
        ("Grace",),
    ]


@pytest.mark.unit
def test_execute_sql_supports_many_parameter_sets(users_connection):
    rowcount = execute_sql(
        users_connection,
        "INSERT INTO users (name, active) VALUES (%s, %s)",
        [("Ada", 1), ("Grace", 0), ("Katherine", 1)],
        many=True,
    )
    assert rowcount == 3
    assert fetch_value(users_connection, "SELECT COUNT(*) FROM users WHERE active = %s", (1,)) == 2


@pytest.mark.unit
def test_cursor_scope_allows_direct_cursor_usage(users_connection):
    execute_sql(users_connection, "INSERT INTO users (name) VALUES (%s)", ("Ada",))
    with cursor_scope(users_connection) as cursor:
        cursor.execute("SELECT name FROM users")
        assert cursor.fetchone() == ("Ada",)


@pytest.mark.unit
def test_connection_scope_commits_and_closes_connection(users_connection, mysql_connection_factory):
    with connection_scope(mysql_connection_factory, commit=True) as connection:
        execute_sql(connection, "INSERT INTO users (name) VALUES (%s)", ("Ada",))
    assert fetch_value(users_connection, "SELECT COUNT(*) FROM users") == 1


@pytest.mark.unit
def test_connection_scope_rolls_back_on_error(users_connection, mysql_connection_factory):
    with pytest.raises(RuntimeError, match="boom"):
        with connection_scope(mysql_connection_factory, commit=True) as connection:
            execute_sql(connection, "INSERT INTO users (name) VALUES (%s)", ("Ada",))
            raise RuntimeError("boom")
    assert fetch_value(users_connection, "SELECT COUNT(*) FROM users") == 0


@pytest.mark.unit
def test_with_connection_wrapper_injects_connection(users_connection, mysql_connection_factory):
    @with_connection(mysql_connection_factory)
    def count_users(*, connection):
        return int(fetch_value(connection, "SELECT COUNT(*) FROM users"))

    assert count_users() == 0


@pytest.mark.unit
def test_transactional_wrapper_commits_on_success(users_connection, mysql_connection_factory):
    @transactional(mysql_connection_factory)
    def insert_user(name, *, connection):
        execute_sql(connection, "INSERT INTO users (name) VALUES (%s)", (name,))

    insert_user("Ada")
    assert fetch_value(users_connection, "SELECT COUNT(*) FROM users") == 1
