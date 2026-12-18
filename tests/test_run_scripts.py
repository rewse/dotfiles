"""Checks the ordering prefixes of chezmoi run scripts."""

import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

# Scripts that must run after other targets or scripts; each says why in a
# comment.
AFTER_SCRIPTS = {
    "run_after_sync-muse-skills.sh.tmpl",
    "run_onchange_after_reload-local-cache-cleanup.sh.tmpl",
    "run_onchange_after_reload-track-config-drift.sh.tmpl",
}


class RunScriptOrderTest(unittest.TestCase):
    def test_only_dependent_scripts_run_after(self) -> None:
        after = {
            path.name
            for path in REPO_ROOT.glob("run_*")
            if "_after_" in path.name or path.name.startswith("run_after_")
        }
        self.assertEqual(after, AFTER_SCRIPTS)

    def test_after_scripts_state_their_dependency(self) -> None:
        for name in AFTER_SCRIPTS:
            with self.subTest(name=name):
                self.assertIn("after", (REPO_ROOT / name).read_text().lower())


if __name__ == "__main__":
    unittest.main()
