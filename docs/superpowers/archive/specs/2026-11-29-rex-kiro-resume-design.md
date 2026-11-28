# Rex で Kiro CLI のセッションを再開する

## 目的

Rex のサーバーが再起動したとき、ペインで動いていた Kiro CLI の会話を同じオプションのまま戻す。Rex が自分で再開できるのは Claude Code だけで、Kiro はプログラム側の報告（Program Resume Protocol、OSC 7577）と Rex 側の trust rule の両方を自前で用意する必要がある。

手作りのフックと `~/.config/rex/init.lua` で試したところ、報告は `trusted: true` になり、Rex の再起動後に `kiro-cli chat --resume-id sess_58f8ff53 --trust-all-tools` が起動して同じ会話が戻った。

## 目標

- Rex のペインで起動した Kiro の会話が、Rex の再起動後に同じ会話・同じ起動オプションで戻る。
- 戻った会話がもう一度報告し、2 回目以降の再起動でも戻る。
- `--no-interactive` の実行と、起動時の質問（位置引数）は再開しない。

## 非目標

- Linux 上の Rex への対応。Otty 連携と同じく macOS だけに配る（実装者の判断）。
- Kiro 以外のプログラムの再開ルール。
- Otty 連携（`otty-kiro.py`、zsh の `kiro-cli` ラッパー）の挙動変更。

## 制約

- Rex は再開コマンドを zsh の関数を通さずに実行するので、戻った Kiro には `kiro-cli` ラッパーが付ける `KIRO_OTTY_TTY` と `KIRO_OTTY_ARGS` がない。フックはどちらにも頼れない。
- Kiro のフックには制御端末がなく、`/dev/tty` は開けない。報告はペインの tty デバイスに直接書く。
- 報告の `time` は Rex の時計と 60 秒以内でなければ無視されるので、フックが動いたその時に報告を組み立てる。
- Rex は同じ保存レコードを 1 回しか再開しない。戻ったセッションは新しく報告し直す必要がある。
- Kiro のセッション ID は `sess_<uuid>` で、`rex.match.uuid` にも `rex.match.id`（ハイフン不可）にも合わない。Kiro の `--resume-id` は前方一致で探すので、最初のハイフンまで（`sess_` と 8 桁の 16 進）を渡す。同じディレクトリで前方一致が複数あると Kiro はエラーで止まり、別の会話は開かない。
- trust rule に `flags` を書くと、載っていないフラグで起動したセッションは再開されない。
- Kiro のフックは macOS のシステム Python 3.9 で動くことがある（`from __future__ import annotations` が要る）。
- 報告の失敗が Kiro を止めてはいけない。

## 方式

検討した案は次の 3 つで、A を採る。

| 案 | 内容 | 判断 |
|---|---|---|
| A. Rex 用のフックを別に作る | `rex-kiro.py` と専用のフック定義を足し、tty と起動オプションを祖先の `kiro-cli` プロセスから `ps` で読む | 採用。新しく起動した会話でも戻った会話でも同じに動き、Otty 連携と分かれる |
| B. `otty-kiro.py` に OSC 7577 を足す | 既存フックに報告を追加する | 不採用。Otty のフックは `KIRO_OTTY_TTY` がないと何もしないので、結局プロセスから読む処理が要り、二つの端末の事情が一つのファイルに混ざる |
| C. zsh ラッパーで報告する | `kiro-cli` 関数で報告する | 不採用。Rex が関数を通さないので戻った会話で動かない |

## 設計

### フック `dot_agents/hooks/executable_rex-kiro.py`

1. `OSC7577_TOKEN` がなければ何もしない（Rex 以外の端末）。
2. 標準入力の JSON から `session_id` と `cwd` を読む。`session_id` が `sess_` で始まらない、または短縮形が `rex.match.id` に合わないなら何もしない。
3. 自分の親をたどって、実行ファイル名が `kiro-cli` の最も近い祖先を探し、その pid、tty、引数を `ps` で読む。見つからない、または tty がない（`??`）なら何もしない。
4. 引数から `kiro-cli` を除き、`otty-kiro.py` の `resume_args` と同じ規則で再開コマンドを作る。`--no-interactive` なら報告しない。`resume_args` は `otty-kiro.py` を `importlib` で読み込んで使う（`otty-kiro.py` が `japanese-guard-kiro.py` を読むのと同じ方法）。
5. `argv` を `kiro-cli chat --resume-id <短縮 ID> <残したオプション>`（Rex のルールはコマンドを先頭一致で見て、その後ろをフラグとして読むので、ID は `chat` の直後に置く）、`cwd` をフック入力の `cwd`、`pid` を `kiro-cli` の pid、`time` を現在時刻として本文を組み、`mac` を `sha256(本文 + ":" + トークン)` の 16 進で付ける。
6. `\x1b]7577;<本文>:mac=<mac>\x1b\\` を `/dev/<tty>` に書く。
7. 例外はすべて握りつぶす。

`ps` が返す引数は空白区切りで、引数の中の空白は区別できない。空白を含む値（起動時の質問など）があっても、位置引数は捨てるので結果に影響しないのが普通だが、`--agent` などの値に空白が入る場合は崩れる。この場合は報告しない、といった扱いは実装者が決める。

### フック定義 `private_dot_kiro/hooks/rex-kiro.json.tmpl`

SessionStart と Stop の両方で `rex-kiro.py` を呼ぶ。Kiro の SessionStart は最初のプロンプトで発火し、`/chat new` でも再び発火する。Stop でも報告するので、戻った会話で 1 ターン進めば最新の会話が残る。`clear` は送らない。Rex は `kiro-cli` が終わってから約 2 秒でレコードを消す。

### Rex の設定 `dot_config/rex/init.lua`

```lua
rex.set("resume.trust.kiro", {
  command = { "kiro-cli", "chat", "--resume-id", rex.match.id },
  flags = {
    ["--agent"] = { "keep", values = 1 },
    ["--effort"] = { "keep", values = 1 },
    ["--mode"] = { "keep", values = 1 },
    ["--model"] = { "keep", values = 1 },
    ["--resume"] = "drop",
    ["--resume-id"] = { "drop", values = 1 },
    ["--resume-picker"] = "drop",
    ["--trust-all-tools"] = "keep",
    ["--trust-tools"] = { "keep", values = 1 },
    ["-a"] = "keep",
    ["-r"] = "drop",
  },
})
```

Rex は報告されたコマンドだけでなく、`kiro-cli` が起動されたときのコマンドラインのフラグもルールと照らし合わせる。Rex が再開した Kiro は `--resume-id` 付きで起動しているので、会話を選ぶフラグ（`--resume-id`、`--resume`、`-r`、`--resume-picker`）は `drop` として載せる。`-a` は `--trust-all-tools` の短縮形。

`--trust-tools=` のように `=` で値を渡す形も Rex は受け付ける。反映には `rex config reload` が要る。chezmoi の適用後に自動で reload するかどうかは実装者が決める。

### 配布

`.chezmoiignore` の Linux 側に `.agents/hooks/rex-kiro.py`、`.kiro/hooks/rex-kiro.json`、`.config/rex` を足す。

## テスト

`tests/test_kiro_hooks.py` に、Otty 連携のテストと同じやり方で次を足す。

- トークンがないと何も書かない。
- 既知のトークン・pid・時刻で、`mac` と本文が仕様どおりになる。
- 起動オプションから質問を落とし、`--resume-id` を短縮 ID で付け直す。`--no-interactive` では書かない。
- `kiro-cli` の祖先が見つからないときは何も書かない。
- フック定義が SessionStart と Stop で `rex-kiro.py` を呼ぶ。
- `.chezmoiignore` の Linux 側に三つのパスがある。

実機では、Rex のペインで `rex block call -b "$REX_BLOCK" program_resume_records` が `trusted: true` を返すこと、Rex の再起動後に戻った会話でもう一度 `trusted: true` になることを確かめる。

## 実装者に任せること

- tty と引数を読む `ps` の呼び方、空白を含む値の扱い。
- `rex config reload` を chezmoi から走らせるかどうか。
- テストでのプロセス探索と tty 書き込みの差し替え方。
