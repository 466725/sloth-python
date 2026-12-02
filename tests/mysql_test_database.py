"""Disposable MySQL server for database-backed tests."""

from __future__ import annotations

import os
import secrets
import subprocess
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import mysql.connector
from mysql.connector import Error
from sqlalchemy.engine import URL


@contextmanager
def mysql_test_server() -> Iterator[tuple[int, str]]:
    password = secrets.token_urlsafe(24)
    environment = {**os.environ, "MYSQL_ROOT_PASSWORD": password}
    container_id = subprocess.run(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--publish",
            "127.0.0.1::3306",
            "--env",
            "MYSQL_ROOT_PASSWORD",
            "mysql:8.0",
        ],
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    try:
        result = subprocess.run(
            ["docker", "port", container_id, "3306/tcp"],
            check=True,
            capture_output=True,
            text=True,
        )
        port = int(result.stdout.strip().rsplit(":", 1)[1])
        deadline = time.monotonic() + 120
        while True:
            try:
                connection = mysql.connector.connect(
                    host="127.0.0.1",
                    port=port,
                    user="root",
                    password=password,
                    connection_timeout=2,
                )
                connection.close()
                break
            except Error:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Disposable MySQL server did not become ready") from None
                time.sleep(1)
        yield port, password
    finally:
        subprocess.run(["docker", "rm", "--force", container_id], check=True, capture_output=True)


@contextmanager
def mysql_test_database(server: tuple[int, str]) -> Iterator[str]:
    port, password = server
    name = f"sloth_test_{uuid.uuid4().hex}"
    connection = mysql.connector.connect(
        host="127.0.0.1", port=port, user="root", password=password, connection_timeout=5
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
        url = URL.create(
            "mysql+mysqlconnector",
            username="root",
            password=password,
            host="127.0.0.1",
            port=port,
            database=name,
            query={"charset": "utf8mb4"},
        )
        try:
            yield url.render_as_string(hide_password=False)
        finally:
            with connection.cursor() as cursor:
                cursor.execute(f"DROP DATABASE `{name}`")
    finally:
        connection.close()
