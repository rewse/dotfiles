# Zed の SSH 接続先を apply で消さない

## 目的

Zed は Remote Projects のダイアログで接続するたびに、`~/.config/zed/settings.json` の `ssh_connections` へ接続先とプロジェクトを書き足す。今の chezmoi はこのファイルを丸ごと管理しているので、接続するたびに `chezmoi apply` が競合の確認で止まり、上書きすれば接続先が消える。Zed には接続先を別ファイルに分ける機能がない（zed-industries/zed の Discussion #52800、#54076 は提案のまま）。

接続先は Mac ごとにローカルで持たせ、それ以外の設定はこれまでどおりリポジトリで管理する。

## 方針

`settings.json` を chezmoi の modify スクリプトに置き換える。スクリプトはリポジトリの設定を土台にし、今のファイルにある `ssh_connections` だけを引き継いで出力する。`dot_claude/modify_settings.json.tmpl` などと同じく、ファイル全体ではなく一部をローカルに任せる作りである。

検討した案:

- modify スクリプト（採用）: 接続先が残り、ほかの設定の管理と配布も続けられる。JSONC のパースと実装・テストの手間がかかる。
- chezmoi の管理から外す: `.chezmoiignore` に 1 行足すだけで済むが、ほかの Mac への配布と変更履歴を失う。

## 設計

- 土台の設定は `.chezmoitemplates/zed-settings.json` に移す。中身は今の `dot_config/zed/private_settings.json` と同じで、コメントとキーの順番も保つ。土台には `ssh_connections` を書かない。今ある接続先（`fox.rewse.jp`）はこの Mac でしか使わないので、リポジトリには入れずこの Mac のファイルにだけ残す。
- `dot_config/zed/private_settings.json` を `dot_config/zed/modify_private_settings.json.tmpl` に置き換える。Python 3 のスクリプトで、土台の設定を `include` で埋め込む。
- スクリプトは標準入力の今のファイルを JSONC として読む。`//` と `/* */` のコメント、末尾のカンマを文字列の外だけで取り除いてから `json` で読む。
- 今のファイルに空でない `ssh_connections` があれば、土台の `{` の直後の行に `"ssh_connections": ...,` を差し込む。値は 2 スペースのインデントで書き、ファイルの 2 段目に合わせて字下げする。Zed が書く位置と書式に揃うので、接続先が変わらない限り apply しても差分が出ない。
- 今のファイルが空か存在しないとき、`ssh_connections` がないか空のときは、土台をそのまま出す。
- 今のファイルを読めないとき、または `ssh_connections` が配列でないときは、エラーを出して終了コード 1 で終える。chezmoi の apply が止まるので、接続先を黙って消すことがない（こちらの判断）。
- スクリプトは macOS のシステム Python 3.9 でも動く書き方にする。土台の設定は Python の生文字列リテラルではなく、`json.dumps` 相当で安全に埋め込める形（例: base64）で渡す（こちらの判断）。
- `AGENTS.md` の Zed の節は、パスを `.chezmoitemplates/zed-settings.json` に直し、`ssh_connections` は土台に書かず今のファイルから引き継ぐことを書き足す。

## 挙動の変化

modify スクリプトには chezmoi の「has changed since chezmoi last wrote it」の確認が出ない。そのため、Zed の画面で `ssh_connections` 以外の設定を変えると、次の apply で確認なしにリポジトリの内容へ戻る。apply の前に `chezmoi diff` で差分は見られる。これは受け入れる。

## 対象外

- `wsl_connections` など、ほかに Zed が書き足すキー。macOS と Ubuntu では使わない。
- `keymap.json`。

## テスト

`tests/test_zed_settings.py` を追加し、`execute_template` で描画したスクリプトを実行して次を確かめる。

- 今のファイルがないとき、土台をそのまま出す。
- コメントと末尾のカンマを含む今のファイルから `ssh_connections` を引き継ぎ、`{` の直後に差し込む。文字列の中の `//` は残る。
- 出力をもう一度入力すると同じ出力になる。
- 読めない入力では終了コード 1 になる。
- 土台がテンプレートとして読める JSONC で、`ssh_connections` を含まない。
