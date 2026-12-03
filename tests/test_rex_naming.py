"""Regression tests for the Rex tab and session naming hook."""

import json
import pathlib
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
REX_NAMING = REPO_ROOT / "dot_agents/hooks/executable_rex-naming.sh"
KIRO_HOOK = REPO_ROOT / "private_dot_kiro/hooks/rex-naming.json.tmpl"
CLAUDE_TEMPLATE = REPO_ROOT / "dot_claude/modify_settings.json.tmpl"
CODEX_TEMPLATE = REPO_ROOT / "dot_codex/modify_private_hooks.json.tmpl"
INSTALL_SKILLS = REPO_ROOT / "run_install-skills.sh"

BLOCK = "block:aaaa"
WINDOWS = {
    "session_id": "session:1111",
    "label": "wispy-tundra",
    "windows": [
        {
            "window_id": "window:other",
            "label": "Other",
            "layers": [{"blocks": [{"block_id": "block:bbbb"}]}],
        },
        {
            "window_id": "window:mine",
            "label": "Window mine",
            "layers": [
                {"layout": {"block_id": BLOCK}, "blocks": [{"block_id": BLOCK}]}
            ],
        },
    ],
}

FAKE_REX = """#!/bin/sh
echo "$*" >> "$REX_CALLS"
case "$*" in
  *"window ls --json"*) cat "$REX_WINDOWS" ;;
  *"__internal session-start"*) echo "REX CONTEXT" ;;
  *) exit 1 ;;
esac
"""


def render(template: pathlib.Path, stdin: str) -> str:
    script = template.read_text().replace("{{ .chezmoi.homeDir }}", "/home/u")
    return subprocess.run(
        ["bash", "-c", script], input=stdin, capture_output=True, text=True, check=True
    ).stdout


class RexNamingHookTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self.tmpdir.name)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        rex = bin_dir / "rex"
        rex.write_text(FAKE_REX)
        rex.chmod(0o755)
        self.windows = self.tmp / "windows.json"
        self.windows.write_text(json.dumps(WINDOWS))
        self.calls = self.tmp / "calls"
        self.env = {
            "PATH": f"{bin_dir}:/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin",
            "REX_BLOCK": BLOCK,
            "REX_CALLS": str(self.calls),
            "REX_WINDOWS": str(self.windows),
        }

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def run_hook(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(REX_NAMING), *args],
            capture_output=True,
            text=True,
            check=False,
            env={**self.env, **env},
        )

    def test_names_this_tab_and_session(self) -> None:
        result = self.run_hook("claude")
        self.assertEqual(result.returncode, 0)
        out = result.stdout
        self.assertIn("rex window rename window:mine 'Label'", out)
        self.assertIn('labeled "Window mine"', out)
        self.assertIn('labeled "wispy-tundra", which holds 2 tab(s)', out)
        self.assertIn("rex session rename 'label'", out)
        self.assertNotIn("window:other", out)
        self.assertNotIn("REX CONTEXT", out)

    def test_kiro_also_gets_rex_context_without_session_naming(self) -> None:
        result = self.run_hook("kiro")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith("REX CONTEXT\n"))
        self.assertIn("rex window rename window:mine", result.stdout)
        calls = self.calls.read_text()
        self.assertIn(
            "__internal session-start --agent kiro --feature-session-naming=false",
            calls,
        )

    def test_silent_outside_rex(self) -> None:
        result = self.run_hook("codex", REX_BLOCK="")
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertFalse(self.calls.exists())

    def test_silent_when_server_fails(self) -> None:
        self.windows.unlink()
        result = self.run_hook("codex")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_silent_when_block_is_not_listed(self) -> None:
        result = self.run_hook("codex", REX_BLOCK="block:missing")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_rejects_unknown_agent(self) -> None:
        result = self.run_hook("opencode")
        self.assertEqual(result.returncode, 1)
        self.assertIn("usage:", result.stderr)


class RexNamingRegistrationTest(unittest.TestCase):
    def test_kiro_hook_file(self) -> None:
        config = json.loads(
            KIRO_HOOK.read_text().replace("{{ .chezmoi.homeDir }}", "/home/u")
        )
        self.assertEqual(config["version"], "v1")
        self.assertEqual(
            [(h["trigger"], h["action"]["command"]) for h in config["hooks"]],
            [("SessionStart", "/home/u/.agents/hooks/rex-naming.sh kiro")],
        )

    def test_claude_and_codex_templates_register_the_hook(self) -> None:
        for template, agent, matcher in (
            (CLAUDE_TEMPLATE, "claude", "startup|clear"),
            (CODEX_TEMPLATE, "codex", "^(startup|clear)$"),
        ):
            with self.subTest(agent=agent):
                first = render(template, "{}")
                entry = {
                    "matcher": matcher,
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"/home/u/.agents/hooks/rex-naming.sh {agent}",
                            "timeout": 10,
                        }
                    ],
                }
                self.assertIn(entry, json.loads(first)["hooks"]["SessionStart"])
                self.assertEqual(render(template, first), first)

    def test_rex_setup_turns_off_its_session_naming(self) -> None:
        self.assertIn(
            '"$REX_BIN" skill setup --session-naming=false < /dev/null',
            INSTALL_SKILLS.read_text(),
        )


if __name__ == "__main__":
    unittest.main()
