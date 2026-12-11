# Rex の SSH エージェント転送アクション 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rex のパレットとショートカットから、フォーカスしているセッションへ手元の 1Password の SSH エージェントを転送し、パレットから止められるようにする。転送中の Rex のターミナルでは ssh が転送された鍵を自動で使う。

**Architecture:** `.chezmoitemplates/rex-init.lua` に二つの `rex.action` と一つの `rex.bind` を足し、アクションは同梱の `rex` CLI を `rex.exec` / `rex.exec.start` で呼ぶ。`private_dot_ssh/private_config.tmpl` の macOS の部分に `Match exec` を足し、Rex のソケットが鍵を持つときだけ `IdentityAgent SSH_AUTH_SOCK` にする。

**Tech Stack:** Rex の Lua 5.1 API、OpenSSH の設定、chezmoi テンプレート、Python の unittest。

**Spec:** `docs/superpowers/archive/specs/2026-12-11-rex-ssh-agent-forward-design.md`

## Global Constraints

- 1Password のソケット: `$HOME/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock`（Lua では `os.getenv("HOME")` から組み立てる。`rex.exec` はシェルを通さないので `$HOME` は展開されない）
- `rex` CLI: `$HOME/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex`（Rex Server の `PATH` にある保証がないので絶対パスで呼ぶ）
- アクションのタイトル: 「Forward SSH Agent to This Session」と「Stop SSH Agent Forward」
- ショートカット: `alt+cmd+a` を開始アクションにだけ割り当てる
- コード中のコメントは英語、コミットメッセージは Conventional Commits の `feat:`。公開リポジトリなので、コミットメッセージとコメントにホスト名を書かない
- push とプルリクエストの作成は、ユーザーの明示的な許可を得てから

## 計画前に確かめた事実

- `rex forward ls --json` は `{"forwards": [...]}` を返し、各要素は `session_id`、`block_id`、`state`、`client_label`、`listen`、`connect` などを持つ。`id` はない。ssh-agent の転送では `connect` が `--agent` に渡したソケットのパスになる。
- `rex forward close -s <session> <block_id>` で閉じられ、そのとき前面の `rex forward ssh-agent` のプロセスも終わる。
- 転送中もターミナルの `SSH_AUTH_SOCK` は Rex のソケットのままで、そのソケットが転送先につながる（`rex forward ssh-agent --help`）。
- `ssh-add -l` は、接続できないソケットで終了コード 2、鍵のないエージェントで 1 を返す。
- `rex config check <path>` はファイルを読み込み、`bindings:` と `actions:` の数とエラーを報告し、エラーがあれば終了コード 1 を返す。手元に Lua の処理系はない。

## Review Focus

- 手元のセッション（`ctx.server` がない）で開始アクションを使う: `-S` を付けずに転送が始まる。Task 2 のテストで引数の組み立てを確かめる。
- 転送していないセッションで停止アクションを使う: 何も閉じず、エラーにもならない。Task 2 のテストで確かめる。
- Rex の外のターミナルで、macOS 標準のエージェントが鍵を持っている: `IdentityAgent` は 1Password のまま。Task 1 のテストで確かめる。
- 転送が orphaned で、Rex のソケットにつないでもすぐ切られる: `ssh-add -l` が 0 以外で終わり、1Password に戻る。Task 1 のテスト（スタブが 2 を返す場合）で確かめる。
- Linux のホスト: `Match exec` は描画されない。Task 1 のテストで確かめる。

---

### Task 1: SSH の設定で転送された鍵を使う

**Files:**
- Modify: `private_dot_ssh/private_config.tmpl`（`{{- if eq .chezmoi.os "darwin" }}` の直後、`{{- if eq .chezmoi.hostname "7cf34ded5d65" }}` より前）
- Test: `tests/test_ssh_config.py`

**Interfaces:**
- Produces: なし（Task 2 とは独立）

- [ ] **Step 1: テストを書く**

`RenderedSshConfig` の `nc` スタブと同じ方法で、`exit "$SSH_ADD_STUB_EXIT"` するだけの `ssh-add` スタブを同じ `bin` に置く。`options()` にキーワード引数 `auth_sock: str = ""` と `ssh_add_exit: int = 1` を足し、環境の `SSH_AUTH_SOCK` と `SSH_ADD_STUB_EXIT` に渡す。新しいクラス `SshForwardedAgentTest` を作る。

```python
REX_SOCK = "/Users/u/Library/Application Support/rex/agent/abc/t-123"
ONEPASSWORD = "~/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"

def test_rex_terminal_with_keys_uses_its_agent(self):
    # darwin, hostname "test" と "7cf34ded5d65" の両方、MANAGED_SERVERS + OTHER_HOSTS のすべてで
    self.assertEqual(rendered.options(host, "identityagent", auth_sock=REX_SOCK, ssh_add_exit=0), {"SSH_AUTH_SOCK"})

def test_rex_terminal_without_keys_uses_1password(self):
    # ssh_add_exit が 1 と 2 のそれぞれで
    self.assertEqual(rendered.options(host, "identityagent", auth_sock=REX_SOCK, ssh_add_exit=exit_code), {ONEPASSWORD})

def test_other_agents_with_keys_do_not_replace_1password(self):
    for sock in ("/private/tmp/com.apple.launchd.x/Listeners", ""):
        self.assertEqual(rendered.options(host, "identityagent", auth_sock=sock, ssh_add_exit=0), {ONEPASSWORD})

def test_linux_hosts_never_use_the_forwarded_agent(self):
    # linux, hostname "fox" で、REX_SOCK と ssh_add_exit=0 でも "SSH_AUTH_SOCK" にならない
```

`ssh -G` が `IdentityAgent` の値を展開して表示する場合は、`ONEPASSWORD` を `ssh -G` の実際の出力に合わせる。

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_ssh_config.SshForwardedAgentTest -v`
Expected: `test_rex_terminal_with_keys_uses_its_agent` が FAIL、ほかは PASS

- [ ] **Step 3: `Match exec` を足す**

```
Match exec "case $SSH_AUTH_SOCK in */rex/agent/*) ssh-add -l >/dev/null 2>&1 ;; *) exit 1 ;; esac"
  IdentityAgent SSH_AUTH_SOCK
```

`case` の語は単語分割されないので、空白を含むパスでも引用符は要らない。前に英語のコメントで、Rex のソケットが鍵を持つのは転送中だけであること、Rex の外の標準エージェントは対象にしないこと、`Host *` より前に置く理由（ssh は最初に読んだ値を使う）を書く。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_ssh_config -v`
Expected: すべて PASS

- [ ] **Step 5: コミット**

```bash
git add private_dot_ssh/private_config.tmpl tests/test_ssh_config.py
git commit -m "feat(ssh): use the agent a Rex forward provides"
```

### Task 2: 開始と停止のアクション

**Files:**
- Modify: `.chezmoitemplates/rex-init.lua`（末尾に追加）
- Test: `tests/test_rex_init.py`

**Interfaces:**
- Produces: アクション名 `forward_ssh_agent` と `stop_ssh_agent_forward`、`rex.bind("alt+cmd+a", "forward_ssh_agent")`

- [ ] **Step 1: テストを書く**

手元に Lua の処理系がないので、Rex 同梱の処理系を使い、`rex` CLI があるときだけ動くテストにする（`shutil.which("rex")` がなければ skip、CI では skip される）。ファイルの読み込みは `rex config check` で確かめる。引数の組み立ては純粋な Lua の関数に切り出し、一時ファイルに書いたドライバースクリプトを `rex do <path>` で実行して確かめる。ドライバーは `dofile(<base>)` のあと関数を呼び、結果を `print(rex.json.encode(...))` で標準出力に出す（`print` が標準出力に届かなければ `io.write` にする）。

```python
def test_config_loads_with_both_actions(self):
    result = subprocess.run([REX, "config", "check", str(BASE_PATH)], capture_output=True, text=True)
    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
    self.assertIn("actions: 2", result.stdout)
    self.assertIn("bindings: 2", result.stdout)

def test_forward_argv_omits_server_for_a_local_session(self):
    # rex do で base を dofile し、_G.rex_ssh_agent.forward_argv({ session_id = "session:x" }) を JSON で出す
    self.assertEqual(argv[1:], ["forward", "ssh-agent", "-s", "session:x", "--agent", AGENT_SOCK])

def test_forward_argv_targets_the_owning_server(self):
    # ctx に server = "home" を足す
    self.assertEqual(argv[1:4], ["-S", "home", "forward"])

def test_forwards_to_close_picks_only_1password_forwards(self):
    # forwards_to_close(decoded_json) に、connect が AGENT_SOCK のものと別のソケットのもの、空の一覧を渡す
    self.assertEqual(ids, ["block:a"])  # 空の一覧では []
```

`rex do` でファイルを読み込むと `rex.action` は定義され、`rex.bind` と `rex.set` は効果がないので、読み込み自体は副作用がない。テストから呼べるように、純粋な関数を `rex_ssh_agent` というグローバルなテーブルに置く（名前がほかとぶつからないように一つにまとめる）。

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_rex_init -v`
Expected: 新しいテストが FAIL（`actions: 0`、`rex_ssh_agent` が nil）

- [ ] **Step 3: アクションを実装する**

`rex_ssh_agent` テーブルに次を置く。

- `rex_ssh_agent.forward_argv(ctx) -> {string}`: `{ REX, [-S, ctx.server], "forward", "ssh-agent", "-s", ctx.session_id, "--agent", AGENT_SOCK }`
- `rex_ssh_agent.list_argv(ctx) -> {string}`: `{ REX, [-S, ctx.server], "forward", "ls", "-s", ctx.session_id, "--json" }`
- `rex_ssh_agent.forwards_to_close(listing) -> {string}`: `listing.forwards` のうち `connect == AGENT_SOCK` のものの `block_id`
- `rex_ssh_agent.close_argv(ctx, ids) -> {string}`: `{ REX, [-S, ctx.server], "forward", "close", "-s", ctx.session_id, ids... }`

`forward_ssh_agent` の `run` は `rex.exec.start(forward_argv(ctx), { detach = true })` を呼び、失敗したら `error()` で理由を返す。`stop_ssh_agent_forward` の `run` は `rex.exec(list_argv(ctx), { timeout = 10 })` の出力を `rex.json.decode` し、閉じる対象があれば `rex.exec(close_argv(...), { timeout = 10 })` を呼ぶ。対象がなければ何もせずに戻る。どちらも `category = "SSH"` にする。`rex.bind("alt+cmd+a", "forward_ssh_agent")` を足す。各ブロックの前に英語のコメントで、アクションは手元の Mac で動くので手元の 1Password が転送されること、`detach` が要る理由（アクションが戻ると起動したコマンドが止められる）を書く。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_rex_init -v`
Expected: すべて PASS

- [ ] **Step 5: コミット**

```bash
git add .chezmoitemplates/rex-init.lua tests/test_rex_init.py
git commit -m "feat(rex): add actions that forward the 1Password SSH agent"
```

### Task 3: 実機で確かめる

**Files:**
- Modify: Task 2 の `.chezmoitemplates/rex-init.lua`（結果に応じて）

- [ ] **Step 1: 適用して読み込ませる**

Run: `chezmoi apply --force ~/.config/rex/init.lua ~/.ssh/config && rex config reload`
Expected: `rex config check` にエラーがない

- [ ] **Step 2: リモートのセッションで開始する**

ユーザーに、自宅の Mac の確認用セッション（ansible-playbooks）にフォーカスして ⌥⌘A を押してもらう。
Run: `rex -S youth forward ls -s session:01a26297-a81b-7246-805a-4a3d54d73b34`
Expected: `active` の転送が一つあり、CONNECT が 1Password のソケット。転送が見つからなければ、`ctx.server` の値を `rex.log` ではなく `error()` のメッセージで確かめ、`rex -S` に渡せる形に直してから繰り返す。

- [ ] **Step 3: 承認ダイアログと ssh を確かめる**

ユーザーに、そのセッションのターミナルで `ssh -T git@github.com` を実行してもらう（自宅の Mac にも `chezmoi apply` 済みであること）。
Expected: 会社の Mac の画面に 1Password の承認ダイアログが出て、承認すると GitHub の挨拶が表示される。

- [ ] **Step 4: 停止する**

ユーザーにパレットから「Stop SSH Agent Forward」を実行してもらう。
Run: `rex -S youth forward ls -s session:01a26297-a81b-7246-805a-4a3d54d73b34; pgrep -fl 'forward ssh-agent'`
Expected: 転送もプロセスも残っていない。そのターミナルの `ssh-add -l` が「The agent has no identities.」を返す。

- [ ] **Step 5: 直した点があればコミット**

```bash
git add .chezmoitemplates/rex-init.lua
git commit -m "fix(rex): <what the check found>"
```

### Task 4: 仕上げ

- [ ] **Step 1: 検証を流す**

Run: `git add -A && uvx pre-commit run --all-files && uv run python -m unittest discover -s tests`
Expected: すべて Passed / OK。フックが整形したファイルがあればコミットする。

- [ ] **Step 2: 設計メモと計画を archive に移す**

```bash
git mv docs/superpowers/specs/2026-12-11-rex-ssh-agent-forward-design.md docs/superpowers/archive/specs/
git mv docs/superpowers/plans/2026-12-11-rex-ssh-agent-forward.md docs/superpowers/archive/plans/
git commit -m "docs: archive the Rex SSH agent forward spec and plan"
```

- [ ] **Step 3: push とプルリクエストの許可をユーザーにもらう**
