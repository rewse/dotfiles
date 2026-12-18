"""Checks the LaunchAgent that runs track-config-drift."""

import pathlib
import unittest

from chezmoi_template import execute_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PLIST_SOURCE = "private_Library/LaunchAgents/local.track-config-drift.plist.tmpl"
PLIST = REPO_ROOT / PLIST_SOURCE
RELOAD = REPO_ROOT / "run_onchange_after_reload-track-config-drift.sh.tmpl"


class ConfigDriftAgentTest(unittest.TestCase):
    def render(self, path: pathlib.Path, os_name: str = "darwin") -> str:
        result = execute_template(
            path.read_text(),
            {"homeDir": "/Users/example", "hostname": "host", "os": os_name},
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_launch_agent_logs_under_user_library(self) -> None:
        plist = self.render(PLIST)

        self.assertNotIn("/tmp", plist)
        self.assertIn(
            "<string>/Users/example/Library/Logs/track-config-drift.log</string>",
            plist,
        )

    def test_reload_script_replaces_launch_agent_when_plist_changes(self) -> None:
        template = RELOAD.read_text()

        self.assertIn(f'include "{PLIST_SOURCE}" | sha256sum', template)
        script = self.render(RELOAD)
        self.assertIn("/bin/launchctl bootout", script)
        self.assertIn("/bin/launchctl bootstrap", script)
        self.assertIn("/usr/bin/id -u", script)
        self.assertIn("/Users/example/Library/LaunchAgents/${label}.plist", script)
        self.assertIn('label="local.track-config-drift"', script)

    def test_reload_script_does_nothing_off_macos(self) -> None:
        script = self.render(RELOAD, "linux")

        self.assertNotIn("launchctl", script)


if __name__ == "__main__":
    unittest.main()
