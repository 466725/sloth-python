"""Shared fixtures for database-backed tests."""

from collections.abc import Iterator

import pytest

from tests.mysql_test_database import mysql_test_database, mysql_test_server


@pytest.fixture(scope="session")
def mysql_server() -> Iterator[tuple[int, str]]:
    with mysql_test_server() as server:
        yield server


@pytest.fixture
def mysql_db_url(mysql_server: tuple[int, str]) -> Iterator[str]:
    with mysql_test_database(mysql_server) as url:
        yield url