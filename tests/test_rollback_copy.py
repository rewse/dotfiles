from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dot_agents/skills/gnucash/scripts/rollback_copy.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("rollback_copy", SCRIPT)
    if spec is None or spec.loader is None:
        raise AssertionError("cannot load rollback copy helper")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RollbackCopyTest(unittest.TestCase):
    module: ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_script()

    def assert_rejected(self, sql: str) -> None:
        with self.assertRaises(ValueError):
            self.module.make_rollback(sql)

    def test_replaces_terminal_commit(self):
        sql = "BEGIN;\nINSERT INTO t VALUES ('a;b');\nCOMMIT;\n"
        self.assertEqual(
            self.module.make_rollback(sql),
            "BEGIN;\nINSERT INTO t VALUES ('a;b');\nROLLBACK;\n",
        )

    def test_rejects_inner_transaction_control(self):
        for keyword in [
            "ABORT",
            "BEGIN",
            "COMMIT",
            "END",
            "PREPARE TRANSACTION 'x'",
            "RELEASE s",
            "ROLLBACK",
            "SAVEPOINT s",
            "START TRANSACTION",
        ]:
            with self.subTest(keyword=keyword):
                self.assert_rejected(
                    f"BEGIN;\nUPDATE t SET a = 1;\n{keyword};\nCOMMIT;\n"
                )

    def test_rejects_backslash_block_comment_and_dollar_quote(self):
        for body in [
            "\\! id",
            "/* x */ UPDATE t SET a = 1",
            "UPDATE t SET a = $$x$$",
        ]:
            with self.subTest(body=body):
                self.assert_rejected(f"BEGIN;\n{body};\nCOMMIT;\n")

    def test_rejects_unterminated_quote(self):
        self.assert_rejected("BEGIN;\nUPDATE t SET a = 'x;\nCOMMIT;\n")

    def test_rejects_missing_begin_or_commit(self):
        for sql in [
            "UPDATE t SET a = 1;\nCOMMIT;\n",
            "BEGIN;\nUPDATE t SET a = 1;\n",
        ]:
            with self.subTest(sql=sql):
                self.assert_rejected(sql)

    def test_rejects_commit_hidden_in_line_comment(self):
        self.assert_rejected("BEGIN;\nUPDATE t SET a = 1; -- COMMIT;\n")

    def test_line_comment_ends_at_carriage_return(self):
        self.assert_rejected("BEGIN;\n-- note\rCOMMIT;\nUPDATE t SET a = 1;\nCOMMIT;\n")

    def test_rejects_commit_left_before_trailing_comment(self):
        for sql in [
            "BEGIN;\nUPDATE t SET a = 1;\nCOMMIT;\n-- COMMIT;\n",
            "BEGIN;\nUPDATE t SET a = 1;\nCOMMIT; -- done, COMMIT;\n",
            "BEGIN;\nUPDATE t SET a = 1;\nCOMMIT\n-- COMMIT;\n",
        ]:
            with self.subTest(sql=sql):
                self.assert_rejected(sql)

    def test_literal_containing_comment_marker_is_data(self):
        sql = "BEGIN;\nUPDATE t SET d = '--';\nCOMMIT;\n"
        self.assertTrue(self.module.make_rollback(sql).endswith("ROLLBACK;\n"))

    def test_cli_rejects_without_writing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "import.sql"
            destination = Path(directory) / "rollback.sql"
            source.write_text("BEGIN;\nCOMMIT;\nCOMMIT;\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPT), str(source), str(destination)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertTrue(result.stderr.strip())
            self.assertFalse(destination.exists())

    def test_cli_writes_rollback_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "import.sql"
            destination = Path(directory) / "rollback.sql"
            source.write_text(
                "BEGIN;\nUPDATE t SET a = 1;\nCOMMIT;\n", encoding="utf-8"
            )
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPT), str(source), str(destination)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                destination.read_text(encoding="utf-8"),
                "BEGIN;\nUPDATE t SET a = 1;\nROLLBACK;\n",
            )


if __name__ == "__main__":
    unittest.main()
