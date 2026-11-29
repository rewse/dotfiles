# Rex で再開した Kiro セッションを起動直後に報告する

## 目的

Rex の再起動で Kiro CLI のセッションを再開できるのは 1 回目だけで、2 回目は再開されない。Rex の再開レコードは報告したプロセスの pid に結び付き、再開で起動した kiro-cli は新しい pid なので、もう一度報告しない限りレコードがない。`rex-kiro.py` は SessionStart と Stop フックから報告するが、`kiro-cli chat --resume-id …` で起動した Kiro はプロンプトを 1 回送るまでどちらのフックも発火しない。そのため、再開後に話しかけないまま Rex を再起動すると復元されない。

再開された kiro-cli が起動した直後に Rex へ報告し、何度再起動しても同じ会話が復元されるようにする。

## ゴールと非ゴール

- ゴール: Rex のペインで `--resume-id` 付きで起動した `kiro-cli chat` が、プロンプトを待たずに再開コマンドを報告する。
- ゴール: Rex 外や `--resume-id` なしの起動では、kiro-cli の挙動を一切変えない。
- 非ゴール: 新規セッションを起動直後に報告すること。新規セッションは最初のプロンプトまで会話がなく、再開する価値がない。最初のターンの SessionStart と Stop で今までどおり報告される。
- アンチゴール: ラッパーが kiro-cli の起動を遅らせる、終了コードや入出力を変える、失敗して kiro-cli が起動しない。

## 検討した方式

1. PATH 上に `kiro-cli` ラッパーを置き、裏で報告プロセスを立ててから本物を exec する（採用）。Rex は再開コマンドをログインシェルの PATH で解決するので、ラッパーのディレクトリを PATH の先頭に置けば確実に効く。代わりに、スクリプトや ACP を含むすべての kiro-cli 呼び出しがラッパーを通る。
2. 報告コマンドを別名のラッパー経由にし、trust ルールもそれに合わせる。Rex は報告したプロセスの実際のコマンドラインでフラグを照合するため、プログラム名が食い違って信頼されない可能性が高い。
3. コードを変えず、再開後に 1 回プロンプトを送る運用にして Kiro に報告する。確実に直らない。

利用者は 1 を選んだ。

## 設計

ラッパーは Mac の全ホスト（`youth` と `7cf34ded5d65`）に配る。本物の kiro-cli の場所はホストで違う。`youth` では `/opt/homebrew/bin/kiro-cli`（Homebrew cask へのシンボリックリンク）で、`7cf34ded5d65` では `~/.local/bin/kiro-cli` が Toolbox の `~/.toolbox/tools/kiro-cli/<version>/sandbox/kiro-cli` を指すシンボリックリンクだ。Toolbox が更新のたびに書き換える `~/.local/bin/kiro-cli` は奪えないので、ラッパーはラッパー専用のディレクトリ `~/.local/libexec/rex-kiro/kiro-cli`（ソースは `dot_local/libexec/rex-kiro/executable_kiro-cli`）に置く。

`dot_zprofile.tmpl` の末尾（Kiro の post フックと `youth` の `~/.local/bin` 前置きより後）で、darwin のときだけ `~/.local/libexec/rex-kiro` を PATH の先頭に足す。Rex は再開コマンドをログインシェルの環境で起動するので、zprofile が整えた PATH でラッパーが最初に見つかる。

ラッパーは bash で書く。本物は、PATH を前から順に見て、ラッパー自身のディレクトリを除いた最初の実行可能な `kiro-cli` とする。見つからなければエラーを出して終了コード 127 で終わる。`OSC7577_TOKEN` があり、第 1 引数が `chat` で、引数に `--resume-id` か `--resume-id=…` があるときだけ、`~/.agents/hooks/rex-kiro.py launch $$` を標準入出力を `/dev/null` にして裏で起動する。どの場合も最後に本物を `exec "$real" "$@"` する。exec なので pid は kiro-cli に引き継がれる。

`rex-kiro.py` に `launch <pid>` モードを足す。最大 10 秒、0.1 秒ごとに `process_args(pid)` を読み、argv[0] の basename が `kiro-cli` になる（ラッパーの exec が済む）のを待つ。済んだら、その argv の `--resume-id` の値をセッション ID とし、既存の `resume_argv` と `report_sequence` で報告を組み、pid の tty へ書く。cwd は自分の作業ディレクトリ（ラッパーから継承）を使う。待っても切り替わらない、tty がない、ID が不正などのときは何もしない。既存のフック経路と同じく、例外はすべて握りつぶす。

`.chezmoiignore` の非 darwin 側に `.local/libexec/rex-kiro` を加え、`rex-kiro.py` と同じく macOS だけに配る。

`dot_zshrc.tmpl` の zsh 関数 `kiro-cli()`（Otty 用。終了後に `OSC 88 clear` を送るので kiro-cli を子として待つ）はそのまま残す。関数は `command kiro-cli` で PATH を引くので、対話 zsh では「関数 → ラッパー → 本物」、Rex の再開では「ラッパー → 本物」の順に通る。ラッパーは pid を引き継ぐため exec する必要があり、終了を待つ関数とは一本化しない。

`7cf34ded5d65` の Toolbox の `sandbox/kiro-cli` が、自分では動かずに別のプロセスを子として起動するスクリプトなら、`launch` の待ち条件も既存フックの `find_kiro` も満たされない。その場合は報告しないだけで kiro-cli の起動は妨げないが、`7cf34ded5d65` での実機確認で確かめる。

## 実装者に任せること

- テストの組み方。既存の `tests/test_kiro_hooks.py` の rex-kiro テストと `tests/test_container_wrapper.py` に倣う。
- テストで本物の kiro-cli を差し替える方法（PATH に偽の kiro-cli を置くなど）。
- 実機確認は、`youth` と `7cf34ded5d65` の両方で、Rex のブロックで `kiro-cli chat --resume-id <id>` を起動し、プロンプトを送らずに `program_resume_records` に trusted なレコードが入ることで行う。
