# gnucash スキルの dotfiles への移動 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** gnucash スキルを dotfiles の自作スキルとして `~/.agents/skills/gnucash` に配り、外部リポジトリからのインストールをやめる。

**Architecture:** スキルのファイルを内容そのままで `dot_agents/skills/gnucash/` に置き、ほかの自作スキルと同じ `symlink_*.tmpl` で Claude と Kiro にリンクする。テストは unittest のまま `tests/` に移し、テストが作るバイトコードは `.chezmoiignore` で配布から外す。`run_install-skills.sh` の該当行を同じコミットで消す。

**Tech Stack:** chezmoi、Python 3 標準ライブラリ（unittest）、uv、pre-commit

**Spec:** `docs/superpowers/archive/specs/2026-12-29-gnucash-skill-design.md`

## Global Constraints

- コピー元は gnucash-import-agent の main（`1d17ebd`）の `.agents/skills/gnucash/` と `tests/`。スキルの中身（手順、安全ルール、クエリ）は 1 バイトも変えない。
- dotfiles は公開リポジトリ。新しく書くテスト、コミットメッセージ、PR 本文に配備先の詳細（ホスト名、エンドポイント、個人の勘定名）を書かない。
- `install_skills` の削除と自作スキルの追加は同じコミットに入れる（どのホストにも gnucash がない状態を作らない）。
- コミットメッセージは Conventional Commits。`dot_*` と `private_dot_*` の変更に `docs:` を使わない。`docs/` と `AGENTS.md` だけの変更は `docs:`。
- 検証は `uvx pre-commit run --all-files` と `uv run python -m unittest discover -s tests`。新しいファイルは先に stage する（`--all-files` は未追跡ファイルを見ない）。
- 作業ディレクトリは `/Users/tats/.local/share/chezmoi/.worktrees/feat-gnucash-skill`（ブランチ `feat/gnucash-skill`）。以下のパスはここからの相対パス。コピー元は `SRC=/Volumes/ExternalHD/git/gnucash-import-agent`。

## Review Focus

- テストを main の clone（chezmoi の source そのもの）で実行したあとに `chezmoi apply` すると、`dot_agents/skills/gnucash/scripts/__pycache__` が `~/.agents/skills/gnucash/scripts/__pycache__` に配られる。配られないことを Task 2 の `chezmoi managed` の確認で押さえる。
- skills CLI が作った既存の `~/.agents/skills/gnucash`（実ディレクトリ）と `~/.kiro/skills/gnucash`（相対リンク `../../.agents/skills/gnucash`）の上に `chezmoi apply` したとき、エラーにならず chezmoi の管理に切り替わること。Task 3 の After merge で確認する。
- skills CLI のロック（`~/.local/state/skills/.skill-lock.json`）には gnucash が `rewse/gnucash-import-agent` 由来として残る。後で誰かが `remove_skills gnucash` を足すと chezmoi が配ったファイルを消すので、`run_install-skills.sh` に残すコメントでそれを伝える。Task 2 で書く。
- `tests/skill_docs.py` は unittest の discover（`-s tests`）が `tests/` を `sys.path` に入れる前提で `from skill_docs import ...` される。別の起動方法（`python -m unittest tests.test_gnucash_skill_docs`）では読めないが、dotfiles の検証手順は discover だけなので対象外とする。
- スキルの内容がコピー元と一致すること。Task 1 で `diff -r` で確かめる。

---

### Task 1: gnucash スキルとそのテストを追加する

**Files:**
- Create: `tests/skill_docs.py`（`$SRC/tests/skill_docs.py` のコピー）
- Create: `tests/test_gnucash_skill_docs.py`（`$SRC/tests/test_gnucash_skill_docs.py` を元に、`SKILL_DIR` だけ変える）
- Create: `tests/test_rollback_copy.py`（`$SRC/tests/test_rollback_copy.py` を元に、`SCRIPT` だけ変える）
- Create: `dot_agents/skills/gnucash/SKILL.md`、`dot_agents/skills/gnucash/references/queries.md`、`dot_agents/skills/gnucash/references/schema.md`、`dot_agents/skills/gnucash/scripts/rollback_copy.py`（`$SRC/.agents/skills/gnucash/` の 4 ファイルのコピー）

**Interfaces:**
- Consumes: なし
- Produces: `dot_agents/skills/gnucash/`（Task 2 がリンク先として使う）、`tests/skill_docs.py` の `psql_commands(markdown: str) -> list[str]` と `runs_sql_file(command: str) -> bool`

- [ ] **Step 1: テスト 3 ファイルをコピーし、パスを dotfiles の配置に合わせる**

`command cp` で `$SRC/tests/skill_docs.py`、`$SRC/tests/test_gnucash_skill_docs.py`、`$SRC/tests/test_rollback_copy.py` を `tests/` にコピーする。dotfiles のほかのテストに合わせ、2 つのテストのパス定数を次のとおりにする（ほかの行は変えない）:

```python
# tests/test_gnucash_skill_docs.py
ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "dot_agents/skills/gnucash"
SKILL = SKILL_DIR / "SKILL.md"
```

```python
# tests/test_rollback_copy.py
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dot_agents/skills/gnucash/scripts/rollback_copy.py"
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `PYTHONPATH=tests uv run python -m unittest test_gnucash_skill_docs test_rollback_copy 2>&1 | tail -5`
Expected: FAIL。`FileNotFoundError`（`dot_agents/skills/gnucash/SKILL.md` と `rollback_copy.py` がまだない）

- [ ] **Step 3: スキルの 4 ファイルをコピーする**

`install -d dot_agents/skills/gnucash/references dot_agents/skills/gnucash/scripts` のあと、`command cp` で `$SRC/.agents/skills/gnucash/SKILL.md`、`references/queries.md`、`references/schema.md`、`scripts/rollback_copy.py` をそれぞれ同じ相対パスにコピーする。`__pycache__` はコピーしない。

- [ ] **Step 4: コピー元と一致することを確かめる**

Run: `diff -r -x __pycache__ "$SRC/.agents/skills/gnucash" dot_agents/skills/gnucash && echo same`
Expected: `same` だけが出る

- [ ] **Step 5: テストが通ることを確かめる**

Run: `PYTHONPATH=tests uv run python -m unittest test_gnucash_skill_docs test_rollback_copy -v 2>&1 | tail -3`
Expected: `OK`

- [ ] **Step 6: stage して全体の検証を通す**

Run: `git add -- tests/skill_docs.py tests/test_gnucash_skill_docs.py tests/test_rollback_copy.py dot_agents/skills/gnucash && uvx pre-commit run --all-files && uv run python -m unittest discover -s tests 2>&1 | tail -3`
Expected: 全フックが `Passed`（フックがファイルを直したら再度 stage して再実行）、unittest は `OK`

- [ ] **Step 7: コミットしない**

Task 1 だけを main に入れると `run_install-skills.sh` と自作スキルの両方が `~/.agents/skills/gnucash` を書く状態になる。コミットは Task 2 と一緒に行う（Global Constraints の同一コミットの決まり）。

---

### Task 2: chezmoi の配布を切り替える

**Files:**
- Create: `dot_claude/skills/symlink_gnucash.tmpl`
- Create: `private_dot_kiro/skills/symlink_gnucash.tmpl`
- Modify: `.chezmoiignore`（`**/__pycache__` を追加）
- Modify: `run_install-skills.sh`（208 行目付近の gnucash のコメントと `install_skills` 行を、ロックについてのコメントに置き換える）

**Interfaces:**
- Consumes: Task 1 の `dot_agents/skills/gnucash/`
- Produces: `~/.agents/skills/gnucash`、`~/.claude/skills/gnucash`、`~/.kiro/skills/gnucash` の配布

- [ ] **Step 1: リンクのテンプレートを 2 つ作る**

両方とも中身は次の 1 行（`dot_claude/skills/symlink_teslamate.tmpl` と同じ形式）:

```text
{{ .chezmoi.homeDir }}/.agents/skills/gnucash
```

- [ ] **Step 2: `.chezmoiignore` に `**/__pycache__` を足す**

先頭の固定リスト（`AGENTS.md` から `tests` まで、アルファベット順）に `**/__pycache__` を入れる。並びは ASCII 順で `**/__pycache__` が先頭になる。

- [ ] **Step 3: `run_install-skills.sh` の gnucash の 2 行を置き換える**

削除する 2 行:

```sh
# GnuCash database access, shared with the statement importer in the same repository
install_skills rewse/gnucash-import-agent gnucash
```

代わりに、同じ位置に `install_skills` を含まないコメントだけを残す:

```sh
# gnucash is a custom skill in dot_agents/skills/gnucash. skills CLI may still
# track it from an earlier install; do not add remove_skills gnucash, which
# would delete the files chezmoi deploys.
```

- [ ] **Step 4: 配布対象に gnucash が入り、`__pycache__` が入らないことを確かめる**

Run:

```sh
mkdir -p dot_agents/skills/gnucash/scripts/__pycache__ && : > dot_agents/skills/gnucash/scripts/__pycache__/x.pyc
chezmoi --source "$PWD" managed --path-style relative | rg 'gnucash'
```

Expected: 次の行がすべて出て、`__pycache__` を含む行は出ない。

```text
.agents/skills/gnucash
.agents/skills/gnucash/SKILL.md
.agents/skills/gnucash/references
.agents/skills/gnucash/references/queries.md
.agents/skills/gnucash/references/schema.md
.agents/skills/gnucash/scripts
.agents/skills/gnucash/scripts/rollback_copy.py
.kiro/skills/gnucash
```

`.chezmoiignore` は業務用 Mac 以外で `.claude` を丸ごと外すので、このホストでは `.claude/skills/gnucash` は出ない。`symlink_gnucash.tmpl` が `dot_claude/skills/` にあることは Step 6 の stage で確かめる。そのあと `command rm -r dot_agents/skills/gnucash/scripts/__pycache__` で片付ける。

- [ ] **Step 5: `run_install-skills.sh` に gnucash の取得が残っていないことを確かめる**

Run: `rg -n 'gnucash-import-agent|install_skills .*gnucash' run_install-skills.sh; echo "exit=$?"`
Expected: `exit=1`（一致なし）

- [ ] **Step 6: stage して全体の検証を通す**

Run: `git add -A -- dot_claude/skills/symlink_gnucash.tmpl private_dot_kiro/skills/symlink_gnucash.tmpl .chezmoiignore run_install-skills.sh tests dot_agents/skills/gnucash && uvx pre-commit run --all-files && uv run python -m unittest discover -s tests 2>&1 | tail -3`
Expected: 全フックが `Passed`、unittest は `OK`（`tests/test_install_skills.py` も通る）

- [ ] **Step 7: Task 1 と Task 2 をまとめてコミットする**

```bash
git commit -m "feat(skills): ship gnucash as a custom skill" -m "Move the gnucash skill and its tests here from the statement importer repository, which is becoming private, and stop installing it from there. Ignore __pycache__ so test runs in the source directory are not deployed."
```

---

### Task 3: PR を出してマージし、適用を確かめる

**Files:**
- Move（マージのコミットで）: `docs/superpowers/specs/2026-12-29-gnucash-skill-design.md` → `docs/superpowers/archive/specs/`、`docs/superpowers/plans/2026-12-29-gnucash-skill.md` → `docs/superpowers/archive/plans/`

**Interfaces:**
- Consumes: Task 2 のコミット
- Produces: main に入った自作スキル

- [ ] **Step 1: spec と plan をアーカイブに移してコミットする**

Run: `git mv docs/superpowers/specs/2026-12-29-gnucash-skill-design.md docs/superpowers/archive/specs/ && git mv docs/superpowers/plans/2026-12-29-gnucash-skill.md docs/superpowers/archive/plans/ && git commit -m "docs: archive the gnucash skill move spec and plan"`
Expected: コミットが 1 つ増える（squash マージで実装と同じコミットに入る）

- [ ] **Step 2: ユーザーの了承を得て push し、PR を作る**

push と `gh pr create` は別々のコマンドで実行する。タイトルは `feat(skills): ship gnucash as a custom skill`。本文は issue-pr-format の Other PR 形式で、After merge に Step 4 と Step 5 のコマンドを書く。

- [ ] **Step 3: Pullfrog のレビューを待ち、マージされたか確かめる**

Run: `gh pr view <N> --json state,mergedAt,reviews | cat`
Expected: `MERGED`。マージされず指摘があれば、receiving-code-review に従って対応方針をユーザーに示してから直す。

- [ ] **Step 4: マージ後に適用する**

Run: `cd ~/.local/share/chezmoi && git -P pull --ff-only && chezmoi --no-pager apply --no-tty ~/.agents/skills/gnucash ~/.kiro/skills/gnucash < /dev/null`
Expected: エラーなし。業務用 Mac では `~/.claude/skills/gnucash` も引数に足す（ほかのホストでは `.chezmoiignore` で外れていて、指定すると管理外としてエラーになる）

- [ ] **Step 5: 適用結果を確かめる**

Run: `chezmoi --no-pager diff ~/.agents/skills/gnucash ~/.kiro/skills/gnucash; readlink ~/.kiro/skills/gnucash; ls ~/.agents/skills/gnucash/scripts`
Expected: diff は空、リンク先は `/Users/tats/.agents/skills/gnucash`、`scripts` には `rollback_copy.py` だけ
