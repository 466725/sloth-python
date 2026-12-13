"""Run the browser suite against a disposable MySQL server."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from tests.mysql_test_database import mysql_test_database, mysql_test_server


def main() -> int:
    npm = shutil.which("npm")
    if npm is None:
        raise RuntimeError("npm is required to run the Playwright suite")
    with mysql_test_server() as server, mysql_test_database(server) as url:
        env = os.environ.copy()
        env["DATABASE_URL"] = url
        env.pop("DOCKER_DATABASE_URL", None)
        env.pop("DSA_IN_DOCKER", None)
        env.pop("DSA_WEB_SMOKE_BACKEND_CMD", None)
        env["DSA_WEB_REUSE_BACKEND"] = "0"
        env["DSA_WEB_ACKNOWLEDGE_ALERT_MONITORING"] = "1"
        env["EMAIL_SENDER"] = ""
        env["EMAIL_PASSWORD"] = ""
        return subprocess.run(
            [npm, "test", "--", *sys.argv[1:]],
            cwd=Path(__file__).resolve().parents[1] / "apps" / "dsa-web-playwright-tests",
            env=env,
            check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
