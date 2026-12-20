# Rex サブエージェントゲート 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rex の中で superpowers のサブエージェント起動部分を読んだセッションでは、Claude Code、Codex、Kiro CLI のハーネスのサブエージェントツールを PreToolUse hook で止め、`rex-subagents` へ誘導する。

**Architecture:** superpowers-gates の `core.sh` に「起動部分を読んだ」消えない印と判定関数を足し、3 つの入口に新しいイベント `pre-subagent`(Kiro は既存の `post-tool-use` に `disclose_context` も)を足す。各 CLI の hook 登録には別エントリとして `pre-subagent` を加える。

**Tech Stack:** bash(hook、chezmoi の modify テンプレート)、jq、`/usr/bin/plutil`、Python unittest。

**Spec:** `docs/superpowers/archive/specs/2026-12-20-rex-subagent-gate-design.md`

## Global Constraints

- hook は最小限の PATH で動くので、外部コマンドは絶対パスで呼ぶ(既存の gates と同じ)。
- `SUPERPOWERS_GATES=off` なら何もしない。入力が壊れているなど、失敗したときは通す(既存の `trap 'exit 0' ERR`)。
- ブロックの条件は、`REX_BLOCK` が空でなく、かつそのセッションの状態ディレクトリに消えない印 `dispatch-skill` があること。
- 消えない印を付けるファイル(パスの部分一致):
  - `subagent-driven-development/SKILL.md`
  - `dispatching-parallel-agents/SKILL.md`
  - `brainstorming/builder-check-prompt.md`
  - `requesting-code-review/code-reviewer.md`
  - `writing-skills/references/testing-skills-with-subagents.md`
- 名前で消えない印を付けるのは `subagent-driven-development` と `dispatching-parallel-agents` だけ(`superpowers:` 接頭辞付きも可)。使える経路は、Claude の Skill ツールと `/` 呼び出し、Codex の `$` 呼び出し、Kiro の `disclose_context`。プロンプトの文中にスキル名が出ただけでは付けない。
- 止めるツール:
  - Claude Code: `Agent`、`Task`
  - Codex: `spawn_agent`、`Agent`
  - Kiro: `invoke_sub_agent`、`use_subagent`
  - Kiro の `subagent_*` は止めない。
- ブロックのメッセージは次の文言で固定する: `In Rex, superpowers subagents run in Rex tabs. Read ~/.agents/skills/rex-subagents/SKILL.md and start this subagent with its dispatch script instead of the harness's subagent tool.`
- hook 登録テンプレートは冪等(一度適用した出力をもう一度通しても変わらない)。

## Review Focus

- 印は書き込みで消えない: SDD を読んで台帳を作る(`read-subagent-driven-development` が消費される)と、その後のサブエージェント呼び出しは止まる必要がある。Task 1 のテスト `test_subagent_mark_survives_gated_write` で固定する。
- 別のセッションに印は漏れない: セッション A で印が付いても、セッション B の呼び出しは通る。Task 1 のテスト `test_subagent_mark_is_per_session` で固定する。
- 壊れた入力や空の入力では通す。Task 1 のテスト `test_pre_subagent_malformed_input_allows` で固定する。
- Codex の文中言及(`$` なし)では印が付かない。Task 2 のテスト `test_codex_prose_mention_does_not_mark` で固定する。
- Kiro の `subagent_semantic_reviewer` は、印があっても `pre-subagent` で通る。Task 3 のテスト `test_kiro_dedicated_subagent_tool_passes` で固定する。

---

### Task 1: core.sh の判定と Claude Code の入口・登録

**Files:**
- Modify: `dot_agents/hooks/superpowers-gates/core.sh`
- Modify: `dot_agents/hooks/superpowers-gates/executable_claude`
- Modify: `dot_claude/modify_settings.json.tmpl`
- Test: `tests/test_superpowers_gates.py`

**Interfaces:**
- Produces(後続のタスクが使う):
  - `sg_note_dispatch_read <state-dir> <text>`: text が Global Constraints のファイルパスを含むか、2 つの名前(または `superpowers:` 付き)に完全一致すれば、`<state-dir>/dispatch-skill` を作る。常に 0 を返す。
  - `sg_check_subagent <state-dir>`: `REX_BLOCK` が空でなく、`dispatch-skill` があれば、メッセージを stdout に出して 2 を返す。それ以外は 0 を返す。
  - 入口のイベント名 `pre-subagent`。

- [ ] **Step 1: 失敗するテストを書く**

`GatesTestCase` に、`Agent` の呼び出しを `pre-subagent` で送るヘルパー `subagent(tool="Agent", session=SESSION_ID)` を足す。`setUp` では、Global Constraints のテンプレートファイルを `self.home/.agents/skills/...` に作る(`brainstorming/builder-check-prompt.md` など)。新しいクラス `SubagentGateTest(GatesTestCase)` を足し、`self.extra_env["REX_BLOCK"] = "block:x"` を前提にする。

- `test_sdd_read_blocks_agent_in_rex`: `read_skill("subagent-driven-development")` の後、`subagent()` は returncode 2。stderr に `~/.agents/skills/rex-subagents/SKILL.md` と `dispatch script` を含む。
- `test_task_tool_is_blocked_too`: 同じ条件で `subagent("Task")` は 2。
- `test_no_rex_block_allows`: `REX_BLOCK` を消すと 0。
- `test_brainstorming_skill_alone_allows`: brainstorming の `SKILL.md` だけ読んだら 0。その後 `builder-check-prompt.md` を Read すると 2。
- `test_code_reviewer_and_testing_reference_mark`: `requesting-code-review/code-reviewer.md` を読んだ場合と、`writing-skills/references/testing-skills-with-subagents.md` を読んだ場合を、状態をリセットしてそれぞれ確かめる。どちらも 2。
- `test_skill_tool_and_slash_command_mark`: Skill ツールの `subagent-driven-development` も、プロンプトの `/superpowers:dispatching-parallel-agents` も 2 にする。Skill ツールの `brainstorming` と、プロンプトの `/brainstorming` は 0 のまま。
- `test_disabled_by_env_allows`: `SUPERPOWERS_GATES=off` なら 0。
- `test_block_does_not_clear_mark`: 2 回続けて呼んでも、2 回とも 2。
- `test_subagent_mark_survives_gated_write`: SDD を読み、台帳(LEDGER)の作成が 0 で通った後も、`subagent()` は 2。
- `test_subagent_mark_is_per_session`: 別の session_id での呼び出しは 0。
- `test_pre_subagent_malformed_input_allows`: 入力が `"not json"` と `""` のとき、どちらも 0。
- `SettingsTemplateTest.test_settings_template_registers_gates` の expected に、PreToolUse の matcher `Agent|Task` と `{GATES} pre-subagent` のエントリを足す。冪等テストには、`pre-subagent` のエントリを消したら再登録されることを足す。

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_superpowers_gates -v`
Expected: 新しいテストが FAIL し、既存のテストは PASS する。

- [ ] **Step 3: `core.sh` に `sg_note_dispatch_read` と `sg_check_subagent` を実装する**

ファイル先頭のコメントに、Rex 内のサブエージェントゲートの役割を一文足す。印のファイル名 `dispatch-skill` とメッセージは定数にする。

- [ ] **Step 4: `executable_claude` に組み込む**

- `pre-subagent`: tool が `Agent` か `Task` なら、`sg_state_dir claude` を取って `sg_check_subagent` を呼ぶ。2 なら、メッセージを stderr に出して exit 2。
- `post-tool-use`: Read、Skill、Bash の各分岐で、`sg_note_skill_read` の隣に `sg_note_dispatch_read` を呼ぶ。
- `user-prompt-submit`: 先頭の `/` を外したコマンド名で、`sg_note_dispatch_read` も呼ぶ。
- 冒頭の使い方コメントに `pre-subagent` を足す。

- [ ] **Step 5: `modify_settings.json.tmpl` に登録する**

- 存在チェックに、PreToolUse の `$gates + " pre-subagent"` を足す。
- 追加の節: `{matcher: "Agent|Task", hooks: [{type: "command", command: ($gates + " pre-subagent")}]}`。

- [ ] **Step 6: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_superpowers_gates -v`
Expected: すべて PASS する。

- [ ] **Step 7: コミット**

```bash
git add dot_agents/hooks/superpowers-gates/core.sh dot_agents/hooks/superpowers-gates/executable_claude dot_claude/modify_settings.json.tmpl tests/test_superpowers_gates.py
git commit -m "feat(superpowers-gates): route Claude Code subagents to rex-subagents in Rex"
```

### Task 2: Codex の入口・登録

**Files:**
- Modify: `dot_agents/hooks/superpowers-gates/executable_codex`
- Modify: `dot_codex/modify_private_hooks.json.tmpl`
- Test: `tests/test_superpowers_gates.py`

**Interfaces:**
- Consumes: Task 1 の `sg_note_dispatch_read`、`sg_check_subagent`、イベント名 `pre-subagent`。

- [ ] **Step 1: 失敗するテストを書く**

`CodexTest` に足すテスト。どれも `extra_env["REX_BLOCK"]` を設定し、`spawn_agent` の呼び出しを `pre-subagent` で送る。

- `test_codex_cat_sdd_blocks_spawn_agent`: `read_via_cat("subagent-driven-development")` の後は 2。tool_name が `Agent` でも 2。`REX_BLOCK` がなければ 0。
- `test_codex_dollar_mention_marks`: プロンプト `use $dispatching-parallel-agents` の後は 2。
- `test_codex_prose_mention_does_not_mark`: プロンプト `use subagent-driven-development` の後は 0。
- `test_codex_template_is_idempotent` に、PreToolUse の `("^(spawn_agent|Agent)$", "pre-subagent")` を足す。

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_superpowers_gates.CodexTest -v`
Expected: 新しいテストが FAIL する。

- [ ] **Step 3: `executable_codex` に組み込む**

- `pre-subagent`: tool が `spawn_agent` か `Agent` なら、Task 1 の Claude と同じ処理をする(状態は `sg_state_dir codex`)。
- `post-tool-use` の Bash: `sg_note_dispatch_read` も呼ぶ。
- `user-prompt-submit`: `$` で始まる語だけを、`$` を外して `sg_note_dispatch_read` に渡す。既存の `sg_note_skill_read` の呼び方は変えない。

- [ ] **Step 4: `modify_private_hooks.json.tmpl` に登録する**

存在チェックと追加の節に、`{matcher: "^(spawn_agent|Agent)$", hooks: [{type: "command", command: ($gates + " pre-subagent")}]}` を加える。

- [ ] **Step 5: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_superpowers_gates -v`
Expected: すべて PASS する。

- [ ] **Step 6: コミット**

```bash
git add dot_agents/hooks/superpowers-gates/executable_codex dot_codex/modify_private_hooks.json.tmpl tests/test_superpowers_gates.py
git commit -m "feat(superpowers-gates): route Codex subagents to rex-subagents in Rex"
```

### Task 3: Kiro の入口・登録とルール文

**Files:**
- Modify: `dot_agents/hooks/superpowers-gates/executable_kiro`
- Modify: `private_dot_kiro/hooks/superpowers-gates.json.tmpl`
- Modify: `.chezmoitemplates/rules/common-standards.md`
- Test: `tests/test_superpowers_gates.py`

**Interfaces:**
- Consumes: Task 1 の `sg_note_dispatch_read`、`sg_check_subagent`、イベント名 `pre-subagent`。
- 事実(実機で確認済み): Kiro 3.5.0 の `load_resource` で読み込んだスキルは、hook には `tool_name: "disclose_context"`、`tool_input: {"name": "brainstorming"}` として届く。サブエージェントの呼び出しは `tool_name: "invoke_sub_agent"` として届き、PreToolUse で exit 2 を返すと止まる。

- [ ] **Step 1: 失敗するテストを書く**

`KiroTest` に足すテスト。どれも `extra_env["REX_BLOCK"]` を設定する。

- `test_kiro_disclose_context_sdd_blocks_invoke_sub_agent`: `disclose_context` の `{"name": "subagent-driven-development"}` を post-tool-use で送る。その後、`invoke_sub_agent` も `use_subagent` も `pre-subagent` で 2 になる。
- `test_kiro_disclose_context_counts_as_skill_read`: `disclose_context` の `{"name": "writing-plans"}` を送った後は、計画の作成(`kiro_write()`)が 0 になる。
- `test_kiro_read_builder_check_marks`: `read_file` で `brainstorming/builder-check-prompt.md` を読んだ後は 2。brainstorming の `SKILL.md` だけなら 0。
- `test_kiro_dedicated_subagent_tool_passes`: 印があっても、`subagent_semantic_reviewer` は `pre-subagent` で 0。
- `test_kiro_hooks_file_is_valid` を書き換える。trigger ごとの辞書を、hook の名前ごとの辞書に変える。次の 2 つを確かめる。
  - PreToolUse に `superpowers-gates-pre-subagent` がある。matcher は `^(invoke_sub_agent|use_subagent)$`、コマンドは `... kiro pre-subagent`。
  - PostToolUse の matcher が `^(read_file|disclose_context)$`。

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_superpowers_gates.KiroTest -v`
Expected: 新しいテストが FAIL する。

- [ ] **Step 3: `executable_kiro` に組み込む**

- `pre-subagent`: tool が `invoke_sub_agent` か `use_subagent` なら、Task 1 と同じ処理をする(状態は `sg_state_dir kiro`)。
- `post-tool-use`:
  - `read_file` では、パスに対して `sg_note_dispatch_read` も呼ぶ。
  - `disclose_context` では、`tool_input.name` を `sg_note_skill_read` と `sg_note_dispatch_read` の両方に渡す。
- `user-prompt-submit` は変えない。
- 冒頭の使い方コメントを更新する。

- [ ] **Step 4: `superpowers-gates.json.tmpl` を更新する**

- PostToolUse の matcher を `^(read_file|disclose_context)$` にする。
- `superpowers-gates-pre-subagent` を足す。trigger は PreToolUse、matcher は `^(invoke_sub_agent|use_subagent)$`、コマンドは `{{ .chezmoi.homeDir }}/.agents/hooks/superpowers-gates/kiro pre-subagent`。

- [ ] **Step 5: ルール文を書き換える**

`.chezmoitemplates/rules/common-standards.md` の `### Subagents in Rex` の 2 文目を、次の趣旨に置き換える。superpowers スキルの起動用テンプレートを読んだ、または起動手順のスキルを読んだ後のセッションでは、調査用も含めて、ハーネスの汎用サブエージェントツールで起動するものはすべて `rex-subagents` で起動する。それより前の調査用サブエージェントと、専用のサブエージェントツールは、ハーネスのツールのままでよい。英語で、1 段落 1 行で書く。

- [ ] **Step 6: 全体の検証**

Run:
- `uvx pre-commit run --all-files`(新しいファイルはないので、ステージは不要)
- `uv run python -m unittest discover -s tests`

Expected: どちらも成功する。pre-commit が書き換えたファイルがあれば、ステージし直す。

- [ ] **Step 7: コミット**

```bash
git add dot_agents/hooks/superpowers-gates/executable_kiro private_dot_kiro/hooks/superpowers-gates.json.tmpl .chezmoitemplates/rules/common-standards.md tests/test_superpowers_gates.py
git commit -m "feat(superpowers-gates): route Kiro subagents to rex-subagents in Rex"
```

## マージ後

- `chezmoi apply` で hook と登録を配る。
- Codex は、変わった hook を `/hooks` で信頼するまで実行しない(Codex の hooks ドキュメント)。最初の Codex セッションで利用者に信頼してもらう。
