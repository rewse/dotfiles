"""Tests for the modify scripts that register hooks for Claude Code and Codex."""

import json
import pathlib
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATES = {
    "claude": REPO_ROOT / "dot_claude/modify_settings.json.tmpl",
    "codex": REPO_ROOT / "dot_codex/modify_private_hooks.json.tmpl",
}


def render(template: pathlib.Path, stdin: str) -> str:
    script = template.read_text().replace("{{ .chezmoi.homeDir }}", "/home/u")
    return subprocess.run(
        ["bash", "-c", script], input=stdin, capture_output=True, text=True, check=True
    ).stdout


def stop_commands(text: str) -> list[str]:
    stop = json.loads(text)["hooks"].get("Stop", [])
    return [hook["command"] for entry in stop for hook in entry["hooks"]]


class RemovedHookTest(unittest.TestCase):
    def test_does_not_register_away_continue(self) -> None:
        for agent, template in TEMPLATES.items():
            with self.subTest(agent=agent):
                commands = stop_commands(render(template, ""))
                self.assertFalse(any("away-continue" in c for c in commands))

    def test_deletes_an_existing_away_continue_entry(self) -> None:
        for agent, template in TEMPLATES.items():
            with self.subTest(agent=agent):
                away = f"/home/u/.agents/hooks/away-continue.py {agent}"
                registered = json.loads(render(template, ""))
                registered["hooks"].setdefault("Stop", []).append(
                    {"hooks": [{"type": "command", "command": away}]}
                )
                registered["hooks"]["Stop"].append(
                    {"hooks": [{"type": "command", "command": "/other/hook"}]}
                )
                once = render(template, json.dumps(registered))
                commands = stop_commands(once)
                self.assertNotIn(away, commands)
                self.assertIn("/other/hook", commands)
                self.assertEqual(render(template, once), once)


if __name__ == "__main__":
    unittest.main()
