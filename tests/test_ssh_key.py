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
    def test_agent_offers_only_the_rsa_key(self) -> None:
        agent = tomllib.loads(AGENT.read_text())
        self.assertEqual(
            agent["ssh-keys"],
            [{"vault": "chezmoi", "item": "p3c4omb6bczn6d2uubvu453yxi"}],
        )

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_every_host_reaches_github_over_https(self) -> None:
        for chezmoi_data in (
            {"os": "darwin", "hostname": "youth", "homeDir": "/Users/test"},
            {"os": "linux", "hostname": "alfa", "homeDir": "/home/test"},
            {"os": "linux", "hostname": "fox", "homeDir": "/home/test"},
            {"os": "linux", "hostname": "hotel", "homeDir": "/home/test"},
        ):
            with self.subTest(hostname=chezmoi_data["hostname"]):
                self.assertEqual(insteadof(chezmoi_data), "git@github.com:")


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
