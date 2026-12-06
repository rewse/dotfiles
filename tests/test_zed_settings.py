"""Tests for the modify script that renders Zed's settings.json."""

import pathlib
import subprocess
import tempfile
import unittest

from chezmoi_template import execute_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MODIFY = REPO_ROOT / "dot_config/zed/modify_private_settings.json.tmpl"
BASE_PATH = REPO_ROOT / ".chezmoitemplates/zed-settings.json"
SYSTEM_PYTHON = pathlib.Path("/usr/bin/python3")

CURRENT = (
    '// comment\n{\n  /* block */ "theme": "a",\n'
    '  "ssh_connections": [{"host": "h", "args": [], '
    '"projects": [{"paths": ["/p//q", "/日本語"]}]},],\n}\n'
)
BLOCK = """  "ssh_connections": [
    {
      "host": "h",
      "args": [],
      "projects": [
        {
          "paths": [
            "/p//q",
            "/日本語"
          ]
        }
      ]
    }
  ],
"""


class ZedSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        rendered = execute_template(MODIFY.read_text(), {})
        if rendered.returncode != 0:
            raise AssertionError(rendered.stderr)
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.script = pathlib.Path(cls.tmpdir.name) / "modify.py"
        cls.script.write_text(rendered.stdout)
        cls.base = BASE_PATH.read_text()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmpdir.cleanup()

    def run_script(
        self, stdin: str, python: str = "python3"
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [python, str(self.script)],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_passes_base_through_without_current_file(self) -> None:
        self.assertEqual(self.run_script("").stdout, self.base)

    def test_passes_base_through_without_connections(self) -> None:
        for current in (self.base, '{"ssh_connections": []}'):
            with self.subTest(current=current[:20]):
                self.assertEqual(self.run_script(current).stdout, self.base)

    def test_keeps_connections_from_jsonc(self) -> None:
        out = self.run_script(CURRENT).stdout
        head, _, tail = self.base.partition("\n{\n")
        self.assertEqual(out, f"{head}\n{{\n{BLOCK}{tail}")

    def test_keeps_comment_markers_in_strings(self) -> None:
        current = (
            '{"x": "a\\"//b", "y": "https://x/", /* c */ '
            '"ssh_connections": [{"host": "h"}]}'
        )
        self.assertIn(
            '  "ssh_connections": [\n    {\n      "host": "h"\n    }\n  ],\n',
            self.run_script(current).stdout,
        )

    def test_drops_trailing_commas_before_comments(self) -> None:
        current = (
            '{"a": [1, // c\n], "b": 2, /* d */ "ssh_connections": '
            '[{"host": "h"}, /* e " */ ],\n  // "c": 3 "\n}'
        )
        result = self.run_script(current)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertIn('      "host": "h"\n', result.stdout)

    def test_is_idempotent(self) -> None:
        once = self.run_script(CURRENT).stdout
        self.assertEqual(self.run_script(once).stdout, once)

    def test_fails_on_unreadable_input(self) -> None:
        for current in ("{ not json", '{"ssh_connections": {}}'):
            with self.subTest(current=current):
                result = self.run_script(current)
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertNotEqual(result.stderr, "")

    def test_base_has_no_connections(self) -> None:
        self.assertNotIn('"ssh_connections"', self.base)

    @unittest.skipUnless(SYSTEM_PYTHON.exists(), "needs the macOS system Python")
    def test_runs_on_the_system_python(self) -> None:
        result = self.run_script(CURRENT, python=str(SYSTEM_PYTHON))
        self.assertEqual((result.returncode, result.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
