"""Tests for the modify script that renders Rex's init.lua."""

import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from typing import Any

from chezmoi_template import execute_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MODIFY = REPO_ROOT / "dot_config/rex/modify_init.lua.tmpl"
BASE_PATH = REPO_ROOT / ".chezmoitemplates/rex-init.lua"
SYSTEM_PYTHON = pathlib.Path("/usr/bin/python3")
REX = shutil.which("rex")
AGENT_SOCK = str(
    pathlib.Path.home()
    / "Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"
)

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


@unittest.skipUnless(REX, "needs the rex CLI, whose Lua runs the config")
class RexSshAgentActionsTest(unittest.TestCase):
    """Checks the SSH agent forward actions with the Lua bundled in Rex.

    Loading the config in `rex do` defines its actions but binds no keys and
    sets nothing, so the tests have no side effects.
    """

    def lua(self, expression: str) -> Any:
        """Loads the base config and returns expression's value, as JSON."""
        assert REX is not None
        with tempfile.TemporaryDirectory() as tmp:
            script = pathlib.Path(tmp) / "driver.lua"
            script.write_text(
                f"dofile({json.dumps(str(BASE_PATH))})\n"
                f"print(rex.json.encode({expression}))\n"
            )
            result = subprocess.run(
                [REX, "do", str(script)], capture_output=True, text=True, check=False
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_config_loads_with_both_actions(self) -> None:
        assert REX is not None
        result = subprocess.run(
            [REX, "config", "check", str(BASE_PATH)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("actions: 2", result.stdout)
        self.assertIn("bindings: 15", result.stdout)

    def test_cmd_keys_never_reach_the_terminal(self) -> None:
        bindings = self.lua(
            "(function() local t = {} for _, b in ipairs(rex.bindings()) do "
            't[b.key] = b.action or "function" end return t end)()'
        )
        self.assertEqual(bindings["cmd+a"], "pane.select_all")
        self.assertEqual(bindings["cmd+c"], "pane.copy")
        self.assertEqual(bindings["cmd+v"], "pane.paste")
        for letter in "beijlosuxz":
            self.assertEqual(bindings[f"cmd+{letter}"], "function", letter)

    def test_forward_argv_omits_server_for_a_local_session(self) -> None:
        argv = self.lua('rex_ssh_agent.forward_argv({ session_id = "session:x" })')
        self.assertEqual(
            argv[1:], ["forward", "ssh-agent", "-s", "session:x", "--agent", AGENT_SOCK]
        )
        self.assertTrue(str(argv[0]).endswith("/Contents/MacOS/rex"))

    def test_forward_argv_targets_the_owning_server(self) -> None:
        argv = self.lua(
            'rex_ssh_agent.forward_argv({ session_id = "session:x", server = "home" })'
        )
        self.assertEqual(argv[1:5], ["-S", "home", "forward", "ssh-agent"])

    def test_list_and_close_argv_target_the_session(self) -> None:
        ctx = '{ session_id = "session:x", server = "home" }'
        self.assertEqual(
            self.lua(f"rex_ssh_agent.list_argv({ctx})")[1:],
            ["-S", "home", "forward", "ls", "-s", "session:x", "--json"],
        )
        self.assertEqual(
            self.lua(f'rex_ssh_agent.close_argv({ctx}, {{ "block:a" }})')[1:],
            ["-S", "home", "forward", "close", "-s", "session:x", "block:a"],
        )

    def start_forward(
        self, command: str, active: str
    ) -> subprocess.CompletedProcess[str]:
        """Runs start_forward on command with an is_active that returns active."""
        assert REX is not None
        with tempfile.TemporaryDirectory() as tmp:
            script = pathlib.Path(tmp) / "driver.lua"
            script.write_text(
                f"dofile({json.dumps(str(BASE_PATH))})\n"
                f"print(rex_ssh_agent.start_forward({command}, "
                f"function() return {active} end))\n"
            )
            return subprocess.run(
                [REX, "do", str(script)], capture_output=True, text=True, check=False
            )

    def test_start_forward_reports_a_command_that_exits_at_once(self) -> None:
        # rex forward ssh-agent exits at once when the server is unreachable.
        result = self.start_forward(
            '{ "/bin/sh", "-c", "echo down >&2; exit 1" }', "false"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("down", result.stderr)

    def test_start_forward_waits_until_the_forward_is_active(self) -> None:
        result = self.start_forward('{ "/bin/sleep", "3" }', "true")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "active"))

    def test_start_forward_reports_a_forward_that_never_becomes_active(self) -> None:
        result = self.start_forward('{ "/bin/sleep", "10" }', "false")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "pending"))

    def test_forward_active_needs_an_active_1password_forward(self) -> None:
        def active(*forwards: dict[str, str]) -> Any:
            listing = json.dumps({"forwards": list(forwards)})
            return self.lua(
                f"rex_ssh_agent.forward_active(rex.json.decode({json.dumps(listing)}))"
            )

        self.assertIs(active({"state": "active", "connect": AGENT_SOCK}), True)
        self.assertIs(active({"state": "orphaned", "connect": AGENT_SOCK}), False)
        self.assertIs(active({"state": "active", "connect": "/tmp/other.sock"}), False)
        self.assertIs(active(), False)

    def test_notify_argv_passes_the_message_as_an_argument(self) -> None:
        # The message travels in argv, so quotes in it need no AppleScript
        # escaping.
        message = 'Forward to "home" failed'
        argv = self.lua(f"rex_ssh_agent.notify_argv({json.dumps(message)})")
        self.assertEqual(argv[0], "/usr/bin/osascript")
        self.assertEqual(argv[-2:], ["--", message])
        self.assertIn("display notification (item 1 of argv)", " ".join(argv))

    def test_forwards_to_close_picks_only_1password_forwards(self) -> None:
        listing = {
            "forwards": [
                {"block_id": "block:a", "connect": AGENT_SOCK},
                {"block_id": "block:b", "connect": "/tmp/other.sock"},
            ]
        }
        ids = self.lua(
            "rex_ssh_agent.forwards_to_close("
            f"rex.json.decode({json.dumps(json.dumps(listing))}))"
        )
        self.assertEqual(ids, ["block:a"])

    def test_forwards_to_close_is_empty_without_forwards(self) -> None:
        # rex.json.encode writes an empty table as {}.
        ids = self.lua(
            "rex_ssh_agent.forwards_to_close(rex.json.decode('{\"forwards\": []}'))"
        )
        self.assertIn(ids, ([], {}))


if __name__ == "__main__":
    unittest.main()
