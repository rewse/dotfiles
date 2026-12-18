"""Tests for the rex-subagents dispatch script."""

import os
import pathlib
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DISPATCH = REPO_ROOT / "dot_agents/skills/rex-subagents/scripts/executable_dispatch"

FAKE_KIRO = """#!/bin/sh
printf '%s\\n' "${KIRO_TRUST_CLASSIFIER_MODE-unset}" > "$KIRO_ENV_OUT"
echo '{"type":"runFinished","data":{"finalText":"done","sessionId":"s-1"}}'
"""


class KiroRunTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self.tmpdir.name)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        kiro = bin_dir / "kiro-cli"
        kiro.write_text(FAKE_KIRO)
        kiro.chmod(0o755)
        self.run_dir = self.tmp / "run"
        self.run_dir.mkdir()
        (self.run_dir / "prompt.md").write_text("task\n")
        self.env_out = self.tmp / "classifier-mode"
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("KIRO_TRUST_CLASSIFIER")
        }
        self.env.update(
            PATH=f"{bin_dir}:{os.environ['PATH']}",
            KIRO_ENV_OUT=str(self.env_out),
        )

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def run_kiro(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(DISPATCH), "__run", "kiro", str(self.run_dir), "chat"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_enables_trust_classifier(self) -> None:
        # A new Rex tab does not inherit the variable from the calling Kiro
        # session, and without it Kiro skips the approve-for-me policy.
        result = self.run_kiro()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.env_out.read_text().strip(), "enforce")
        self.assertEqual((self.run_dir / "result.md").read_text().strip(), "done")
        self.assertEqual((self.run_dir / "session_id").read_text().strip(), "s-1")


if __name__ == "__main__":
    unittest.main()
