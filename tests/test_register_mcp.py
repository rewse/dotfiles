"""Regression tests for run_register-mcp.sh.tmpl, run against fake CLIs."""

import pathlib
import shutil
import subprocess
import tempfile
import unittest

from chezmoi_template import execute_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
REGISTER_MCP = REPO_ROOT / "run_register-mcp.sh.tmpl"
OPENSCREEN = "/Applications/Openscreen.app/Contents/MacOS/Openscreen"

# Logs each call as one line of unit-separated fields, the command name first.
# `mcp get` succeeds for names in $FAKE_REGISTERED (comma-separated); `mcp add`
# fails when this CLI's name is in $FAKE_FAIL.
FAKE_CLI = """\
#!/bin/sh
name="${0##*/}"
{ printf '%s' "$name"; for a in "$@"; do printf '\\037%s' "$a"; done
  echo; } >> "$FAKE_CALLS"
if [ "$1 $2" = "mcp get" ]; then
  case ",$FAKE_REGISTERED," in *",$3,"*) exit 0 ;; esac
  exit 1
fi
if [ "$1 $2" = "mcp add" ]; then
  case ",$FAKE_FAIL," in *",$name,"*) exit 1 ;; esac
fi
exit 0
"""


class RegisterMcpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.calls = self.tmp / "calls"

    def run_script(
        self,
        os_name: str,
        registered: str = "",
        fail: str = "",
        clis: tuple[str, ...] = ("claude", "codex"),
        claude_config: str | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
        home = self.tmp / "home"
        home.mkdir(exist_ok=True)
        if claude_config is not None:
            (home / ".claude.json").write_text(claude_config)
        for cli in clis:
            path = self.bin / cli
            path.write_text(FAKE_CLI)
            path.chmod(0o755)
        rendered = execute_template(
            REGISTER_MCP.read_text(),
            {"os": os_name, "homeDir": str(home)},
        )
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        script = self.tmp / "register-mcp.sh"
        script.write_text(rendered.stdout)
        result = subprocess.run(
            ["/bin/bash", str(script)],
            capture_output=True,
            text=True,
            env={
                "FAKE_CALLS": str(self.calls),
                "FAKE_FAIL": fail,
                "FAKE_REGISTERED": registered,
                "PATH": f"{self.bin}:/usr/bin:/bin",
            },
            stdin=subprocess.DEVNULL,
            check=False,
        )
        lines = self.calls.read_text().splitlines() if self.calls.exists() else []
        return result, [line.split("\x1f") for line in lines]

    @staticmethod
    def adds(calls: list[list[str]]) -> list[list[str]]:
        return [call for call in calls if call[1:3] == ["mcp", "add"]]

    def test_darwin_registers_openscreen_with_both_clis(self) -> None:
        result, calls = self.run_script("darwin")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.adds(calls),
            [
                ["claude", "mcp", "add", "--scope", "user", "openscreen", "--"]
                + [OPENSCREEN, "mcp"],
                ["codex", "mcp", "add", "openscreen", "--", OPENSCREEN, "mcp"],
            ],
        )

    def test_skips_registered_servers(self) -> None:
        result, calls = self.run_script(
            "darwin",
            registered="openscreen",
            claude_config='{"mcpServers": {"openscreen": {"command": "x"}}}',
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["codex", "mcp", "get", "openscreen"], calls)
        self.assertEqual(self.adds(calls), [])

    def test_claude_check_does_not_start_the_server(self) -> None:
        # `claude mcp get` health-checks the server, which would launch
        # OpenScreen on every apply; the check reads ~/.claude.json instead.
        result, calls = self.run_script(
            "darwin", registered="openscreen", claude_config='{"projects": {}}'
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(["claude", "mcp", "get", "openscreen"], calls)
        self.assertIn(
            ["claude", "mcp", "add", "--scope", "user", "openscreen", "--"]
            + [OPENSCREEN, "mcp"],
            calls,
        )

    def test_skips_missing_clis(self) -> None:
        result, calls = self.run_script("darwin", clis=())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [])

    def test_linux_registers_nothing(self) -> None:
        result, calls = self.run_script("linux")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.adds(calls), [])

    def test_failure_continues_and_exits_nonzero(self) -> None:
        result, calls = self.run_script("darwin", fail="claude")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Warning", result.stderr)
        self.assertIn(
            ["codex", "mcp", "add", "openscreen", "--", OPENSCREEN, "mcp"], calls
        )

    def test_registers_even_when_the_command_is_missing(self) -> None:
        # Registration must not wait for the app: chezmoi can apply before
        # ansible-playbooks installs OpenScreen.
        present = pathlib.Path(OPENSCREEN).exists()
        result, calls = self.run_script("darwin")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.adds(calls)), 2, f"app present: {present}")


if __name__ == "__main__":
    unittest.main()
