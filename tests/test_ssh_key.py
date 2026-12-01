"""Tests for where the personal SSH key lives and how git reaches GitHub."""

import pathlib
import shutil
import subprocess
import tempfile
import tomllib
import unittest

from tests import chezmoi_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT_CONFIG = REPO_ROOT / "dot_config" / "git" / "config.tmpl"
AGENT = (
    REPO_ROOT
    / "dot_config"
    / "private_1Password"
    / "private_ssh"
    / "private_agent.toml"
)


def insteadof(chezmoi_data: dict[str, str]) -> str:
    rendered = chezmoi_template.execute_template(GIT_CONFIG.read_text(), chezmoi_data)
    if rendered.returncode != 0:
        raise AssertionError(rendered.stderr)
    with tempfile.NamedTemporaryFile("w", suffix=".gitconfig") as config:
        config.write(rendered.stdout)
        config.flush()
        return subprocess.run(
            [
                "git",
                "config",
                "--file",
                config.name,
                "--get",
                "url.https://github.com/.insteadof",
            ],
            capture_output=True,
            check=False,
            text=True,
        ).stdout.strip()


class SshKeyTest(unittest.TestCase):
    def test_agent_offers_only_the_ed25519_key(self) -> None:
        agent = tomllib.loads(AGENT.read_text())
        self.assertEqual(
            agent["ssh-keys"],
            [{"vault": "chezmoi", "item": "ejkfo4r2wb45tll2zyllwnavnq"}],
        )

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_macs_reach_github_over_https(self) -> None:
        self.assertEqual(
            insteadof({"os": "darwin", "hostname": "youth", "homeDir": "/Users/test"}),
            "git@github.com:",
        )

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_linux_hosts_reach_github_over_ssh(self) -> None:
        self.assertEqual(
            insteadof({"os": "linux", "hostname": "fox", "homeDir": "/home/test"}), ""
        )


def rendered_lines(name: str, chezmoi_data: dict[str, str]) -> list[str]:
    rendered = chezmoi_template.execute_template(
        (REPO_ROOT / name).read_text(), chezmoi_data
    )
    if rendered.returncode != 0:
        raise AssertionError(rendered.stderr)
    return rendered.stdout.splitlines()


KEY_FILES = (".ssh/id_rsa", ".ssh/id_rsa.pub")


class PersonalKeyFileTest(unittest.TestCase):
    def test_no_source_writes_the_private_key(self) -> None:
        self.assertFalse(
            (REPO_ROOT / "private_dot_ssh" / "private_id_rsa.tmpl").exists()
        )
        self.assertFalse((REPO_ROOT / "private_dot_ssh" / "id_rsa.pub.tmpl").exists())

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_linux_hosts_remove_the_deployed_key_files(self) -> None:
        for hostname in ("fox", "htch-runtime"):
            lines = rendered_lines(
                ".chezmoiremove",
                {"os": "linux", "hostname": hostname, "homeDir": "/home/test"},
            )
            for path in KEY_FILES:
                with self.subTest(hostname=hostname, path=path):
                    self.assertIn(path, lines)

    # The Macs never got these files from chezmoi, so a key file there is the
    # user's own.
    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_macs_keep_their_local_key_files(self) -> None:
        data = {"os": "darwin", "hostname": "youth", "homeDir": "/Users/test"}
        for name in (".chezmoiremove", ".chezmoiignore"):
            lines = rendered_lines(name, data)
            for path in KEY_FILES:
                with self.subTest(name=name, path=path):
                    self.assertNotIn(path, lines)


if __name__ == "__main__":
    unittest.main()
