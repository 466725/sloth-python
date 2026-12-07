import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ci" / "python-auto-fix.sh"


class PythonAutoFixTests(unittest.TestCase):
    def setUp(self):
        if importlib.util.find_spec("ruff") is None:
            self.skipTest("Ruff is required")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.run_git("init", "-b", "feature")
        self.run_git("config", "user.email", "test@example.invalid")
        self.run_git("config", "user.name", "Test")
        (self.root / "pyproject.toml").write_text('[tool.ruff]\nexclude = ["excluded.py"]\n', encoding="utf-8")
        for name in ("changed file.py", "unchanged.py", "excluded.py", "types.pyi"):
            (self.root / name).write_text("import os\nx=1\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "-m", "initial")
        self.files = Path(self.temp.name) / "files"
        self.output = Path(self.temp.name) / "output"
        self.patch = Path(self.temp.name) / "fix.patch"

    def run_git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True).stdout

    def run_fixer(self, files):
        self.files.write_bytes(b"".join(os.fsencode(name) + b"\0" for name in files))
        env = os.environ.copy()
        env.update(
            GITHUB_WORKSPACE=str(self.root),
            AUTO_FIX_BRANCH="feature",
            AUTO_FIX_FILES=str(self.files),
            AUTO_FIX_OUTPUT=str(self.output),
            AUTO_FIX_PATCH=str(self.patch),
        )
        bash = os.environ.get("TEST_BASH")
        if not bash and os.name == "nt":
            git = shutil.which("git")
            if git:
                git_bash = Path(git).resolve().parent.parent / "bin" / "bash.exe"
                if git_bash.is_file():
                    bash = str(git_bash)
        if not bash and os.name != "nt":
            bash = shutil.which("bash")
        if not bash:
            self.skipTest("Bash is required")
        return subprocess.run([bash, str(SCRIPT)], cwd=self.root, env=env, capture_output=True, text=True)

    def test_only_selected_non_excluded_python_files_are_changed(self):
        result = self.run_fixer(["changed file.py", "excluded.py", "types.pyi"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_text().strip(), "changed=true")
        self.assertEqual(
            set(self.run_git("diff", "--cached", "--name-only", "-z").split(b"\0")[:-1]),
            {b"changed file.py", b"types.pyi"},
        )
        self.assertEqual((self.root / "changed file.py").read_text(), "x = 1\n")
        self.assertEqual((self.root / "unchanged.py").read_text(), "import os\nx=1\n")
        self.assertEqual((self.root / "excluded.py").read_text(), "import os\nx=1\n")
        self.assertTrue(self.patch.is_file())

    def test_no_files_or_no_fixes_produce_no_patch(self):
        for files in ([], ["excluded.py"]):
            with self.subTest(files=files):
                result = self.run_fixer(files)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.output.read_text().strip(), "changed=false")
                self.assertFalse(self.patch.exists())

    def test_invalid_python_fails_without_a_patch(self):
        (self.root / "changed file.py").write_text("def broken(:\n", encoding="utf-8")
        result = self.run_fixer(["changed file.py"])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_text().strip(), "changed=false")
        self.assertFalse(self.patch.exists())


if __name__ == "__main__":
    unittest.main()
