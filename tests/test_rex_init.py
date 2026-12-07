"""Tests for the modify script that renders Rex's init.lua."""

import pathlib
import subprocess
import tempfile
import unittest

from chezmoi_template import execute_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MODIFY = REPO_ROOT / "dot_config/rex/modify_init.lua.tmpl"
BASE_PATH = REPO_ROOT / ".chezmoitemplates/rex-init.lua"
SYSTEM_PYTHON = pathlib.Path("/usr/bin/python3")

END = "-- <<< leaf <<<"
BLOCK = (
    "-- >>> leaf >>>\n"
    "-- Managed by `leaf rex install`; `leaf rex uninstall` removes it.\n"
    "-- plugin: 0123456789abcdef\n"
    'dofile("/Users/u/.config/rex/plugins/leaf/init.lua")'
    '.setup({ bin = { "/opt/homebrew/bin/leaf" } })\n'
    "-- open: document\n"
    "-- <<< leaf <<<\n"
)


class RexInitTest(unittest.TestCase):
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

    def with_block(self) -> str:
        return self.base.rstrip("\n") + "\n\n" + BLOCK

    def test_passes_base_through_without_current_file(self) -> None:
        self.assertEqual(self.run_script("").stdout, self.base)

    def test_passes_base_through_without_block(self) -> None:
        self.assertEqual(self.run_script(self.base).stdout, self.base)

    def test_keeps_block_as_leaf_appends_it(self) -> None:
        self.assertEqual(self.run_script(self.with_block()).stdout, self.with_block())

    def test_output_is_stable_on_rerun(self) -> None:
        once = self.run_script(self.base + "\n" + BLOCK).stdout
        self.assertEqual(self.run_script(once).stdout, once)

    def test_drops_lines_outside_block(self) -> None:
        out = self.run_script("print(1)\n" + BLOCK + "print(2)\n").stdout
        self.assertEqual(out, self.with_block())

    def test_ignores_block_without_end(self) -> None:
        current = self.base + "\n" + BLOCK.replace(END + "\n", "")
        self.assertEqual(self.run_script(current).stdout, self.base)

    @unittest.skipUnless(SYSTEM_PYTHON.exists(), "needs the macOS system Python")
    def test_runs_on_the_system_python(self) -> None:
        result = self.run_script(BLOCK, python=str(SYSTEM_PYTHON))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout, self.with_block())


if __name__ == "__main__":
    unittest.main()
