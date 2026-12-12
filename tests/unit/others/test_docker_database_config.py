import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("docker"), "Docker Compose is not installed")
class TestDockerDatabaseConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True)
        if result.returncode:
            raise unittest.SkipTest("Docker Compose is not installed")

    def test_compose_uses_mysql_and_persistent_state(self):
        source = Path(__file__).resolve().parents[3] / "docker" / "docker-compose.yml"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            docker_dir = root / "docker"
            docker_dir.mkdir()
            shutil.copyfile(source, docker_dir / "docker-compose.yml")
            env_file = root / ".env"
            env_file.write_text(
                "DATABASE_URL=mysql+mysqlconnector://test:placeholder@localhost/dsa\n"
                "DOCKER_DATABASE_URL=mysql+mysqlconnector://test:placeholder@mysql/dsa\n"
            )
            env = os.environ.copy()

            for explicit_env in (True, False):
                with self.subTest(explicit_env=explicit_env):
                    env.pop("DATABASE_URL", None)
                    env.pop("DOCKER_DATABASE_URL", None)
                    result = subprocess.run(
                        [
                            "docker",
                            "compose",
                            *(["--env-file", str(env_file)] if explicit_env else []),
                            "-f",
                            str(docker_dir / "docker-compose.yml"),
                            "config",
                            "--format",
                            "json",
                        ],
                        capture_output=True,
                        text=True,
                        check=True,
                        env=env,
                        cwd=docker_dir,
                    )
                    services = json.loads(result.stdout)["services"]
                    self.assertNotIn("analyzer", services)
                    for service_name in ("server",):
                        service = services[service_name]
                        self.assertEqual(service["command"], ["python", "-m", "ai_stock.web_server"])
                        self.assertEqual(service["environment"]["DSA_IN_DOCKER"], "true")
                        self.assertEqual(
                            service["environment"]["DOCKER_DATABASE_URL"],
                            "mysql+mysqlconnector://test:placeholder@mysql/dsa",
                        )
                        self.assertEqual(service["environment"]["STATE_DIR"], "/app/data")
                        self.assertTrue(
                            any(
                                volume["target"] == "/app/data"
                                and Path(volume["source"]) == root / "ai_stock" / "stock_data"
                                for volume in service["volumes"]
                            )
                        )
