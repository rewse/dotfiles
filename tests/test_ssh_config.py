"""Regression tests for the SSH client configuration."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from tests import chezmoi_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SSH_CONFIG = REPO_ROOT / "private_dot_ssh" / "private_config.tmpl"
SSH = shutil.which("ssh")
ALFA_HOSTS = ("alfa", "alfa.rewse.jp", "alfa-vnc", "alfa-rewse-pg", "alfa-northwind")


class RenderedSshConfig:
    """Renders the config for one host and evaluates it with `ssh -G`.

    The config probes alfa with `nc` in a Match exec. A stub `nc` that exits
    with NC_STUB_EXIT stands in for it, so the result does not depend on the
    network the tests run on.
    """

    def __init__(self, chezmoi_data: dict[str, str]) -> None:
        rendered = chezmoi_template.execute_template(
            SSH_CONFIG.read_text(), chezmoi_data
        )
        if rendered.returncode != 0:
            raise AssertionError(rendered.stderr)
        self.tmp = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(self.tmp.name)
        self.config = tmp / "config"
        self.config.write_text(rendered.stdout)
        nc = tmp / "bin" / "nc"
        nc.parent.mkdir()
        nc.write_text('#!/bin/sh\nexit "$NC_STUB_EXIT"\n')
        nc.chmod(0o755)
        ssh_add = nc.parent / "ssh-add"
        ssh_add.write_text(
            '#!/bin/sh\n[ "$SSH_ADD_STUB_EXIT" = hang ] && exec sleep 30\n'
            'exit "$SSH_ADD_STUB_EXIT"\n'
        )
        ssh_add.chmod(0o755)
        self.path = f"{nc.parent}{os.pathsep}{os.environ['PATH']}"

    def cleanup(self) -> None:
        self.tmp.cleanup()

    def options(
        self,
        host: str,
        name: str,
        *,
        reachable: bool = True,
        auth_sock: str = "",
        ssh_add_exit: int | str = 1,
    ) -> set[str]:
        assert SSH is not None
        result = subprocess.run(
            [SSH, "-G", "-F", str(self.config), host],
            capture_output=True,
            check=True,
            timeout=15,
            env={
                **os.environ,
                "NC_STUB_EXIT": "0" if reachable else "1",
                "PATH": self.path,
                "SSH_ADD_STUB_EXIT": str(ssh_add_exit),
                "SSH_AUTH_SOCK": auth_sock,
            },
            text=True,
        )
        return {
            value
            for key, _, value in (
                line.partition(" ") for line in result.stdout.splitlines()
            )
            if key == name
        }


@unittest.skipUnless(SSH and shutil.which("chezmoi"), "needs ssh and chezmoi")
class SshTunnelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rendered = RenderedSshConfig({"os": "darwin", "hostname": "test"})

    @classmethod
    def tearDownClass(cls) -> None:
        cls.rendered.cleanup()

    def options(self, host: str, name: str) -> set[str]:
        return self.rendered.options(host, name)

    def test_plain_alfa_sessions_forward_nothing(self) -> None:
        # Ansible and ordinary logins would otherwise hold the local ports and
        # make a later tunnel fail with "Address already in use".
        for host in ("alfa", "alfa.rewse.jp"):
            with self.subTest(host=host):
                self.assertEqual(self.options(host, "localforward"), set())

    def test_tunnel_aliases_forward_one_port_each_through_alfa(self) -> None:
        for host, forward in (
            ("alfa-vnc", "5901 [localhost]:5901"),
            ("alfa-rewse-pg", "15432 [rewse-pg.rewse.jp]:5432"),
        ):
            with self.subTest(host=host):
                self.assertEqual(self.options(host, "localforward"), {forward})
                self.assertEqual(self.options(host, "hostname"), {"alfa.rewse.jp"})
                self.assertEqual(self.options(host, "user"), {"tats"})


@unittest.skipUnless(SSH and shutil.which("chezmoi"), "needs ssh and chezmoi")
class SshSessionManagerFallbackTest(unittest.TestCase):
    def render(self, chezmoi_data: dict[str, str]) -> RenderedSshConfig:
        rendered = RenderedSshConfig(chezmoi_data)
        self.addCleanup(rendered.cleanup)
        return rendered

    def test_mac_reaches_alfa_directly_when_the_vpn_route_answers(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "test"})
        for host in ALFA_HOSTS:
            with self.subTest(host=host):
                self.assertEqual(rendered.options(host, "proxycommand"), set())

    def test_mac_falls_back_to_session_manager_away_from_home(self) -> None:
        # alfa is in a private subnet that the internet cannot reach, so
        # Session Manager is the only path when the VPN route is absent.
        rendered = self.render({"os": "darwin", "hostname": "test"})
        for host in ALFA_HOSTS:
            with self.subTest(host=host):
                (command,) = rendered.options(host, "proxycommand", reachable=False)
                args = command.split()
                self.assertEqual(args[:3], ["aws", "ssm", "start-session"])
                self.assertEqual(args[args.index("--profile") + 1], "alfa-ssm")
                self.assertEqual(args[args.index("--region") + 1], "ap-northeast-1")
                self.assertRegex(args[args.index("--target") + 1], r"^i-[0-9a-f]{17}$")
                self.assertEqual(
                    args[args.index("--document-name") + 1], "AWS-StartSSHSession"
                )
                # ssh -G leaves ProxyCommand tokens unexpanded.
                self.assertEqual(args[args.index("--parameters") + 1], "portNumber=%p")

    def test_linux_hosts_never_use_session_manager(self) -> None:
        # The home servers always have the VPN route and no Session Manager
        # plugin.
        rendered = self.render({"os": "linux", "hostname": "fox"})
        for host in ALFA_HOSTS:
            with self.subTest(host=host):
                self.assertEqual(
                    rendered.options(host, "proxycommand", reachable=False), set()
                )


MANAGED_SERVERS = (
    "fox",
    "fox.rewse.jp",
    "hotel",
    "hotel.rewse.jp",
    "alfa",
    "alfa.rewse.jp",
)
OTHER_HOSTS = (
    "github.com",
    "sierra",
    "youth",
    "alfa-vnc",
    "alfa-rewse-pg",
    "alfa-northwind",
    "example.com",
)


@unittest.skipUnless(SSH and shutil.which("chezmoi"), "needs ssh and chezmoi")
class SshAgentForwardingTest(unittest.TestCase):
    def render(self, chezmoi_data: dict[str, str]) -> RenderedSshConfig:
        rendered = RenderedSshConfig(chezmoi_data)
        self.addCleanup(rendered.cleanup)
        return rendered

    def test_agent_is_forwarded_only_to_the_managed_servers(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "test"})
        for host in MANAGED_SERVERS:
            with self.subTest(host=host):
                self.assertEqual(rendered.options(host, "forwardagent"), {"yes"})
        for host in OTHER_HOSTS:
            with self.subTest(host=host):
                self.assertEqual(rendered.options(host, "forwardagent"), {"no"})

    def test_linux_hosts_forward_no_agent(self) -> None:
        for hostname in ("fox", "htch-runtime"):
            rendered = self.render({"os": "linux", "hostname": hostname})
            for host in MANAGED_SERVERS:
                with self.subTest(hostname=hostname, host=host):
                    self.assertEqual(rendered.options(host, "forwardagent"), {"no"})


PQ_KEX = {
    "mlkem768x25519-sha256,sntrup761x25519-sha512,sntrup761x25519-sha512@openssh.com"
}


@unittest.skipUnless(SSH and shutil.which("chezmoi"), "needs ssh and chezmoi")
class SshKexTest(unittest.TestCase):
    def render(self, chezmoi_data: dict[str, str]) -> RenderedSshConfig:
        rendered = RenderedSshConfig(chezmoi_data)
        self.addCleanup(rendered.cleanup)
        return rendered

    # macOS's /etc/ssh/crypto.conf puts ecdh-sha2-nistp256 first, and ssh takes
    # the first value it reads, so every host must get the setting from here.
    def test_macs_use_only_post_quantum_kex(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "test"})
        for host in MANAGED_SERVERS + OTHER_HOSTS:
            for reachable in (True, False):
                with self.subTest(host=host, reachable=reachable):
                    self.assertEqual(
                        rendered.options(host, "kexalgorithms", reachable=reachable),
                        PQ_KEX,
                    )

    def test_business_mac_uses_only_post_quantum_kex(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "7cf34ded5d65"})
        for host in MANAGED_SERVERS + OTHER_HOSTS + ("ssh.gitlab.aws.dev",):
            with self.subTest(host=host):
                self.assertEqual(rendered.options(host, "kexalgorithms"), PQ_KEX)

    # git.amazon.com offers no hybrid; P-521 and P-384 are the curves the NSA's
    # December 2026 advisory leaves unflagged.
    def test_git_amazon_falls_back_to_large_nist_curves(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "7cf34ded5d65"})
        (pq,) = PQ_KEX
        self.assertEqual(
            rendered.options("git.amazon.com", "kexalgorithms"),
            {pq + ",ecdh-sha2-nistp521,ecdh-sha2-nistp384"},
        )
        personal = self.render({"os": "darwin", "hostname": "youth"})
        self.assertEqual(personal.options("git.amazon.com", "kexalgorithms"), PQ_KEX)

    # OpenSSH 9.6 on the Ubuntu hosts does not know mlkem768x25519-sha256 and
    # refuses a config that names it; the raspberrypi role sets their kex.
    def test_linux_hosts_keep_the_default_kex(self) -> None:
        rendered = self.render({"os": "linux", "hostname": "fox"})
        self.assertNotEqual(rendered.options("fox", "kexalgorithms"), PQ_KEX)


RSA_HOST_KEYS = {"rsa-sha2-512,rsa-sha2-256"}


@unittest.skipUnless(SSH and shutil.which("chezmoi"), "needs ssh and chezmoi")
class SshRsaTest(unittest.TestCase):
    def render(self, chezmoi_data: dict[str, str]) -> RenderedSshConfig:
        rendered = RenderedSshConfig(chezmoi_data)
        self.addCleanup(rendered.cleanup)
        return rendered

    def test_macs_use_rsa_host_keys(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "test"})
        for host in MANAGED_SERVERS + OTHER_HOSTS:
            for reachable in (True, False):
                with self.subTest(host=host, reachable=reachable):
                    self.assertEqual(
                        rendered.options(
                            host, "hostkeyalgorithms", reachable=reachable
                        ),
                        RSA_HOST_KEYS,
                    )

    # On the business Mac only this account's hosts and GitHub require RSA host
    # keys. Restricting or even reordering for work hosts would make ssh pick
    # RSA where known_hosts holds only another type, and refuse the host.
    def test_business_mac_requires_rsa_host_keys_only_for_own_hosts(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "7cf34ded5d65"})
        for host in MANAGED_SERVERS + ("sierra", "youth", "github.com"):
            with self.subTest(host=host):
                self.assertEqual(
                    rendered.options(host, "hostkeyalgorithms"), RSA_HOST_KEYS
                )
        for host in ("ssh.gitlab.aws.dev", "git.amazon.com", "example.com"):
            with self.subTest(host=host):
                (value,) = rendered.options(host, "hostkeyalgorithms")
                self.assertFalse(value.startswith("rsa-sha2-512"))

    # .chezmoiremove deletes ~/.ssh/id_rsa on Linux hosts, so Muse's key must
    # not use that name.
    def test_muse_uses_its_rsa_key_and_rsa_host_keys(self) -> None:
        rendered = self.render({"os": "linux", "hostname": "htch-runtime"})
        for host in ("fox", "hotel", "github.com"):
            with self.subTest(host=host):
                self.assertEqual(
                    rendered.options(host, "identityfile"),
                    {"/home/hatch/.ssh/id_rsa_muse"},
                )
                self.assertEqual(
                    rendered.options(host, "hostkeyalgorithms"), RSA_HOST_KEYS
                )


REX_SOCK = "/Users/u/Library/Application Support/rex/agent/abc/t-123"
# ssh -G prints IdentityAgent with ~ expanded.
ONEPASSWORD = str(
    pathlib.Path.home()
    / "Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"
)


@unittest.skipUnless(SSH and shutil.which("chezmoi"), "needs ssh and chezmoi")
class SshForwardedAgentTest(unittest.TestCase):
    """A Rex terminal's agent holds keys only while `rex forward ssh-agent` runs.

    A stub `ssh-add` that exits with SSH_ADD_STUB_EXIT stands in for asking
    the agent whether it holds keys.
    """

    def render(self, chezmoi_data: dict[str, str]) -> RenderedSshConfig:
        rendered = RenderedSshConfig(chezmoi_data)
        self.addCleanup(rendered.cleanup)
        return rendered

    def macs(self) -> list[RenderedSshConfig]:
        return [
            self.render({"os": "darwin", "hostname": hostname})
            for hostname in ("test", "7cf34ded5d65")
        ]

    def test_rex_terminal_with_keys_uses_its_agent(self) -> None:
        for rendered in self.macs():
            for host in MANAGED_SERVERS + OTHER_HOSTS:
                with self.subTest(host=host):
                    self.assertEqual(
                        rendered.options(
                            host, "identityagent", auth_sock=REX_SOCK, ssh_add_exit=0
                        ),
                        {"SSH_AUTH_SOCK"},
                    )

    def test_rex_terminal_without_keys_uses_1password(self) -> None:
        # 1 is an agent with no keys; 2 is an agent that does not answer, such
        # as one whose forward is orphaned.
        for rendered in self.macs():
            for exit_code in (1, 2):
                for host in MANAGED_SERVERS + OTHER_HOSTS:
                    with self.subTest(exit_code=exit_code, host=host):
                        self.assertEqual(
                            rendered.options(
                                host,
                                "identityagent",
                                auth_sock=REX_SOCK,
                                ssh_add_exit=exit_code,
                            ),
                            {ONEPASSWORD},
                        )

    def test_rex_terminal_whose_agent_hangs_uses_1password(self) -> None:
        # A forward whose client vanished without closing its connection can
        # leave the socket accepting and never answering.
        rendered = self.macs()[0]
        self.assertEqual(
            rendered.options(
                "github.com", "identityagent", auth_sock=REX_SOCK, ssh_add_exit="hang"
            ),
            {ONEPASSWORD},
        )

    def test_other_agents_with_keys_do_not_replace_1password(self) -> None:
        # Tools outside Rex can load keys into the macOS launchd agent.
        for rendered in self.macs():
            for sock in ("/private/tmp/com.apple.launchd.x/Listeners", ""):
                for host in MANAGED_SERVERS + OTHER_HOSTS:
                    with self.subTest(sock=sock, host=host):
                        self.assertEqual(
                            rendered.options(
                                host, "identityagent", auth_sock=sock, ssh_add_exit=0
                            ),
                            {ONEPASSWORD},
                        )

    def test_linux_hosts_never_use_the_forwarded_agent(self) -> None:
        rendered = self.render({"os": "linux", "hostname": "fox"})
        for host in MANAGED_SERVERS + OTHER_HOSTS:
            with self.subTest(host=host):
                self.assertNotIn(
                    "SSH_AUTH_SOCK",
                    rendered.options(
                        host, "identityagent", auth_sock=REX_SOCK, ssh_add_exit=0
                    ),
                )


if __name__ == "__main__":
    unittest.main()
