from __future__ import annotations

import unittest
from pathlib import Path

from skill_docs import psql_commands
from skill_docs import runs_sql_file

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "dot_agents/skills/gnucash"
SKILL = SKILL_DIR / "SKILL.md"


class GnuCashSkillDocsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SKILL.read_text(encoding="utf-8")
        self.commands = psql_commands(self.text)

    def test_every_psql_command_sets_verified_tls_inline(self):
        self.assertGreaterEqual(len(self.commands), 3)
        for command in self.commands:
            with self.subTest(command=command[:80]):
                self.assertIn("PGSSLMODE=verify-full ", command)
                self.assertIn("PGSSLROOTCERT=", command)

    def test_query_commands_are_read_only(self):
        queries = [command for command in self.commands if not runs_sql_file(command)]
        self.assertGreaterEqual(len(queries), 1)
        for command in queries:
            with self.subTest(command=command[:80]):
                self.assertIn("default_transaction_read_only=on", command)

    def test_write_commands_are_not_read_only(self):
        writes = [command for command in self.commands if runs_sql_file(command)]
        self.assertGreaterEqual(len(writes), 2)
        for command in writes:
            with self.subTest(command=command[:80]):
                self.assertIn("ON_ERROR_STOP=1", command)
                self.assertNotIn("default_transaction_read_only", command)

    def test_database_item_is_read_by_id(self):
        self.assertIn("op://gnucash/n4k5eoi3jxo7ynmsfxisls7liu/server", self.text)

    def test_tunnel_access_keeps_host_verification(self):
        self.assertIn("export PGHOSTADDR=127.0.0.1", self.text)

    def test_post_write_check_reads_transactions(self):
        writes = self.text.split("## Writes", 1)[1]
        self.assertIn("LEFT JOIN transactions t ON t.guid = g.tx_guid", writes)
        self.assertIn("deleted_guids", writes)

    def test_deletion_removes_and_checks_slots(self):
        writes = self.text.split("## Writes", 1)[1]
        self.assertIn("DELETE FROM slots WHERE id IN (SELECT id FROM owned)", writes)
        self.assertIn("c.obj_guid = f.guid_val", writes)
        self.assertIn("WHERE f.slot_type IN (8, 9)", writes)
        self.assertIn("SELECT 'slot', obj_guid FROM slots", writes)
        self.assertIn("deleted_split_guids", writes)

    def test_subtree_filter_does_not_use_like_wildcards(self):
        queries = (SKILL_DIR / "references/queries.md").read_text(encoding="utf-8")
        self.assertNotIn("LIKE :'account_path'", queries)
        self.assertIn("left(p.path, length(:'account_path') + 1)", queries)

    def test_monthly_totals_are_split_by_commodity(self):
        queries = (SKILL_DIR / "references/queries.md").read_text(encoding="utf-8")
        self.assertIn("GROUP BY month, cm.namespace, cm.mnemonic", queries)

    def test_writes_assert_row_counts_inside_the_transaction(self):
        writes = self.text.split("## Writes", 1)[1]
        self.assertIn("RETURNING 1", writes)
        self.assertIn("1 / (CASE WHEN COUNT(*) =", writes)

    def test_post_write_balance_check_is_exact(self):
        writes = self.text.split("## Writes", 1)[1]
        self.assertIn("COUNT(DISTINCT s.value_denom) > 1", writes)
        self.assertNotIn("SUM(s.value_num::numeric / s.value_denom) <> 0", writes)

    def test_query_recipes_live_in_reference(self):
        self.assertIn("](references/queries.md)", self.text)
        self.assertNotIn("WITH RECURSIVE path_list", self.text)

    def test_skill_is_self_contained(self):
        documents = [SKILL, *sorted((SKILL_DIR / "references").glob("*.md"))]
        for document in documents:
            with self.subTest(document=document.name):
                text = document.read_text(encoding="utf-8")
                self.assertNotIn("](../", text)
                self.assertNotIn("gnucash-import", text)

    def test_frontmatter_names_skill(self):
        self.assertTrue(self.text.startswith("---\nname: gnucash\ndescription: "))

    def test_agent_links_resolve_to_skill(self):
        for source in ["dot_claude", "private_dot_kiro"]:
            link = ROOT / source / "skills/symlink_gnucash.tmpl"
            with self.subTest(source=source):
                self.assertEqual(
                    link.read_text(encoding="utf-8").strip(),
                    "{{ .chezmoi.homeDir }}/.agents/skills/gnucash",
                )


if __name__ == "__main__":
    unittest.main()
