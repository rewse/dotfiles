"""Tests for the materialize-dataless helper and its shell hook."""

import pathlib
import subprocess
import sys
import tempfile
import unittest

from chezmoi_template import execute_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = REPO_ROOT / ".chezmoitemplates" / "materialize-dataless.c"
BUILD = REPO_ROOT / "run_onchange_after_build-materialize-dataless.sh.tmpl"
ZSHENV = REPO_ROOT / "dot_zshenv.tmpl"

# Prints the process-scope IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES policy.
QUERY_POLICY = "import ctypes; print(ctypes.CDLL(None).getiopolicy_np(3, 0))"
POLICY_ON = "2"


@unittest.skipUnless(sys.platform == "darwin", "iopolicy exists only on macOS")
class MaterializeDatalessHelperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.helper = pathlib.Path(cls._tmp.name) / "materialize-dataless"
        subprocess.run(
            ["/usr/bin/cc", "-O2", "-Wall", "-Werror", "-o", cls.helper, SOURCE],
            check=True,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def run_helper(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(self.helper), *args], capture_output=True, check=False, text=True
        )

    def test_exec_turns_policy_on_for_command(self) -> None:
        result = self.run_helper("/usr/bin/python3", "-c", QUERY_POLICY)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), POLICY_ON)

    def test_query_succeeds_only_when_policy_is_on(self) -> None:
        off = subprocess.run(
            ["/usr/bin/python3", "-c", QUERY_POLICY],
            capture_output=True,
            check=True,
            text=True,
        ).stdout.strip()
        expected = 0 if off == POLICY_ON else 1
        self.assertEqual(self.run_helper("-q").returncode, expected)
        nested = self.run_helper(str(self.helper), "-q")
        self.assertEqual(nested.returncode, 0, nested.stderr)

    def test_missing_command_reports_error(self) -> None:
        result = self.run_helper("/nonexistent/command")
        self.assertEqual(result.returncode, 127)
        self.assertIn("/nonexistent/command", result.stderr)

    def test_no_arguments_prints_usage(self) -> None:
        result = self.run_helper()
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)


class MaterializeDatalessTemplateTest(unittest.TestCase):
    def render(self, path: pathlib.Path, os_name: str) -> str:
        result = execute_template(
            path.read_text(),
            {"hostname": "test", "os": os_name, "homeDir": "/Users/test"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_build_script_compiles_only_on_darwin(self) -> None:
        darwin = self.render(BUILD, "darwin")
        self.assertIn("/usr/bin/cc", darwin)
        self.assertIn("/Users/test/.local/bin/materialize-dataless", darwin)
        self.assertNotIn("/usr/bin/cc", self.render(BUILD, "linux"))

    def test_zshenv_reexecs_interactive_shells_only_on_darwin(self) -> None:
        darwin = self.render(ZSHENV, "darwin")
        self.assertIn("materialize-dataless", darwin)
        self.assertIn("-o interactive", darwin)
        self.assertNotIn("materialize-dataless", self.render(ZSHENV, "linux"))


if __name__ == "__main__":
    unittest.main()
