# OpenScreen MCP と skill の導入 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** OpenScreen の stdio MCP サーバーを macOS の Kiro、Claude Code、Codex に登録し、公式 skill を入れ、必要のない `after` を run スクリプトから外す。

**Architecture:** Kiro は chezmoi が描画する `~/.kiro/agents/main.json` の `mcpServers` に直接書く。Claude Code と Codex は、新しい `run_register-mcp.sh.tmpl` が各 CLI の `mcp get` / `mcp add` で、未登録のサーバーだけを登録する。skill は既存の `run_install-skills.sh` に1行足す。

**Tech Stack:** chezmoi テンプレート（Go text/template + sprig）、bash、Python unittest（`tests/chezmoi_template.py` の `execute_template`）

**Spec:** `docs/superpowers/archive/specs/2026-12-12-openscreen-mcp-design.md`

## Global Constraints

- OpenScreen の command は `/Applications/Openscreen.app/Contents/MacOS/Openscreen`、args は `["mcp"]`。サーバー名は `openscreen`。
- OpenScreen は `.chezmoi.os` が `darwin` のときだけ登録する。
- Kiro の `mcpServers` で社内用のサーバーと名前が重なったら、社内用を優先する。
- Claude Code は `claude mcp add --scope user <name> -- <command> <args...>`、Codex は `codex mcp add <name> -- <command> <args...>` で登録する。登録済みかを先に調べ（Claude Code は `~/.claude.json` の `.mcpServers` を jq で、Codex は `codex mcp get <name>` が 0 で終わるかで）、登録済みなら何もしない。`claude mcp get` はサーバーを起動するので使わない（最終レビューでの修正）。
- CLI が PATH にないときは、その CLI について何もしない。
- `mcp add` の失敗は警告を出して次に進み、1件でも失敗があればスクリプトは 1 で終わる。
- skill は `install_skills getopenscreen/openscreen '*'`。
- `after` が残るのは `run_after_sync-muse-skills.sh.tmpl` と `run_onchange_after_reload-local-cache-cleanup.sh.tmpl` だけ。
- コミットの type は `AGENTS.md` に従う（`AGENTS.md` と `docs/` は `docs:`、`dot_*` などは `feat:` / `fix:` / `refactor:` / `chore:`）。

## Review Focus

- **OpenScreen が入る前に chezmoi apply する**: アプリがなくても登録だけは済み、apply は失敗しない。`run_register-mcp` は command の存在を確かめない（Task 3 のテスト `test_registers_even_when_the_command_is_missing`）。
- **登録済みのサーバー**: apply のたびに `mcp add` を呼ばない（Task 3 のテスト `test_skips_registered_servers`）。
- **Linux のホスト**: OpenScreen を Kiro にも Claude Code / Codex にも登録しない（Task 2 の `test_linux_agent_has_no_openscreen`、Task 3 の `test_linux_registers_nothing`）。
- **社内用サーバーとの名前の衝突**: 社内用が残る（Task 2 の `test_internal_server_wins_a_name_clash`）。
- **片方の CLI だけが失敗する**: もう片方の登録は続き、終了コードは 1 になる（Task 3 の `test_failure_continues_and_exits_nonzero`）。

---

### Task 1: 必要のない `after` を外し、規則を `AGENTS.md` に書く

**Files:**
- Rename: `run_after_sync-git-agents-md.sh.tmpl` → `run_sync-git-agents-md.sh.tmpl`
- Rename: `run_onchange_after_build-materialize-dataless.sh.tmpl` → `run_onchange_build-materialize-dataless.sh.tmpl`
- Modify: `run_after_sync-muse-skills.sh.tmpl`（コメントの依存関係の記述を確認するだけ。すでに「Runs on every apply, after install-skills.sh」とある）
- Modify: `run_onchange_after_reload-local-cache-cleanup.sh.tmpl`（plist の読み込みが chezmoi の配置後でなければならないことをコメントに1行足す）
- Modify: `tests/test_materialize_dataless.py:13`
- Modify: `AGENTS.md`（「Managed files」の箇条書き）
- Create: `tests/test_run_scripts.py`

**Interfaces:**
- Consumes: なし
- Produces: なし

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_run_scripts.py`:

```python
"""Checks the ordering prefixes of chezmoi run scripts."""

import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

# Scripts that must run after other targets or scripts; each says why in a
# comment.
AFTER_SCRIPTS = {
    "run_after_sync-muse-skills.sh.tmpl",
    "run_onchange_after_reload-local-cache-cleanup.sh.tmpl",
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
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_run_scripts -v`
Expected: `test_only_dependent_scripts_run_after` が FAIL。差分に `run_after_sync-git-agents-md.sh.tmpl` と `run_onchange_after_build-materialize-dataless.sh.tmpl` が出る。

- [ ] **Step 3: 2本の名前を変える**

Run: `git mv run_after_sync-git-agents-md.sh.tmpl run_sync-git-agents-md.sh.tmpl && git mv run_onchange_after_build-materialize-dataless.sh.tmpl run_onchange_build-materialize-dataless.sh.tmpl`

- [ ] **Step 4: `tests/test_materialize_dataless.py` の `BUILD` を新しい名前に直す**

`BUILD = REPO_ROOT / "run_onchange_build-materialize-dataless.sh.tmpl"`

- [ ] **Step 5: `run_onchange_after_reload-local-cache-cleanup.sh.tmpl` に依存関係のコメントを足す**

`set -eu` の前に、`# Runs after chezmoi writes the plist, so launchctl loads the new definition.` を足す。

- [ ] **Step 6: `AGENTS.md` の「Managed files」に規則を足す**

`.chezmoiremove` の箇条書きの次に、次の1行を足す。

```markdown
- Prefix a run script with `run_before_` or `run_after_` only when it must run before or after other targets or scripts, and state that dependency in a comment in the script. Name every other script `run_`.
```

- [ ] **Step 7: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_run_scripts tests.test_materialize_dataless -v`
Expected: すべて PASS（macOS 以外では materialize の一部が skip）

- [ ] **Step 8: コミットする**

```bash
git add tests/test_run_scripts.py tests/test_materialize_dataless.py run_sync-git-agents-md.sh.tmpl run_onchange_build-materialize-dataless.sh.tmpl run_onchange_after_reload-local-cache-cleanup.sh.tmpl
git commit -m "refactor: drop after from run scripts that do not depend on other targets"
git add AGENTS.md
git commit -m "docs: state when run scripts take before or after"
```

### Task 2: Kiro の main agent に OpenScreen を足す

**Files:**
- Modify: `private_dot_kiro/private_agents/private_main.json.tmpl:5-11`
- Test: `tests/test_kiro_agent.py`（`KiroAgentInternalServersTest`）

**Interfaces:**
- Consumes: なし
- Produces: なし

- [ ] **Step 1: 失敗するテストを書く**

`KiroAgentInternalServersTest.render` を `render(self, home: pathlib.Path, os_name: str = "linux") -> dict` にして、`{"homeDir": str(home), "os": os_name}` を渡す。既存の2つのテストは `os_name` を省略したまま（Linux）で通る。次の3つを足す。

```python
OPENSCREEN = {
    "command": "/Applications/Openscreen.app/Contents/MacOS/Openscreen",
    "args": ["mcp"],
}

def test_darwin_agent_has_openscreen(self) -> None:
    with tempfile.TemporaryDirectory() as home:
        self.assertEqual(
            self.render(pathlib.Path(home), "darwin")["mcpServers"],
            {"openscreen": OPENSCREEN},
        )

def test_linux_agent_has_no_openscreen(self) -> None:
    with tempfile.TemporaryDirectory() as home:
        self.assertNotIn("openscreen", self.render(pathlib.Path(home))["mcpServers"])

def test_internal_server_wins_a_name_clash(self) -> None:
    # Fragment holds {"openscreen": {"command": "<home>/internal"},
    #                 "internal": {"command": "<home>/a"}}, written like the
    # existing test_agent_takes_servers_from_the_checkout.
    self.assertEqual(
        self.render(home, "darwin")["mcpServers"],
        {
            "internal": {"command": f"{home}/a"},
            "openscreen": {"command": f"{home}/internal"},
        },
    )
```

`test_agent_takes_servers_from_the_checkout` にも、`os_name="darwin"` で描画すると `openscreen` と `internal` の両方が入ることを確かめる assert を足す。

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_kiro_agent -v`
Expected: `test_darwin_agent_has_openscreen` と `test_internal_server_wins_a_name_clash` が FAIL（`openscreen` がない）。

- [ ] **Step 3: `private_main.json.tmpl` の `mcpServers` を dict から描画する**

`$servers` を `dict` で作り、`darwin` なら `set` で `openscreen` を足し、社内用のファイルがあれば `merge (includeTemplate $internalServers . | fromJson) $servers` で社内用を優先して重ねる（sprig の `merge` は先の引数が勝つ）。出力は `"mcpServers": {{ toPrettyJson "  " $servers | trim | replace "\n" "\n  " }},`。社内用サーバーについての既存のコメントは残す。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_agent -v`
Expected: すべて PASS

- [ ] **Step 5: 実際の描画結果を確かめる**

Run: `chezmoi execute-template --source . < private_dot_kiro/private_agents/private_main.json.tmpl | jq '.mcpServers | keys'`
Expected: `openscreen` を含む配列。dotfiles-internal がこの Mac にあれば、その名前も並ぶ。

- [ ] **Step 6: コミットする**

```bash
git add private_dot_kiro/private_agents/private_main.json.tmpl tests/test_kiro_agent.py
git commit -m "feat: register the OpenScreen MCP server in the Kiro main agent"
```

### Task 3: Claude Code と Codex に MCP サーバーを登録するスクリプト

**Files:**
- Create: `run_register-mcp.sh.tmpl`
- Create: `tests/test_register_mcp.py`

**Interfaces:**
- Consumes: なし
- Produces: シェル関数 `register_mcp <name> <command> [args...]`。今後のサーバーは、この呼び出しを1行足して登録する。

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_register_mcp.py` は、`execute_template` で `{"os": ..., "homeDir": ...}` を渡してスクリプトを描画し、一時ディレクトリに書いて `/bin/bash` で実行する。PATH には偽の `claude` と `codex` だけを置く（`tests/test_install_skills.py` の `FAKE_LOGGER` と同じく、呼び出しを `\x1f` 区切りで `$FAKE_CALLS` に追記する）。偽の CLI は、`mcp get <name>` に対して `$FAKE_REGISTERED`（カンマ区切り）に名前があれば 0、なければ 1 を返す。`mcp add` は、`$FAKE_FAIL` に CLI 名があれば 1、なければ 0 を返す。

```python
OPENSCREEN = "/Applications/Openscreen.app/Contents/MacOS/Openscreen"

def test_darwin_registers_openscreen_with_both_clis(self) -> None:
    result, calls = self.run_script("darwin")
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertIn(
        ["claude", "mcp", "add", "--scope", "user", "openscreen", "--", OPENSCREEN, "mcp"],
        calls,
    )
    self.assertIn(["codex", "mcp", "add", "openscreen", "--", OPENSCREEN, "mcp"], calls)

def test_skips_registered_servers(self) -> None:
    _, calls = self.run_script("darwin", registered="openscreen")
    self.assertEqual([c for c in calls if c[1:3] == ["mcp", "add"]], [])

def test_skips_missing_clis(self) -> None:
    result, calls = self.run_script("darwin", clis=())
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(calls, [])

def test_linux_registers_nothing(self) -> None:
    result, calls = self.run_script("linux")
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual([c for c in calls if c[1:3] == ["mcp", "add"]], [])

def test_failure_continues_and_exits_nonzero(self) -> None:
    result, calls = self.run_script("darwin", fail="claude")
    self.assertEqual(result.returncode, 1)
    self.assertIn("Warning", result.stderr)
    self.assertIn(["codex", "mcp", "add", "openscreen", "--", OPENSCREEN, "mcp"], calls)

def test_registers_even_when_the_command_is_missing(self) -> None:
    # The test host has no OpenScreen at OPENSCREEN unless it is a Mac with
    # the app; registration must not depend on it either way.
    result, calls = self.run_script("darwin")
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertTrue([c for c in calls if c[1:3] == ["mcp", "add"]])
```

`run_script(os_name, registered="", fail="", clis=("claude", "codex"))` は `(CompletedProcess, list[list[str]])` を返す。

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_register_mcp -v`
Expected: `run_register-mcp.sh.tmpl` がないので、すべて ERROR（FileNotFoundError）。

- [ ] **Step 3: `run_register-mcp.sh.tmpl` を書く**

`#!/bin/bash` と `set -euo pipefail`。冒頭のコメントに、「Claude Code と Codex は設定ファイルを自分で書き換えるので、ファイルを持たずに各 CLI の `mcp add` で登録する。登録済みのサーバーはそのままにする。ほかのターゲットに依存しないので `run_` にしている」ことを英語で書く。`register_mcp` は `claude` と `codex` のそれぞれについて、`command -v` で CLI があり、`<cli> mcp get <name>` が失敗したときだけ add を実行する。get と add は `< /dev/null` で実行する。add が失敗したら `Warning: ...` を stderr に出して `failed=1` にし、最後に `exit "$failed"`。サーバーの呼び出しは `{{ if eq .chezmoi.os "darwin" }}` の中に、`register_mcp openscreen /Applications/Openscreen.app/Contents/MacOS/Openscreen mcp` を1行書く。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_register_mcp -v`
Expected: すべて PASS

- [ ] **Step 5: shellcheck を通す**

Run: `chezmoi execute-template --source . < run_register-mcp.sh.tmpl | shellcheck -s bash -`
Expected: 出力なし、終了コード 0

- [ ] **Step 6: コミットする**

```bash
git add run_register-mcp.sh.tmpl tests/test_register_mcp.py
git commit -m "feat: register MCP servers with Claude Code and Codex"
```

### Task 4: OpenScreen の skill を入れる

**Files:**
- Modify: `run_install-skills.sh`（`firecrawl/anydoc` の呼び出しの次、`humanlayer/skills` の前）
- Test: `tests/test_install_skills.py`

**Interfaces:**
- Consumes: なし
- Produces: なし

- [ ] **Step 1: 失敗するテストを書く**

`InstallSkillsTest` に足す。

```python
def test_installs_every_openscreen_skill(self) -> None:
    result, calls = self.run_script()
    self.assertEqual(result.returncode, 0, result.stderr)
    source = f"getopenscreen/openscreen#{aged_commit('getopenscreen/openscreen')}"
    self.assertIn(source, [c[2] for c in self.skill_adds(calls) if c[4] == "*"])
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_install_skills.InstallSkillsTest.test_installs_every_openscreen_skill -v`
Expected: FAIL（`getopenscreen/openscreen#...` がない）

- [ ] **Step 3: `run_install-skills.sh` に足す**

```bash
# OpenScreen (the skills reference each other)
install_skills getopenscreen/openscreen '*'
```

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_install_skills -v`
Expected: すべて PASS

- [ ] **Step 5: コミットする**

```bash
git add run_install-skills.sh tests/test_install_skills.py
git commit -m "feat: install the OpenScreen agent skills"
```

### Task 5: ブランチ全体の検証

**Files:** なし

- [ ] **Step 1: pre-commit を通す**

Run: `uvx pre-commit run --all-files`
Expected: すべて Passed か Skipped。直されたファイルがあればコミットする。

- [ ] **Step 2: 全テストを通す**

Run: `uv run python -m unittest discover -s tests`
Expected: `OK`（skip はあってよい）

- [ ] **Step 3: push と PR の前にユーザーに確認する**

マージ後の手順として、次をユーザーに伝える。

1. マージのコミットで spec と plan を `docs/superpowers/archive/` に移す。
2. youth で `chezmoi apply` し、`jq '.mcpServers | keys' ~/.kiro/agents/main.json` に `openscreen` が出ること、`ls ~/.agents/skills | rg openscreen` に7つ出ることを確かめる。
3. Kiro の新しいセッションで OpenScreen のツール（`listSources` など）が出ることを確かめる。
4. Claude Code と Codex が入っている仕事 Mac（7cf34ded5d65）で `chezmoi apply` し、`jq '.mcpServers.openscreen' ~/.claude.json` と `codex mcp get openscreen` が登録内容を返すことを確かめる。2回目の apply で `mcp add` が呼ばれないことも、ここで初めて実機で確かめる。
