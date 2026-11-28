# Rex で Kiro CLI のセッションを再開する Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rex のペインで動く Kiro CLI が SessionStart と Stop で OSC 7577 の再開コマンドを報告し、`resume.trust.kiro` ルールで Rex の再起動後に同じ会話へ戻る。

**Architecture:** 新しいフック `rex-kiro.py` が祖先の `kiro-cli` プロセスを `ps` で探し、その tty と正確な argv（macOS の `KERN_PROCARGS2`）から再開コマンドを作って tty に書く。起動オプションの整理は `otty-kiro.py` の `resume_args` を `importlib` で読み込んで使う。Rex 側のルールは `dot_config/rex/init.lua` で配る。

**Tech Stack:** Python 3（macOS システム Python 3.9 互換）、`ctypes`、chezmoi テンプレート、Rex の Lua 設定、`unittest`。

**Spec:** `docs/superpowers/archive/specs/2026-11-29-rex-kiro-resume-design.md`

## Global Constraints

- 配布は macOS だけ。`.chezmoiignore` の Linux 側に `.agents/hooks/rex-kiro.py`、`.config/rex`、`.kiro/hooks/rex-kiro.json` を足す。
- `OSC7577_TOKEN` がなければ何もしない。
- 報告の形式は `\x1b]7577;pid=<pid>:time=<秒>:argv=<b64,...>:cwd=<b64>:mac=<hex>\x1b\\`。`mac` は `sha256(本文 + ":" + トークン)` の 16 進 64 桁。
- 再開コマンドは `kiro-cli chat --resume-id <短縮 ID> <残したオプション>`。短縮 ID は最初の `-` より前（例 `sess_58f8ff53`）で、`[A-Za-z0-9_]{1,128}` に合うこと。（Task 4 で順序を修正: Rex のルールは `chat --resume-id <id>` を先頭一致で見る）
- `--no-interactive` の実行と位置引数（起動時の質問）は再開しない。
- `clear` は送らない。
- ファイル先頭に `from __future__ import annotations` を置く（システム Python 3.9 対策）。
- 例外はすべて握りつぶし、標準出力にも標準エラーにも何も出さない。
- trust rule が残すフラグは `--agent`、`--effort`、`--mode`、`--model`、`--trust-all-tools`、`--trust-tools`、`-a`。落とすフラグは `--resume`、`--resume-id`、`--resume-picker`、`-r`（Task 4 で追加: Rex は起動時のコマンドラインのフラグも照合し、再開された Kiro は `--resume-id` 付きで起動している）。
- `rex config reload` は chezmoi から走らせない（実装者判断: Rex はサーバー起動時に `init.lua` を読み、再開の可否はその時点のルールで決まるので、配布だけで足りる）。

## Review Focus

- 起動オプションの値に空白や `'` がある（`--agent 'my agent'`）: `KERN_PROCARGS2` で正確な argv を読むので、そのまま一つの要素として報告される。
- argv の要素に制御文字がある（質問以外の値に改行など）: 仕様上報告できないので何も書かない。
- 戻った会話の引数に `--resume-id sess_58f8ff53` が既にある: 古い `--resume-id` を落として現在の短縮 ID を一つだけ付ける。
- フック入力の `cwd` が空か相対パス: `cwd` キーを省いて報告する。
- `kiro-cli` の祖先が tty を持たない（`??`）か見つからない: 何も書かない。

---

### Task 1: 報告の組み立て

**Files:**
- Create: `dot_agents/hooks/executable_rex-kiro.py`
- Test: `tests/test_kiro_hooks.py`（`REX_KIRO` 定数と `RexKiroReportTest` クラスを追加）

**Interfaces:**
- Consumes: `otty-kiro.py` の `resume_args(raw: str, session_id: str) -> str | None`（`chat` から始まる shell 文字列を返す。`--no-interactive` なら `None`）。
- Produces:
  - `short_session_id(session_id: str) -> str | None`
  - `resume_argv(args: list[str], session_id: str) -> list[str] | None` — `args` は `kiro-cli` の argv から先頭を除いたもの。戻り値は `["kiro-cli", "chat", ..., "--resume-id", <短縮 ID>]`。
  - `report_sequence(argv: list[str], cwd: str, pid: int, now: int, token: str) -> bytes | None` — 要素に制御文字があれば `None`。
  - `load_otty_kiro()` — 同じディレクトリの `otty-kiro.py` をモジュールとして返す。

- [ ] **Step 1: テストの準備を書く**

`tests/test_kiro_hooks.py` の定数に `REX_KIRO = REPO_ROOT / "dot_agents/hooks/executable_rex-kiro.py"` を足し、`OttyKiroTest` の後ろに次を足す。

```python
def load_rex_kiro(tmp: pathlib.Path):
    hooks = tmp / "hooks"
    hooks.mkdir(exist_ok=True)
    shutil.copy(OTTY_KIRO, hooks / "otty-kiro.py")
    shutil.copy(REX_KIRO, hooks / "rex-kiro.py")
    spec = importlib.util.spec_from_file_location("rex_kiro", hooks / "rex-kiro.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def osc7577(data: bytes) -> dict[str, str]:
    if not (data.startswith(b"\x1b]7577;") and data.endswith(b"\x1b\\")):
        raise AssertionError(f"not an OSC 7577 report: {data!r}")
    return dict(field.split("=", 1) for field in data[7:-2].decode().split(":"))
```

`import importlib.util` を先頭の import に足す。

- [ ] **Step 2: 失敗するテストを書く**

```python
class RexKiroReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.rex = load_rex_kiro(self.tmp)

    def test_short_session_id(self) -> None:
        self.assertEqual(
            self.rex.short_session_id("sess_58f8ff53-7230-4965-9939-4035385605c8"),
            "sess_58f8ff53",
        )
        self.assertEqual(self.rex.short_session_id("sess_test"), "sess_test")
        for bad in ("", "x_58f8ff53-1", "sess_", "sess_a/b", "sess_" + "a" * 124):
            with self.subTest(bad=bad):
                self.assertIsNone(self.rex.short_session_id(bad))

    def test_resume_argv_keeps_options_and_drops_question(self) -> None:
        self.assertEqual(
            self.rex.resume_argv(
                ["chat", "--trust-all-tools", "--agent", "my agent", "fix it"],
                "sess_58f8ff53-7230",
            ),
            ["kiro-cli", "chat", "--trust-all-tools", "--agent", "my agent",
             "--resume-id", "sess_58f8ff53"],
        )

    def test_resume_argv_replaces_an_earlier_resume_id(self) -> None:
        self.assertEqual(
            self.rex.resume_argv(
                ["chat", "--resume-id", "sess_old", "--trust-all-tools"],
                "sess_58f8ff53-7230",
            ),
            ["kiro-cli", "chat", "--trust-all-tools", "--resume-id", "sess_58f8ff53"],
        )

    def test_resume_argv_adds_chat_without_arguments(self) -> None:
        self.assertEqual(
            self.rex.resume_argv([], "sess_test"),
            ["kiro-cli", "chat", "--resume-id", "sess_test"],
        )

    def test_resume_argv_skips_non_interactive_and_bad_ids(self) -> None:
        self.assertIsNone(self.rex.resume_argv(["chat", "--no-interactive", "q"], "sess_test"))
        self.assertIsNone(self.rex.resume_argv(["chat"], "bad/id"))

    def test_report_sequence(self) -> None:
        argv = ["kiro-cli", "chat", "--resume-id", "sess_test"]
        out = self.rex.report_sequence(argv, "/tmp/project", 4242, 1795543200, "t" * 22)
        fields = osc7577(out)
        self.assertEqual(list(fields), ["pid", "time", "argv", "cwd", "mac"])
        self.assertEqual(fields["pid"], "4242")
        self.assertEqual(fields["time"], "1795543200")
        self.assertEqual([b64(a) for a in fields["argv"].split(",")], argv)
        self.assertEqual(b64(fields["cwd"]), "/tmp/project")
        body = out[7:-2].decode().rsplit(":mac=", 1)[0]
        self.assertEqual(
            fields["mac"], hashlib.sha256(f"{body}:{'t' * 22}".encode()).hexdigest()
        )

    def test_report_sequence_omits_relative_or_empty_cwd(self) -> None:
        for cwd in ("", "project"):
            with self.subTest(cwd=cwd):
                out = self.rex.report_sequence(["kiro-cli", "chat"], cwd, 1, 2, "t" * 22)
                self.assertNotIn("cwd", osc7577(out))

    def test_report_sequence_rejects_control_characters(self) -> None:
        self.assertIsNone(
            self.rex.report_sequence(["kiro-cli", "chat", "--agent", "a\nb"], "/tmp", 1, 2, "t" * 22)
        )
```

- [ ] **Step 3: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks.RexKiroReportTest -v`
Expected: FAIL（`FileNotFoundError` か `No such file`。`executable_rex-kiro.py` がまだない）

- [ ] **Step 4: `executable_rex-kiro.py` に 4 つの関数を書く**

モジュールの docstring に、何を報告するか、なぜ環境変数でなくプロセスから読むか（Rex は再開コマンドを zsh 関数を通さず実行するので `KIRO_OTTY_*` がない）、短縮 ID の理由（`rex.match.id` がハイフンを許さず、Kiro の `--resume-id` は前方一致で探す）を書く。`load_otty_kiro()` は `otty-kiro.py` の `load_guard_kiro()` と同じ書き方で `Path(__file__).with_name("otty-kiro.py")` を読む。`resume_argv` は `resume_args(shlex.join(args), short_id)` の結果を `shlex.split` し、先頭に `"kiro-cli"` を付ける。制御文字の判定は `otty-kiro.py` の `CONTROL` と同じ範囲（`[\x00-\x1f\x7f-\x9f]`）。base64 は標準 base64、パディング付き。

- [ ] **Step 5: 通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks.RexKiroReportTest -v`
Expected: 8 tests OK

- [ ] **Step 6: コミット**

```bash
git add dot_agents/hooks/executable_rex-kiro.py tests/test_kiro_hooks.py
git commit -m "feat(kiro): build Rex program resume reports for Kiro sessions"
```

### Task 2: kiro-cli プロセスの発見と main

**Files:**
- Modify: `dot_agents/hooks/executable_rex-kiro.py`
- Test: `tests/test_kiro_hooks.py`（`RexKiroMainTest` を追加）

**Interfaces:**
- Consumes: Task 1 の `resume_argv`、`report_sequence`。
- Produces:
  - `Process = collections.namedtuple("Process", "pid ppid tty name")` — `tty` は `ttys001` のような名前、tty がなければ `None`。`name` は実行ファイルの basename。
  - `ps_lookup(pid: int) -> Process | None` — `ps -o ppid=,tty=,comm= -p <pid>` を読む。`??` は `None`。
  - `find_kiro(pid: int, lookup) -> Process | None` — `pid` 自身から親へたどり、`name == "kiro-cli"` の最初のプロセスを返す。pid 1 に着くか 32 段で `None`。
  - `process_args(pid: int) -> list[str] | None` — `KERN_PROCARGS2` で argv を読む。
  - `write_tty(path: str, data: bytes) -> None` — `otty-kiro.py` と同じく `O_WRONLY | O_NOCTTY`。
  - `main() -> None` — 標準入力の JSON を読んで報告する。

- [ ] **Step 1: 失敗するテストを書く**

```python
class RexKiroMainTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.rex = load_rex_kiro(self.tmp)
        table = {
            30: self.rex.Process(30, 20, None, "node"),
            20: self.rex.Process(20, 10, "ttys001", "bun"),
            10: self.rex.Process(10, 5, "ttys001", "kiro-cli"),
            5: self.rex.Process(5, 1, "ttys001", "zsh"),
        }
        self.table = table
        self.written: list[tuple[str, bytes]] = []
        patches = {
            "ps_lookup": table.get,
            "process_args": lambda pid: ["kiro-cli", "chat", "--trust-all-tools"],
            "write_tty": lambda path, data: self.written.append((path, data)),
        }
        for name, value in patches.items():
            patcher = unittest.mock.patch.object(self.rex, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for patcher in (
            unittest.mock.patch.object(self.rex.os, "getppid", lambda: 30),
            unittest.mock.patch.dict(os.environ, {"OSC7577_TOKEN": "t" * 22}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, payload: dict | None = None) -> None:
        payload = payload or {"session_id": "sess_58f8ff53-7230", "cwd": "/tmp/project"}
        with unittest.mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))):
            self.rex.main()

    def test_find_kiro_walks_to_the_nearest_kiro_cli(self) -> None:
        self.assertEqual(self.rex.find_kiro(30, self.table.get).pid, 10)
        self.assertIsNone(self.rex.find_kiro(5, self.table.get))

    def test_reports_to_the_kiro_tty(self) -> None:
        self.run_main()
        [(path, data)] = self.written
        self.assertEqual(path, "/dev/ttys001")
        fields = osc7577(data)
        self.assertEqual(fields["pid"], "10")
        self.assertEqual(
            [b64(a) for a in fields["argv"].split(",")],
            ["kiro-cli", "chat", "--trust-all-tools", "--resume-id", "sess_58f8ff53"],
        )

    def test_does_nothing_without_token(self) -> None:
        with unittest.mock.patch.dict(os.environ, {}, clear=True):
            self.run_main()
        self.assertEqual(self.written, [])

    def test_does_nothing_without_kiro_or_tty(self) -> None:
        self.table[10] = self.rex.Process(10, 5, None, "kiro-cli")
        self.run_main()
        del self.table[10]
        self.run_main()
        self.assertEqual(self.written, [])

    def test_does_nothing_for_unreadable_args(self) -> None:
        with unittest.mock.patch.object(self.rex, "process_args", lambda pid: None):
            self.run_main()
        self.assertEqual(self.written, [])

```

本物の `ps` と `sysctl` を使う次の 2 つは、パッチのない `RexKiroReportTest` に足す。

```python
    @unittest.skipUnless(sys.platform == "darwin", "needs macOS")
    def test_process_args_keeps_spaces_and_quotes(self) -> None:
        argv = [sys.executable, "-c", "import time; time.sleep(30)", "a b", "c'd"]
        child = subprocess.Popen(argv)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        self.assertEqual(self.rex.process_args(child.pid), argv)

    @unittest.skipUnless(sys.platform == "darwin", "needs macOS")
    def test_ps_lookup_reads_a_child(self) -> None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        proc = self.rex.ps_lookup(child.pid)
        self.assertEqual((proc.pid, proc.ppid), (child.pid, os.getpid()))
        self.assertTrue(proc.name.lower().startswith("python"))
        self.assertIsNone(self.rex.ps_lookup(999999))
```

`import io` と `import unittest.mock` を先頭に足す。

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks.RexKiroMainTest -v`
Expected: FAIL（`AttributeError: module 'rex_kiro' has no attribute 'Process'`。`RexKiroReportTest` の 2 つも `AttributeError` で失敗する）

- [ ] **Step 3: `Process`、`ps_lookup`、`find_kiro`、`write_tty`、`main` を書く**

`main` の順序: トークン確認 → JSON 読み込み → `find_kiro(os.getppid(), ps_lookup)` → tty 確認 → `process_args(kiro.pid)` → `resume_argv(args[1:], session_id)` → `report_sequence(..., int(time.time()), token)` → `write_tty("/dev/" + tty, data)`。途中で `None` なら戻る。`__main__` では `contextlib.suppress(Exception)` で包む。`ps_lookup` は `subprocess.run(..., capture_output=True, text=True, check=False)` で、`comm` は空白を含みうるので最初の 2 フィールドで分割する（`split(None, 2)`）。

- [ ] **Step 4: `process_args` を書く**

`ctypes.CDLL(None).sysctl` を `[CTL_KERN=1, KERN_PROCARGS2=49, pid]` で 2 回呼ぶ（1 回目でサイズ、2 回目で中身）。中身の形式:

```text
int32 argc | exec_path \0 | \0 の詰め物 | argv[0] \0 | ... | argv[argc-1] \0 | env ...
```

先頭 4 バイトを native endian の `int` で読み、exec_path を飛ばし、続く `\0` を飛ばしてから `argc` 個の `\0` 区切り文字列を UTF-8 で読む。失敗やデコードエラーは `None`。macOS 以外では `None`。

- [ ] **Step 5: 通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks.RexKiroReportTest tests.test_kiro_hooks.RexKiroMainTest -v`
Expected: 15 tests OK（Report 10、Main 5）

- [ ] **Step 6: システム Python で動くテストを足す**

```python
    @unittest.skipUnless(SYSTEM_PYTHON.exists(), "needs the macOS system Python")
    def test_runs_on_the_system_python(self) -> None:
        # Without a kiro-cli ancestor the hook must exit quietly.
        result = subprocess.run(
            [str(SYSTEM_PYTHON), str(self.tmp / "hooks/rex-kiro.py")],
            input=json.dumps({"session_id": "sess_test", "cwd": "/tmp"}),
            capture_output=True, text=True, check=False,
            env={**os.environ, "OSC7577_TOKEN": "t" * 22},
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
```

さらに、システム Python で `importlib` 読み込みが通ることを確かめるため、`[str(SYSTEM_PYTHON), "-c", "import importlib.util,sys; s=importlib.util.spec_from_file_location('r', sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); print(m.process_args(__import__('os').getpid())[0])", <rex-kiro.py>]` が終了コード 0 で `python` を含む行を出すテスト `test_process_args_on_the_system_python` を足す。

- [ ] **Step 7: 通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks.RexKiroMainTest -v`
Expected: 7 tests OK

- [ ] **Step 8: コミット**

```bash
git add dot_agents/hooks/executable_rex-kiro.py tests/test_kiro_hooks.py
git commit -m "feat(kiro): report Kiro sessions to Rex from the kiro-cli process"
```

### Task 3: フック定義、Rex の設定、配布

**Files:**
- Create: `private_dot_kiro/hooks/rex-kiro.json.tmpl`
- Create: `dot_config/rex/init.lua`
- Modify: `.chezmoiignore`（Linux 側の一覧）
- Test: `tests/test_kiro_hooks.py`（`RexKiroMainTest.test_hook_file`、`ChezmoiIgnoreTest.test_linux_ignores_rex_files`）

**Interfaces:**
- Consumes: Task 2 の `rex-kiro.py`（引数なしで動く）。
- Produces: なし。

- [ ] **Step 1: 失敗するテストを書く**

```python
    def test_hook_file(self) -> None:
        hook = "/home/u/.agents/hooks/rex-kiro.py"
        self.assertEqual(
            triggers(hook_file("rex-kiro.json.tmpl")),
            [("SessionStart", hook), ("Stop", hook)],
        )
```

を `RexKiroMainTest` に、次を `ChezmoiIgnoreTest` に足す。

```python
    def test_linux_ignores_rex_files(self) -> None:
        text = CHEZMOIIGNORE.read_text()
        start = text.index("{{- else }}\n")
        linux = text[start : text.index("{{- end }}", start)].splitlines()
        for path in (".agents/hooks/rex-kiro.py", ".config/rex", ".kiro/hooks/rex-kiro.json"):
            with self.subTest(path=path):
                self.assertIn(path, linux)
```

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks.RexKiroMainTest.test_hook_file tests.test_kiro_hooks.ChezmoiIgnoreTest -v`
Expected: FAIL（`FileNotFoundError: ... rex-kiro.json.tmpl` と `AssertionError: '.agents/hooks/rex-kiro.py' not found`）

- [ ] **Step 3: フック定義を書く**

`otty-kiro.json.tmpl` と同じ形で、`name` は `rex-kiro-session-start` と `rex-kiro-stop`、`command` は `{{ .chezmoi.homeDir }}/.agents/hooks/rex-kiro.py`。

- [ ] **Step 4: `.chezmoiignore` に 3 行を足す**

Linux 側（`{{- else }}` から `{{- end }}` まで）に、既存の並びを崩さずアルファベット順で `.agents/hooks/rex-kiro.py`、`.config/rex`、`.kiro/hooks/rex-kiro.json` を入れる。

- [ ] **Step 5: 通ることを確かめる**

Run: `uv run python -m unittest tests.test_kiro_hooks -v`
Expected: すべて OK

- [ ] **Step 6: `dot_config/rex/init.lua` を書く**

内容は spec の「Rex の設定」の Lua ブロックをそのまま使い、先頭に、このルールが `rex-kiro.py` の報告を信頼するためのものであることを英語のコメントで 1〜2 行書く。

- [ ] **Step 7: Rex の設定を検証する**

Run: `"$REX_BIN_DIR/rex" config check dot_config/rex/init.lua`
Expected: エラーなしで、`kiro (init.lua:N)`、`command: kiro-cli chat --resume-id <id>`、`flags: 6 kept` が出る

- [ ] **Step 8: リポジトリ全体の検証**

Run: `git add -A && uvx pre-commit run --all-files && uv run python -m unittest discover -s tests`
Expected: フックがすべて Passed か Skipped、テストがすべて OK。フックがファイルを直したら `git add` して再実行する。

- [ ] **Step 9: コミット**

```bash
git add private_dot_kiro/hooks/rex-kiro.json.tmpl dot_config/rex/init.lua .chezmoiignore tests/test_kiro_hooks.py
git commit -m "feat(rex): resume Kiro CLI sessions after a Rex restart"
```

### Task 4: 配備と実機確認

**Files:** なし（配備のみ）

- [ ] **Step 1: 差分を確認する**

Run: `chezmoi --no-pager diff ~/.agents/hooks/rex-kiro.py ~/.kiro/hooks/rex-kiro.json ~/.config/rex/init.lua`
Expected: 2 ファイルが新規、`init.lua` は試作版からコメントと 3 フラグが増える差分

- [ ] **Step 2: 配備する**

Run: `chezmoi apply --force ~/.agents/hooks/rex-kiro.py ~/.kiro/hooks/rex-kiro.json ~/.config/rex/init.lua && "$REX_BIN_DIR/rex" config reload`
Expected: エラーなし。`--force` は試作版の `init.lua` を上書きするため（Step 1 で中身を確認済み）。

- [ ] **Step 3: 報告を確かめる**

このセッションで 1 ターン進めた後（Stop フックが動く）、Run: `"$REX_BIN_DIR/rex" block call -b "$REX_BLOCK" program_resume_records`
Expected: `"trusted":true`、`"rule":"kiro"`、`command` が `["kiro-cli","chat","--trust-all-tools","--resume-id","sess_58f8ff53"]`

- [ ] **Step 4: ユーザーに Rex の再起動を頼み、戻った後にもう一度 Step 3 を実行する**

Expected: 戻った会話でも `"trusted":true` のレコードがある（2 回目の再起動にも備えられている）

### Task 5: マージ

- [ ] **Step 1: spec と plan をアーカイブへ移す**

```bash
git mv docs/superpowers/specs/2026-11-29-rex-kiro-resume-design.md docs/superpowers/archive/specs/
git mv docs/superpowers/plans/2026-11-29-rex-kiro-resume.md docs/superpowers/archive/plans/
git commit -m "docs: archive the Rex Kiro resume spec and plan"
```

- [ ] **Step 2: push と PR の作成、squash マージはユーザーに確認してから行う**

PR タイトル: `feat(rex): resume Kiro CLI sessions after a Rex restart`
