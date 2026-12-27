"""Regression tests for run_install-skills.sh, run against fake commands."""

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
INSTALL_SKILLS = REPO_ROOT / "run_install-skills.sh"
JQ = shutil.which("jq")

# Writes each call as one line of unit-separated fields, the command name first.
FAKE_LOGGER = """\
#!/bin/sh
{ printf '%s' "${0##*/}"; for a in "$@"; do printf '\\037%s' "$a"; done
  echo; } >> "$FAKE_CALLS"
"""

# Answers `gh api` from canned JSON per repository and applies --jq with the
# real jq, so the script's filter is exercised too. Each repository reports
# "evil" as its default branch, which the script must ignore. Every branch's
# activity is a fresh push, a branch deletion and a zero SHA that must be
# skipped, the aged merge, and an older push, with commits that differ per
# branch. A compare of the aged commit with the branch reports it still on the
# branch unless the repository's behaviour says the branch was rolled back.
FAKE_GH = """\
#!{python}
import datetime, hashlib, json, os, subprocess, sys, urllib.parse
args = sys.argv[1:]
with open(os.environ["FAKE_CALLS"], "a") as f:
    f.write("\\x1f".join(["gh", *args]) + "\\n")
if args[:1] != ["api"]:
    sys.exit(1)
path = args[1].split("?", 1)[0]
parts = path.split("/")
if parts[:1] != ["repos"] or len(parts) not in (3, 4, 5):
    sys.exit(1)
repo = "/".join(parts[1:3])
behaviour = json.loads(os.environ.get("FAKE_GH", "{{}}")).get(repo)
if behaviour == "fail":
    print("gh: HTTP 502", file=sys.stderr)
    sys.exit(1)
now = datetime.datetime.now(datetime.UTC)
def at(days):
    return (now - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
query = urllib.parse.parse_qs(args[1].partition("?")[2])
ref = query.get("ref", [""])[0]
branch = ref.removeprefix("refs/heads/")
def sha(label):
    return hashlib.sha1(f"{{label}}:{{repo}}:{{branch}}".encode()).hexdigest()
def activity(kind, days, after):
    return {{"activity_type": kind, "ref": ref,
            "timestamp": at(days), "after": after}}
if len(parts) == 3:
    body = {{"default_branch": "evil"}}
elif parts[3] == "compare" and len(parts) == 5:
    # A rolled-back branch no longer contains the aged commit.
    status = {{"rolled-back": "diverged", "reset": "behind"}}.get(behaviour, "ahead")
    body = {{"status": status}}
elif parts[3] != "activity" or len(parts) != 4:
    sys.exit(1)
elif behaviour == "empty":
    body = []
elif behaviour == "fresh-only":
    body = [activity("push", 1, sha("fresh"))]
elif behaviour == "bad-sha":
    body = [activity("push", 5, "null")]
else:
    body = [
        activity("push", 1, sha("fresh")),
        activity("branch_deletion", 4.5, "0" * 40),
        activity("force_push", 4.6, "0" * 40),
        activity("pr_merge", 5, sha("aged")),
        activity("push", 9, sha("older")),
    ]
text = json.dumps(body)
if "--jq" in args:
    expression = args[args.index("--jq") + 1]
    result = subprocess.run(
        [os.environ["FAKE_JQ"], "-r", expression],
        input=text, capture_output=True, text=True, check=False,
    )
    sys.stdout.write(result.stdout)
    sys.exit(result.returncode)
sys.stdout.write(text)
"""


# Upstreams whose default branch is not main, as run_install-skills.sh names
# them.
EXPLICIT_BRANCHES = {"upstash/context7": "master"}


def aged_commit(repo: str, branch: str | None = None) -> str:
    branch = branch or EXPLICIT_BRANCHES.get(repo, "main")
    return hashlib.sha1(f"aged:{repo}:{branch}".encode()).hexdigest()


@unittest.skipUnless(JQ, "needs jq to evaluate gh --jq filters")
class InstallSkillsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(tempfile.mkdtemp(dir="/var/tmp")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / "home"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.calls = self.tmp / "calls"
        for name in ("skills", "uv"):
            self.write_executable(name, FAKE_LOGGER)
        self.write_executable("gh", FAKE_GH.format(python=sys.executable))
        # Linux skips the darwin-only checks for agent-desktop and officecli.
        self.write_executable("uname", "#!/bin/sh\necho Linux\n")

    def write_executable(self, name: str, content: str) -> None:
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o755)

    def run_script(
        self, gh: dict[str, str] | None = None, script: str | None = None
    ) -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
        path = INSTALL_SKILLS
        if script is not None:
            path = self.tmp / "install-skills.sh"
            path.write_text(script)
        env = {
            "FAKE_CALLS": str(self.calls),
            "FAKE_GH": json.dumps(gh or {}),
            "FAKE_JQ": str(JQ),
            "HOME": str(self.home),
            "PATH": f"{self.bin}:/usr/bin:/bin",
        }
        result = subprocess.run(
            ["/bin/bash", str(path)],
            capture_output=True,
            text=True,
            env=env,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        lines = self.calls.read_text().splitlines() if self.calls.exists() else []
        calls = [line.split("\x1f") for line in lines]
        return result, calls

    @staticmethod
    def skill_adds(calls: list[list[str]]) -> list[list[str]]:
        return [call for call in calls if call[:2] == ["skills", "add"]]

    def test_third_party_skills_install_from_a_commit_past_the_cooldown(
        self,
    ) -> None:
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)

        adds = self.skill_adds(calls)
        sources = {call[2] for call in adds}
        for repo in ("anthropics/skills", "blader/humanizer", "obra/superpowers"):
            with self.subTest(repo=repo):
                self.assertIn(f"{repo}#{aged_commit(repo)}", sources)
        for source in sources:
            with self.subTest(source=source):
                repo, _, commit = source.partition("#")
                if repo.startswith("rewse/"):
                    # The owner's repositories install from the default branch.
                    self.assertEqual(commit, "")
                    continue
                self.assertEqual(commit, aged_commit(repo))

        lookups = [
            urllib.parse.urlsplit(call[2])
            for call in calls
            if call[0] == "gh" and call[2].split("?", 1)[0].endswith("/activity")
        ]
        self.assertTrue(lookups)
        for endpoint in lookups:
            with self.subTest(endpoint=endpoint):
                # GitHub records when the branch moved; a commit date is
                # whatever the publisher wrote.
                self.assertRegex(endpoint.path, r"^repos/[\w.-]+/[\w.-]+/activity$")
                repo = endpoint.path.removeprefix("repos/").removesuffix("/activity")
                branch = EXPLICIT_BRANCHES.get(repo, "main")
                query = urllib.parse.parse_qs(endpoint.query)
                self.assertEqual(query["ref"], [f"refs/heads/{branch}"])
                self.assertEqual(query["per_page"], ["100"])
        self.assertFalse(
            [call for call in calls if call[0] == "gh" and "/commits" in call[2]]
        )

    def test_checks_the_aged_commit_is_still_on_the_branch(self) -> None:
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        repo = "blader/humanizer"
        self.assertIn(
            f"repos/{repo}/compare/{aged_commit(repo)}...main",
            [call[2] for call in calls if call[0] == "gh"],
        )

    def test_ignores_the_upstream_default_branch(self) -> None:
        # An upstream can make any aged side branch its default, so the branch
        # comes from the script, never from the repository metadata.
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(
            [
                call
                for call in calls
                if call[0] == "gh" and call[2].split("?", 1)[0].count("/") == 2
            ]
        )
        sources = {call[2] for call in self.skill_adds(calls)}
        self.assertNotIn(
            f"blader/humanizer#{aged_commit('blader/humanizer', 'evil')}", sources
        )
        self.assertIn(
            f"blader/humanizer#{aged_commit('blader/humanizer', 'main')}", sources
        )
        self.assertIn(
            f"upstash/context7#{aged_commit('upstash/context7', 'master')}", sources
        )

    def test_explicit_branch_is_honoured(self) -> None:
        script = INSTALL_SKILLS.read_text().replace(
            "install_skills blader/humanizer humanizer",
            "install_skills --branch next blader/humanizer humanizer",
        )
        self.assertIn("--branch next blader/humanizer", script)
        result, calls = self.run_script(script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            [
                "skills",
                "add",
                f"blader/humanizer#{aged_commit('blader/humanizer', 'next')}",
                "--skill",
                "humanizer",
            ],
            [call[:5] for call in self.skill_adds(calls)],
        )
        self.assertIn(
            "repos/blader/humanizer/activity?ref=refs/heads/next&per_page=100",
            [call[2] for call in calls if call[0] == "gh"],
        )

    def test_claude_only_skills_take_an_explicit_branch(self) -> None:
        self.write_executable("claude", "#!/bin/sh\nexit 0\n")
        script = INSTALL_SKILLS.read_text().replace(
            "install_skills_claude_only anthropics/skills pdf",
            "install_skills_claude_only --branch next anthropics/skills pdf",
        )
        self.assertIn("--branch next anthropics/skills", script)
        _, calls = self.run_script(script=script)
        source = f"anthropics/skills#{aged_commit('anthropics/skills', 'next')}"
        self.assertIn(
            ["skills", "add", source, "--skill", "pdf", "-g", "--agent", "claude-code"]
            + ["-y"],
            self.skill_adds(calls),
        )

    def test_claude_only_skills_use_the_same_commit(self) -> None:
        self.write_executable("claude", "#!/bin/sh\nexit 0\n")
        _, calls = self.run_script()
        source = f"anthropics/skills#{aged_commit('anthropics/skills')}"
        self.assertIn(
            ["skills", "add", source, "--skill", "pdf", "-g", "--agent", "claude-code"]
            + ["-y"],
            self.skill_adds(calls),
        )

    def test_own_repositories_track_their_default_branch(self) -> None:
        script = INSTALL_SKILLS.read_text().replace(
            "install_skills blader/humanizer humanizer",
            "install_skills rewse/humanizer humanizer",
        )
        self.assertIn("rewse/humanizer", script)
        _, calls = self.run_script(script=script)
        self.assertIn("rewse/humanizer", [call[2] for call in self.skill_adds(calls)])
        self.assertFalse(
            [call for call in calls if call[0] == "gh" and "rewse/" in call[2]]
        )

    def test_installs_every_openscreen_skill(self) -> None:
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        source = f"getopenscreen/openscreen#{aged_commit('getopenscreen/openscreen')}"
        self.assertIn(
            source, [call[2] for call in self.skill_adds(calls) if call[4] == "*"]
        )

    def test_keeps_installed_skills_when_no_aged_commit_resolves(self) -> None:
        for behaviour in (
            "bad-sha",
            "empty",
            "fail",
            "fresh-only",
            "reset",
            "rolled-back",
        ):
            with self.subTest(behaviour=behaviour):
                self.calls.unlink(missing_ok=True)
                result, calls = self.run_script(gh={"blader/humanizer": behaviour})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Warning", result.stderr)
                self.assertIn("blader/humanizer", result.stderr)
                sources = [call[2] for call in self.skill_adds(calls)]
                self.assertFalse([s for s in sources if s.startswith("blader/")])
                self.assertIn(
                    f"obra/superpowers#{aged_commit('obra/superpowers')}", sources
                )

    def test_agentcore_gateway_skill_is_not_installed(self) -> None:
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        sources = [call[2] for call in self.skill_adds(calls)]
        self.assertFalse([s for s in sources if s.startswith("aws-samples/")])

    def test_installed_agentcore_gateway_skill_is_uninstalled(self) -> None:
        self.write_executable(
            "skills",
            FAKE_LOGGER
            + 'if [ "$1" = list ]; then echo \'[{"name": "agentcore-websearch"}]\'; fi\n',
        )
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["skills", "remove", "-g", "-y", "agentcore-websearch"], calls)

    def test_ppt_master_and_its_venv_are_removed(self) -> None:
        data = self.home / ".local/share/ppt-master"
        (data / "venv/bin").mkdir(parents=True)
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        sources = [call[2] for call in self.skill_adds(calls)]
        self.assertFalse([s for s in sources if s.startswith("hugohe3/")])
        self.assertFalse([call for call in calls if call[0] == "uv"])
        self.assertFalse(data.exists())

    def test_installed_ppt_master_is_uninstalled(self) -> None:
        self.write_executable(
            "skills",
            FAKE_LOGGER
            + 'if [ "$1" = list ]; then echo \'[{"name": "ppt-master"}]\'; fi\n',
        )
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["skills", "remove", "-g", "-y", "ppt-master"], calls)

    @unittest.skipIf(os.geteuid() == 0, "root deletes read-only directories")
    def test_failing_to_delete_the_ppt_master_venv_is_a_failure(self) -> None:
        venv = self.home / ".local/share/ppt-master/venv"
        (venv / "lib").mkdir(parents=True)
        venv.chmod(0o500)
        self.addCleanup(venv.chmod, 0o700)
        result, _ = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("ppt-master virtual environment", result.stderr)


if __name__ == "__main__":
    unittest.main()
