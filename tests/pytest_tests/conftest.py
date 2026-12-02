import os
import pytest
from sqlalchemy.engine import make_url

from utils.data_base import connect_mysql, connection_scope
from utils.qtest_utilities.client import QTestClient

STATUS_MAP = {
    "passed": "PASSED",
    "failed": "FAILED",
    "skipped": "BLOCKED",
}

QTEST_CONFIG_VARS = (
    "QTEST_BASE_URL",
    "QTEST_PROJECT_ID",
    "QTEST_API_TOKEN",
)


def _build_qtest_client():
    """Build a qTest client from environment variables when configured."""

    base_url, project_id, token = (os.getenv(name) for name in QTEST_CONFIG_VARS)

    if not all((base_url, project_id, token)):
        return None

    return QTestClient(
        base_url=base_url,
        project_id=int(project_id),
        token=token,
    )


@pytest.fixture
def mysql_connection_factory(mysql_db_url):
    """Connect only to the per-test disposable schema."""
    url = make_url(mysql_db_url)
    return lambda: connect_mysql(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        database=url.database,
    )


@pytest.fixture(scope="session")
def qtest():
    """Provide a session-scoped qTest client or skip when it is not configured."""

    client = _build_qtest_client()
    if client is None:
        pytest.skip(
            "qTest is not configured. Set QTEST_BASE_URL, QTEST_PROJECT_ID, and QTEST_API_TOKEN."
        )

    return client


@pytest.fixture
def db_conn(mysql_connection_factory):
    """Provide a managed connection to a disposable database."""
    with connection_scope(mysql_connection_factory) as connection:
        try:
            yield connection
        finally:
            if hasattr(connection, "rollback"):
                connection.rollback()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Submit marked test results to qTest after the test call completes."""

    outcome = yield
    report = outcome.get_result()

    # only act after test call (not setup/teardown)
    if report.when != "call":
        return

    # get test case id from marker
    marker = item.get_closest_marker("qtest_id")
    if not marker:
        return

    qtest_client = getattr(item.session, "_qtest_client", None)
    if qtest_client is None:
        return

    test_case_id = marker.args[0]

    status = STATUS_MAP.get(report.outcome, "FAILED")
    note = str(report.longrepr) if report.failed else "Test passed"

    # create run + submit result
    test_run_id = qtest_client.create_test_run(item.name, test_case_id)
    qtest_client.submit_test_log(test_run_id, status, note)


def pytest_addoption(parser):
    """Register command-line options used by the test suite."""

    parser.addoption(
        "--env",
        action="store",
        default="local",
        help="Test environment to use (default: local).",
    )


def pytest_configure(config):
    """Register custom markers and store the selected test environment."""

    config.addinivalue_line(
        "markers",
        "qtest_id(test_case_id): associate a test with a qTest test case",
    )
    config.test_environment = config.getoption("--env")


def pytest_sessionstart(session):
    """Attach a configured qTest client to the pytest session."""

    # attach client to session (simple global access)
    session._qtest_client = _build_qtest_client()


def pytest_sessionfinish(session, exitstatus):
    """Release the qTest client reference after the test session finishes."""

    session._qtest_client = None
