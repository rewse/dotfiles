# Rex で再開した Kiro セッションの起動時報告 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rex のペインで `--resume-id` 付きで起動した `kiro-cli chat` が、プロンプトを待たずに OSC 7577 の再開報告を出すようにする。

**Architecture:** `~/.local/libexec/rex-kiro/kiro-cli`（bash）を PATH の先頭に置く。条件がそろうと `rex-kiro.py launch $$` を裏で起動してから本物の kiro-cli を exec する。`rex-kiro.py` の新しい `launch` モードは、pid が kiro-cli に exec し終わるのを待ってから、既存の関数で報告を組んで tty に書く。

**Tech Stack:** bash、Python 3.9 互換（`/usr/bin/python3`）、chezmoi テンプレート、`unittest`。

**Spec:** `docs/superpowers/archive/specs/2026-11-29-rex-kiro-relaunch-report-design.md`

## Global Constraints

- ラッパーは macOS の全ホストに配り、Linux には配らない（`.chezmoiignore` の非 darwin 側）。
- 本物の kiro-cli はパスを固定しない。PATH 上でラッパー自身（`-ef` で同一のファイル）を除いた最初の実行可能な `kiro-cli` を使う。見つからなければ stderr に `kiro-cli: no kiro-cli found on PATH after the Rex wrapper` を出して終了コード 127。
- 報告プロセスを起動する条件は、`OSC7577_TOKEN` が空でない、`$1` が `chat`、引数に `--resume-id` か `--resume-id=…` がある、の 3 つすべて。
- どの経路でも最後は `exec "$real" "$@"`。ラッパーは引数、入出力、終了コードを変えない。
- `launch` の待ちは最大 10 秒、間隔 0.1 秒。条件は `process_args(pid)` の argv[0] の basename が `kiro-cli`。
- `rex-kiro.py` は `/usr/bin/python3`（3.9）で動くこと。例外はすべて握りつぶし、何も出力しない。
- `dot_zshrc.tmpl` の `kiro-cli()` 関数は変えない。
- コメントとコミットメッセージは英語、Conventional Commits。`dot_*` の変更に `docs:` を使わない。

## Review Focus

- フックファイルがない HOME でも、ラッパーは本物の kiro-cli を起動する（Task 2 の `test_runs_without_the_hook`）。
- PATH にラッパーが 2 回、またはラッパーへのシンボリックリンクが本物より前にあっても、自分を呼び返さずに本物を見つける（Task 2 の `test_skips_itself_on_path`）。
- 空白や引用符を含む引数と、0 以外の終了コードがそのまま通る（Task 2 の `test_passes_arguments_and_status_through`）。
- pid が exec しないまま 10 秒たつ、または途中で消える場合は何も書かない（Task 1 の `test_wait_for_exec_times_out` と `test_launch_does_nothing_when_the_process_is_gone`）。
- `--resume-id` の値が Kiro のセッション ID でない場合は何も書かない（Task 1 の `test_launch_skips_a_bad_resume_id`）。

---

### Task 1: `rex-kiro.py` の `launch` モード

**Files:**
- Modify: `dot_agents/hooks/executable_rex-kiro.py`
- Test: `tests/test_kiro_hooks.py`（`RexKiroMainTest` の後ろに `RexKiroLaunchTest` を追加）

**Interfaces:**
- Consumes: 既存の `process_args(pid) -> list[str] | None`、`ps_lookup(pid) -> Process | None`、`resume_argv(args, session_id) -> list[str] | None`、`report_sequence(argv, cwd, pid, now, token) -> bytes | None`、`write_tty(path, data)`。
- Produces:
  - `resume_id(args: list[str]) -> str | None`: `args`（argv[0] を除く）から `--resume-id X` か `--resume-id=X` の値を返す。複数あれば最後のもの。ない、または値が欠けていれば `None`。
  - `wait_for_exec(pid: int, timeout: float = 10.0, interval: float = 0.1) -> list[str] | None`: argv[0] の basename が `kiro-cli` になった argv を返す。`process_args` が `None` を返したら（プロセスが消えた）すぐ `None`、時間切れも `None`。時刻は `time.monotonic()`、待ちは `time.sleep(interval)`。
  - `launch(pid: int) -> None`: Step 3 の手順。
  - `__main__` は `len(sys.argv) == 3 and sys.argv[1] == "launch"` なら `launch(int(sys.argv[2]))`、それ以外は従来の `main()`。どちらも `contextlib.suppress(Exception)` の中。

- [ ] **Step 1: 失敗するテストを書く**

`RexKiroLaunchTest` を追加する。`setUp` は `RexKiroMainTest` と同じく `load_rex_kiro` し、`write_tty` を `self.written` に追記する関数へ、`ps_lookup` を `{10: Process(10, 5, "ttys001", "kiro-cli")}.get` へ、`self.rex.time.sleep` を何もしない関数へ差し替え、`OSC7577_TOKEN` を `"t" * 22` にする。

```python
def test_resume_id(self) -> None:
    self.assertEqual(self.rex.resume_id(["chat", "--resume-id", "sess_a"]), "sess_a")
    self.assertEqual(self.rex.resume_id(["chat", "--resume-id=sess_b"]), "sess_b")
    self.assertEqual(
        self.rex.resume_id(["chat", "--resume-id", "sess_a", "--resume-id=sess_c"]),
        "sess_c",
    )
    self.assertIsNone(self.rex.resume_id(["chat", "--trust-all-tools"]))
    self.assertIsNone(self.rex.resume_id(["chat", "--resume-id"]))

def test_wait_for_exec_returns_the_kiro_argv(self) -> None:
    calls = iter([
        ["/bin/bash", "/x/kiro-cli", "chat"],
        ["/opt/homebrew/bin/kiro-cli", "chat", "--resume-id", "sess_a"],
    ])
    with unittest.mock.patch.object(self.rex, "process_args", lambda pid: next(calls)):
        self.assertEqual(
            self.rex.wait_for_exec(10),
            ["/opt/homebrew/bin/kiro-cli", "chat", "--resume-id", "sess_a"],
        )

def test_wait_for_exec_times_out(self) -> None:
    clock = iter(range(100))
    with unittest.mock.patch.object(self.rex, "process_args", lambda pid: ["/bin/bash"]), \
         unittest.mock.patch.object(self.rex.time, "monotonic", lambda: next(clock)):
        self.assertIsNone(self.rex.wait_for_exec(10, timeout=5))

def test_wait_for_exec_stops_when_the_process_is_gone(self) -> None:
    with unittest.mock.patch.object(self.rex, "process_args", lambda pid: None):
        self.assertIsNone(self.rex.wait_for_exec(10))

def test_launch_reports_to_the_kiro_tty(self) -> None:
    argv = ["/opt/homebrew/bin/kiro-cli", "chat", "--resume-id", "sess_8ecf0cef", "--trust-all-tools"]
    with unittest.mock.patch.object(self.rex, "process_args", lambda pid: argv), \
         unittest.mock.patch.object(self.rex.os, "getcwd", lambda: "/tmp/project"):
        self.rex.launch(10)
    [(path, data)] = self.written
    self.assertEqual(path, "/dev/ttys001")
    fields = osc7577(data)
    self.assertEqual(fields["pid"], "10")
    self.assertEqual(
        [b64(a) for a in fields["argv"].split(",")],
        ["kiro-cli", "chat", "--resume-id", "sess_8ecf0cef", "--trust-all-tools"],
    )
    self.assertEqual(b64(fields["cwd"]), "/tmp/project")

def test_launch_does_nothing_without_token(self) -> None:
    with unittest.mock.patch.dict(os.environ, {}, clear=True), \
         unittest.mock.patch.object(self.rex, "process_args", lambda pid: ["kiro-cli", "chat", "--resume-id", "sess_a"]):
        self.rex.launch(10)
    self.assertEqual(self.written, [])

def test_launch_does_nothing_when_the_process_is_gone(self) -> None:
    with unittest.mock.patch.object(self.rex, "process_args", lambda pid: None):
        self.rex.launch(10)
    self.assertEqual(self.written, [])

def test_launch_does_nothing_without_a_tty(self) -> None:
    with unittest.mock.patch.object(self.rex, "process_args", lambda pid: ["kiro-cli", "chat", "--resume-id", "sess_a"]), \
         unittest.mock.patch.object(self.rex, "ps_lookup", lambda pid: self.rex.Process(10, 5, None, "kiro-cli")):
        self.rex.launch(10)
    self.assertEqual(self.written, [])

def test_launch_skips_a_bad_resume_id(self) -> None:
    with unittest.mock.patch.object(self.rex, "process_args", lambda pid: ["kiro-cli", "chat", "--resume-id", "bad/id"]):
        self.rex.launch(10)
    self.assertEqual(self.written, [])
```

`RexKiroMainTest` の `test_runs_on_the_system_python` の隣に、システム Python で `launch` を実行するテストを足す。

```python
@unittest.skipUnless(SYSTEM_PYTHON.exists(), "needs the macOS system Python")
def test_launch_runs_on_the_system_python(self) -> None:
    # The sleeping child never becomes kiro-cli, so launch waits out its
    # timeout and writes nothing.
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    self.addCleanup(child.wait)
    self.addCleanup(child.kill)
    result = subprocess.run(
        [str(SYSTEM_PYTHON), str(self.tmp / "hooks/rex-kiro.py"), "launch", str(child.pid)],
        capture_output=True, text=True, check=False, timeout=20,
        env={**os.environ, "OSC7577_TOKEN": "t" * 22},
    )
    self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks -k Launch -v`
Expected: FAIL（`AttributeError: module 'rex_kiro' has no attribute 'resume_id'` など）

- [ ] **Step 3: `resume_id`、`wait_for_exec`、`launch` を実装し、`__main__` で振り分ける**

`launch(pid)` の手順: `OSC7577_TOKEN` がなければ戻る → `argv = wait_for_exec(pid)`、`None` なら戻る → `proc = ps_lookup(pid)`、`None` か tty なしなら戻る → `resume = resume_argv(argv[1:], resume_id(argv[1:]) or "")`、`None` なら戻る → `report_sequence(resume, os.getcwd(), pid, int(time.time()), token)` を `/dev/<tty>` に書く（`None` なら書かない）。

モジュールの docstring の Usage を `rex-kiro.py (run on SessionStart and Stop)` と `rex-kiro.py launch PID (run by the kiro-cli wrapper)` の 2 行にし、再開で起動した Kiro はプロンプトまでフックを発火しないので、ラッパーが起動時に `launch` で報告させる、という段落を足す。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks 2>&1 | tail -3`
Expected: `OK`（skip を含んでよい）

- [ ] **Step 5: コミット**

```bash
git add dot_agents/hooks/executable_rex-kiro.py tests/test_kiro_hooks.py
git commit -m "feat(rex): report a resumed Kiro session when the wrapper launches it"
```

### Task 2: `kiro-cli` ラッパー

**Files:**
- Create: `dot_local/libexec/rex-kiro/executable_kiro-cli`（テンプレートではない）
- Test: `tests/test_kiro_hooks.py`（`RexKiroWrapperTest` を追加）

**Interfaces:**
- Consumes: Task 1 の `rex-kiro.py launch PID`。パスは `"$HOME/.agents/hooks/rex-kiro.py"`。
- Produces: `~/.local/libexec/rex-kiro/kiro-cli`。Task 3 がこのディレクトリを PATH と `.chezmoiignore` に載せる。

- [ ] **Step 1: 失敗するテストを書く**

`RexKiroWrapperTest.setUp` は一時ディレクトリ `self.tmp` に次を作る。`self.wrapper / "kiro-cli"` は `REPO_ROOT / "dot_local/libexec/rex-kiro/executable_kiro-cli"` のコピー（0755）。`self.real / "kiro-cli"` は偽の本物で、`sleep 0.3` してから `$$` と引数を NUL 区切りで `$KIRO_CALLS` に書き、`exit "${FAKE_STATUS:-0}"` する。`self.home / ".agents/hooks/rex-kiro.py"` は偽のフック（0755 の sh）で、`"$@"` を NUL 区切りで `$HOOK_CALLS` に書く。

`run_wrapper(*args, token="t" * 22, path=None, status=0)` は `PATH`（既定は `f"{self.wrapper}:{self.real}:/usr/bin:/bin"`）、`HOME=self.home`、`FAKE_STATUS`、`KIRO_CALLS`、`HOOK_CALLS`、`OSC7577_TOKEN`（`None` なら環境から消す）で `self.wrapper / "kiro-cli"` を実行し、`(CompletedProcess, kiro_calls, hook_calls)` を返す。呼び出しごとに記録ファイルを消す。フックの記録は最大 5 秒ポーリングし、出ないまま 5 秒たてば空リストとする。`test_does_not_launch…` のように記録が出ない想定のケースでも、終了後 0.5 秒待ってから読む。

```python
def test_passes_arguments_and_status_through(self) -> None:
    result, kiro, hook = self.run_wrapper("chat", "--agent", "my agent", "it's", status=3, token=None)
    self.assertEqual(result.returncode, 3)
    self.assertEqual(kiro[1:], ["chat", "--agent", "my agent", "it's"])
    self.assertEqual(hook, [])

def test_launches_the_report_for_a_resumed_chat(self) -> None:
    for resume in (["--resume-id", "sess_a"], ["--resume-id=sess_a"]):
        with self.subTest(resume=resume):
            result, kiro, hook = self.run_wrapper("chat", *resume, "--trust-all-tools")
            self.assertEqual(result.returncode, 0, result.stderr)
            # exec keeps the wrapper's pid, so the hook gets kiro-cli's pid.
            self.assertEqual(hook, ["launch", kiro[0]])

def test_does_not_launch_outside_rex_or_a_resumed_chat(self) -> None:
    for args, token in (
        (["chat", "--resume-id", "sess_a"], None),
        (["chat", "--resume-id", "sess_a"], ""),
        (["chat", "--trust-all-tools"], "t" * 22),
        (["settings", "--resume-id", "sess_a"], "t" * 22),
    ):
        with self.subTest(args=args, token=token):
            result, kiro, hook = self.run_wrapper(*args, token=token)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(kiro[1:], args)
            self.assertEqual(hook, [])

def test_runs_without_the_hook(self) -> None:
    (self.home / ".agents/hooks/rex-kiro.py").unlink()
    result, kiro, _ = self.run_wrapper("chat", "--resume-id", "sess_a")
    self.assertEqual((result.returncode, result.stderr), (0, ""))
    self.assertEqual(kiro[1:], ["chat", "--resume-id", "sess_a"])

def test_skips_itself_on_path(self) -> None:
    link = self.tmp / "link"
    link.mkdir()
    (link / "kiro-cli").symlink_to(self.wrapper / "kiro-cli")
    path = f"{self.wrapper}:{link}:{self.wrapper}:{self.real}:/usr/bin:/bin"
    result, kiro, _ = self.run_wrapper("--version", path=path)
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(kiro[1:], ["--version"])

def test_fails_without_a_real_kiro_cli(self) -> None:
    result, kiro, _ = self.run_wrapper("chat", path=f"{self.wrapper}:/usr/bin:/bin")
    self.assertEqual(result.returncode, 127)
    self.assertIn("no kiro-cli found on PATH after the Rex wrapper", result.stderr)
    self.assertEqual(kiro, [])
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks -k Wrapper -v`
Expected: FAIL（ラッパーのソースがないので `FileNotFoundError`）

- [ ] **Step 3: ラッパーを書く**

`#!/bin/bash`、`set -uo pipefail`。冒頭のコメントに、Rex が再開した Kiro はプロンプトまでフックを発火しないので起動時に報告させること、`~/.local/bin/kiro-cli` を Toolbox が管理するホストがあるので別ディレクトリに置くこと、pid を引き継ぐため exec すること、を書く。本物の探索は `IFS=:` で PATH を回し、`[[ -x "$dir/kiro-cli" && ! "$dir/kiro-cli" -ef "${BASH_SOURCE[0]}" ]]` を満たす最初のもの。報告プロセスは、フックが実行可能なときだけ `"$hook" launch "$$" </dev/null >/dev/null 2>&1 &` で起動する。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks -k Wrapper -v`
Expected: `OK`

- [ ] **Step 5: コミット**

```bash
git add dot_local/libexec/rex-kiro/executable_kiro-cli tests/test_kiro_hooks.py
git commit -m "feat(rex): add a kiro-cli wrapper that reports resumed sessions at launch"
```

### Task 3: PATH と配布先

**Files:**
- Modify: `dot_zprofile.tmpl`（youth ブロックの後ろ、最後の `# >>>` の前）
- Modify: `.chezmoiignore`（非 darwin 側、`.config/rex` の次）
- Test: `tests/test_kiro_hooks.py`（`test_linux_ignores_rex_files` の拡張と、新しい `RexKiroPathTest`）

**Interfaces:**
- Consumes: Task 2 のディレクトリ `~/.local/libexec/rex-kiro`。
- Produces: macOS のログインシェルで、そのディレクトリが PATH の先頭になる。

- [ ] **Step 1: 失敗するテストを書く**

`test_linux_ignores_rex_files` のパスに `".local/libexec/rex-kiro"` を足す。定数 `ZPROFILE = REPO_ROOT / "dot_zprofile.tmpl"` を足し、`RexKiroPathTest` を追加する。`render(chezmoi)` は `chezmoi_template.execute_template(ZPROFILE.read_text(), chezmoi)` の returncode が 0 であることを確かめて stdout を返す。

```python
WRAPPER_PATH = 'path=("${HOME}/.local/libexec/rex-kiro" $path)'

def test_wrapper_dir_comes_first_on_every_mac(self) -> None:
    for hostname in ("youth", "7cf34ded5d65"):
        with self.subTest(hostname=hostname):
            text = self.render({"hostname": hostname, "os": "darwin"})
            self.assertIn(WRAPPER_PATH, text)
            self.assertLess(text.rindex("zprofile.post.zsh"), text.index(WRAPPER_PATH))
            if hostname == "youth":
                self.assertLess(
                    text.rindex('path=("${HOME}/.local/bin" $path)'),
                    text.index(WRAPPER_PATH),
                )

def test_linux_does_not_add_the_wrapper_dir(self) -> None:
    text = self.render({"hostname": "fox", "os": "linux"})
    self.assertNotIn("rex-kiro", text)
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks -k Rex -v 2>&1 | tail -5`
Expected: FAIL（`WRAPPER_PATH` が描画結果にない、`.local/libexec/rex-kiro` が `.chezmoiignore` にない）

- [ ] **Step 3: zprofile と .chezmoiignore を変える**

`dot_zprofile.tmpl` の youth ブロックの後ろ、最後の `# >>>` の前に、`{{ if eq .chezmoi.os "darwin" -}}` … `{{- end }}` で囲んで、`[[ -d "${HOME}/.local/libexec/rex-kiro" ]]` のときだけ `path=("${HOME}/.local/libexec/rex-kiro" $path)` を足す。コメントは `# Rex resumes programs through the login shell's PATH, so the kiro-cli wrapper must come before every other kiro-cli.`。`.chezmoiignore` の非 darwin 側に `.local/libexec/rex-kiro` を足す（`.config/rex` の次）。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks tests.test_container_wrapper tests.test_zprofile_path 2>&1 | tail -3`
Expected: `OK`

- [ ] **Step 5: コミット**

```bash
git add dot_zprofile.tmpl .chezmoiignore tests/test_kiro_hooks.py
git commit -m "feat(rex): put the kiro-cli wrapper first on the macOS login PATH"
```

### Task 4: 全体検証と実機確認

**Files:** なし（検証のみ）

- [ ] **Step 1: リポジトリの検証を通す**

Run: `uvx pre-commit run --all-files && uv run python -m unittest discover -s tests 2>&1 | tail -3`
Expected: すべての hook が Passed、unittest が `OK`。hook が整形したファイルがあればコミットする。

- [ ] **Step 2: worktree から youth に適用する**

Run: `chezmoi --no-pager -S <worktree> diff ~/.local/libexec ~/.zprofile ~/.agents/hooks/rex-kiro.py` で差分を見てから、同じ対象に `chezmoi -S <worktree> apply`。
Expected: この 3 つのパスだけが変わる。マージ後に main から `chezmoi apply` し直す。

- [ ] **Step 3: Rex のログインシェルでの解決先を確かめる**

Run: `rex run --focus=false --keep-open -- zsh -lc 'whence -p kiro-cli'`、続けて `rex capture -b <block>`。
Expected: `/Users/tats/.local/libexec/rex-kiro/kiro-cli`

- [ ] **Step 4: 再開セッションがプロンプトなしで報告することを確かめる**

一時ディレクトリで `rex run --focus=false -c <dir> -- kiro-cli chat --trust-all-tools` を起動し、プロンプトを 1 回送ってから `program_resume_records` でセッションの短い ID を読み、`/quit` する。次に同じディレクトリで `rex run --focus=false -c <dir> -- kiro-cli chat --resume-id <short id> --trust-all-tools` を起動し、プロンプトを送らずに 15 秒待つ。
Expected: `rex block call -b <block> program_resume_records` に `"trusted":true` で `command` が `["kiro-cli","chat","--resume-id","<short id>","--trust-all-tools"]` のレコードが 1 件ある。

- [ ] **Step 5: 利用者に Rex の 2 回連続再起動と 7cf34ded5d65 での確認を頼む**

Rex の再起動は全ペインに影響するので、利用者に頼む。Expected: 2 回続けて再起動しても同じ会話が復元される。7cf34ded5d65 では Step 3 と 4 を同じ手順で確かめてもらう。

- [ ] **Step 6: マージ時に spec と plan をアーカイブする**

PR をスカッシュマージする前に、spec と plan を `docs/superpowers/archive/specs/` と `docs/superpowers/archive/plans/` へ同じファイル名で `git mv` してコミットする。push、PR の作成、マージは利用者に確認してから行う。
