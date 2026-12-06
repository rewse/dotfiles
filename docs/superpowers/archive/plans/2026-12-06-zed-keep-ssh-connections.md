# Zed の SSH 接続先を apply で消さない Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `~/.config/zed/settings.json` を modify スクリプトで描画し、今のファイルの `ssh_connections` だけを引き継ぐ。

**Architecture:** 土台の設定を `.chezmoitemplates/zed-settings.json` に移し、`dot_config/zed/modify_private_settings.json.tmpl`（Python 3）が base64 で埋め込んだ土台に、標準入力の JSONC から取り出した `ssh_connections` を `{` の直後へ差し込んで出力する。

**Tech Stack:** chezmoi の modify スクリプトとテンプレート（`include`、`b64enc`）、Python 3.9 以上の標準ライブラリ、`unittest`。

**Spec:** `docs/superpowers/archive/specs/2026-12-06-zed-keep-ssh-connections-design.md`

## Global Constraints

- スクリプトは macOS のシステム Python 3.9（`/usr/bin/python3`）で動く。`from __future__ import annotations` を入れ、標準ライブラリだけを使う。
- 土台に `ssh_connections` を書かない。今の `fox.rewse.jp` の接続先はリポジトリに入れない。
- 差し込む行は `  "ssh_connections": <json.dumps(value, indent=2, ensure_ascii=False) の 2 行目以降を 2 スペース字下げ>,` で、土台の最初の `{` だけの行の直後に置く。
- 読めない入力と、配列でない `ssh_connections` は、標準エラーにメッセージを出し、標準出力に何も出さず、終了コード 1。
- 空の入力、`ssh_connections` がない入力、空配列の入力では土台をそのまま出す。

## Review Focus

- 文字列の中の `//` や `/*`（URL やパス）をコメントとして消さない。Task 1 の `test_keeps_connections_from_jsonc` のパスに `/p//q`、`test_keeps_comment_markers_in_strings` で `"api_url": "https://x/"` を使う。
- エスケープされた引用符（`"a\"//b"`）の後もコメント判定がずれない。Task 1 の `test_keeps_comment_markers_in_strings` に含める。
- 2 回目の apply で差分が出ない（出力を入力に戻しても同じ）。Task 1 の `test_is_idempotent`。
- 非 ASCII の値（プロジェクトのパスに日本語）が `\uXXXX` にならない。Task 1 の `test_keeps_connections_from_jsonc` のパスに `/日本語` を加える。
- 今の Mac のファイルで `chezmoi diff` が空になる。Task 2 の手動確認。

---

### Task 1: modify スクリプトと土台の設定

**Files:**
- Create: `.chezmoitemplates/zed-settings.json`（`git mv dot_config/zed/private_settings.json` で移す。中身は変えない）
- Create: `dot_config/zed/modify_private_settings.json.tmpl`
- Modify: `tests/chezmoi_template.py`（`chezmoi execute-template` に `--source`, `str(REPO_ROOT)` を足し、テストでも `include` がリポジトリから読めるようにする）
- Test: `tests/test_zed_settings.py`

**Interfaces:**
- Produces: 描画後のスクリプトは標準入力に今のファイル、標準出力に新しいファイルを書く chezmoi の modify スクリプト。関数は `strip_jsonc(text: str) -> str`、`ssh_connections(current: str) -> list | None`（読めないか配列でなければ `ValueError`）、`merge(base: str, connections: list) -> str`、`main() -> int`。

- [ ] **Step 1: テストを書く**

`tests/test_zed_settings.py` に次を書く。`render()` は `execute_template(MODIFY.read_text(), {})` の stdout をスクリプトとして一時ファイルに保存し、`run(stdin, python="python3")` がそれを実行して `CompletedProcess` を返す。`BASE = (REPO_ROOT / ".chezmoitemplates/zed-settings.json").read_text()`。

```python
CURRENT = (
    "// comment\n{\n  /* block */ \"theme\": \"a\",\n"
    '  "ssh_connections": [{"host": "h", "args": [], '
    '"projects": [{"paths": ["/p//q", "/日本語"]}]},],\n}\n'
)
BLOCK = """  "ssh_connections": [
    {
      "host": "h",
      "args": [],
      "projects": [
        {
          "paths": [
            "/p//q",
            "/日本語"
          ]
        }
      ]
    }
  ],
"""

def test_passes_base_through_without_current_file(self):
    self.assertEqual(self.run("").stdout, BASE)

def test_passes_base_through_without_connections(self):
    for current in (BASE, '{"ssh_connections": []}'):
        self.assertEqual(self.run(current).stdout, BASE)

def test_keeps_connections_from_jsonc(self):
    out = self.run(CURRENT).stdout
    head, _, tail = BASE.partition("\n{\n")
    self.assertEqual(out, f"{head}\n{{\n{BLOCK}{tail}")

def test_keeps_comment_markers_in_strings(self):
    current = '{"x": "a\\"//b", "y": "https://x/", /* c */ "ssh_connections": [{"host": "h"}]}'
    self.assertIn('  "ssh_connections": [\n    {\n      "host": "h"\n    }\n  ],\n', self.run(current).stdout)

def test_is_idempotent(self):
    once = self.run(CURRENT).stdout
    self.assertEqual(self.run(once).stdout, once)

def test_fails_on_unreadable_input(self):
    for current in ("{ not json", '{"ssh_connections": {}}'):
        result = self.run(current)
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertNotEqual(result.stderr, "")

def test_base_has_no_connections(self):
    self.assertNotIn('"ssh_connections"', BASE)

@unittest.skipUnless(pathlib.Path("/usr/bin/python3").exists(), "needs the macOS system Python")
def test_runs_on_the_system_python(self):
    result = self.run(CURRENT, python="/usr/bin/python3")
    self.assertEqual((result.returncode, result.stderr), (0, ""))
```

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_zed_settings -v`
Expected: FAIL（`dot_config/zed/modify_private_settings.json.tmpl` と `.chezmoitemplates/zed-settings.json` がなく `FileNotFoundError`）

- [ ] **Step 3: 土台を移し、`--source` を足す**

Run: `git mv dot_config/zed/private_settings.json .chezmoitemplates/zed-settings.json`。`tests/chezmoi_template.py` の引数に `"--source", str(REPO_ROOT)` を足す。

- [ ] **Step 4: `dot_config/zed/modify_private_settings.json.tmpl` を書く**

先頭は `#!/usr/bin/env python3`、docstring でこのファイルの役割（Zed が接続ごとに `ssh_connections` を書き足すので、それだけを今のファイルから引き継ぐ）を書く。土台は `BASE = base64.b64decode("{{ include ".chezmoitemplates/zed-settings.json" | b64enc }}").decode()`。`strip_jsonc` は 1 文字ずつ走査し、文字列の中（`\` のエスケープを考慮）以外の `//` から行末、`/* */` を消し、続いて文字列の外の `,` の後に空白だけを挟んで `]` か `}` が来るものを消す。`main` は空白だけの入力なら `BASE` をそのまま出し、`ValueError` なら `zed settings: <理由>` を標準エラーに出して 1 を返す。

- [ ] **Step 5: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_zed_settings -v`
Expected: PASS（8 件、system Python がなければ 1 件 skip）

- [ ] **Step 6: 全テストと pre-commit**

Run: `git add -A .chezmoitemplates dot_config/zed tests && uvx pre-commit run --all-files && uv run python -m unittest discover -s tests`
Expected: すべて Passed / OK

- [ ] **Step 7: コミット**

```bash
git commit -m "fix(zed): keep SSH connections that Zed adds across chezmoi apply"
```

### Task 2: ドキュメントと実機での確認

**Files:**
- Modify: `AGENTS.md`（`## Zed` の節）

**Interfaces:**
- Consumes: Task 1 の `.chezmoitemplates/zed-settings.json` と `dot_config/zed/modify_private_settings.json.tmpl`。

- [ ] **Step 1: `AGENTS.md` の Zed の節を書き換える**

パスを `.chezmoitemplates/zed-settings.json` にし、次の 1 文を足す: `dot_config/zed/modify_private_settings.json.tmpl` carries `ssh_connections` over from the live file, because Zed appends to it on every new connection; do not add it to the base settings.

- [ ] **Step 2: 実機で差分がないことを確かめる**

Run: `chezmoi --no-pager diff ~/.config/zed/settings.json`
Expected: 出力なし（今の `fox.rewse.jp` の接続先が残る）

- [ ] **Step 3: 反映する**

Run: `chezmoi --no-pager apply --no-tty ~/.config/zed/settings.json && chezmoi --no-pager status ~/.config/zed/settings.json`
Expected: エラーなし、status の出力なし

- [ ] **Step 4: コミット**

```bash
git add AGENTS.md
git commit -m "docs: describe how Zed settings keep SSH connections"
```
