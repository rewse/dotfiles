# OpenScreen の MCP と skill を Kiro、Claude Code、Codex に入れる

## 目的

OpenScreen（ https://github.com/getopenscreen/openscreen 、MIT）は、画面収録とデモ動画編集のデスクトップアプリである。ansible-playbooks の darwin role が、両方の Mac に Homebrew cask `openscreen` で入れている。エージェントが録画、編集、書き出しを OpenScreen にさせられるように、OpenScreen の stdio MCP サーバーと公式 skill を、Kiro、Claude Code、Codex に入れる。

あわせて、chezmoi のスクリプトのうち、ほかのファイルが置かれるのを待つ必要がないのに `after` が付いているものから `after` を外し、どういうときに `after` を付けるかを `AGENTS.md` に書く。必要のない `after` があると、あとから読む人が依存関係を探して混乱するためである。

## ゴール

- OpenScreen の MCP ツール（`startRecording`、`exportVideo`、`getFrames` など）が、macOS の Kiro、Claude Code、Codex のセッションでツール一覧に直接出る。
- OpenScreen の公式 skill（`plugin/skills/` にある7つ）が、`run_install-skills.sh` の対象エージェント全部に入る。
- 今後ほかの MCP サーバーを Claude Code と Codex に登録するときも、同じスクリプトにエントリを足すだけで済む。
- `run_` スクリプトの `before` / `after` が、実際の依存関係を表すようになる。

## 非ゴール

- OpenScreen アプリ内蔵の HTTP MCP サーバー（トークン方式）は使わない。
- OpenScreen の Claude Code プラグイン、Codex プラグインは入れない。プラグインにも skill が入っているので、`npx skills` で入れたものと重複する。
- mcporter には足さない。skill はツールがエージェントのツール一覧に直接並んでいる前提で書かれているので、mcporter 経由では skill の手順どおりに動かない。
- Kiro の permissions に OpenScreen ツールの allow ルールを足さない。画面を録画できるツールなので、呼ぶたびに確認する。approve-for-me はルールのない操作を自分で判断して通してしまうので、`capability: mcp`、`match: ["openscreen/*"]`、`effect: ask` のルールを足す（PR レビューでの修正）。
- Linux（fox、hotel、alfa など）には入れない。OpenScreen は macOS にしか入っていない。

## アンチゴール

- 会社のツールや Claude Code 自身が書き換える `~/.claude.json` と `~/.codex/config.toml` を、chezmoi が丸ごと持ってはいけない。
- Claude Code や Codex が入っていないホストで、apply が失敗してはいけない。
- 登録済みのサーバーを、apply のたびに登録し直したり、書き換えたりしてはいけない。

## 制約

- OpenScreen の実行ファイルは `/Applications/Openscreen.app/Contents/MacOS/Openscreen`。stdio サーバーとして動かすには、引数 `mcp` を渡す（OpenScreen 2.1.0 以降）。
- `private_dot_kiro/private_agents/private_main.json.tmpl` の `mcpServers` は、`~/git/dotfiles-internal/.chezmoitemplates/kiro/agent-mcp-servers.json` があればその中身を、なければ `{}` を出している。OpenScreen のサーバーは、社内用のサーバーと1つの dict にまとめて出す。
- `AGENTS.md` の規則により、`~/.claude/settings.json` と `~/.codex/config.toml` は丸ごと管理しない。Claude Code のユーザースコープの MCP サーバーは `~/.claude.json` に、Codex の MCP サーバーは `~/.codex/config.toml` に入る。
- `run_install-skills.sh` は、4日以上前のコミットに固定して skill を入れる。

## やり方

### Claude Code と Codex への登録

- **A（不採用）**: `modify_` スクリプトで `~/.claude.json` と `~/.codex/config.toml` を直接書き換える。`~/.claude.json` は Claude Code が動いている間ずっと書き換える状態ファイルで、会社のツールも書き換えるため、競合と破損の危険がある。
- **B（採用）**: 各 CLI の `mcp add` で登録する。公式に案内されている方法で、ファイルの形式に依存しない。登録済みかどうかは、Codex では `codex mcp get` で調べる。Claude Code の `claude mcp get` はサーバーを起動して接続を確かめるので、apply のたびに OpenScreen が立ち上がってしまう。そのため Claude Code では、`~/.claude.json` の `.mcpServers` を jq で読んで調べる（読むだけで、ファイルは持たない）。

### スクリプトを実行するタイミング

`run_register-mcp.sh.tmpl` は、chezmoi が置くファイルに依存しないので、`run_` にする。`run_after_` にしない理由は、下の「`after` の整理」と同じである。

## 決めたこと

### Kiro

`private_main.json.tmpl` の `mcpServers` を、OpenScreen のサーバー（macOS のときだけ）と社内用のサーバーをまとめた dict にする。

```json
"openscreen": {
  "command": "/Applications/Openscreen.app/Contents/MacOS/Openscreen",
  "args": ["mcp"]
}
```

社内用のサーバーの名前が `openscreen` と重なったときは、社内用を優先する。`tests/test_kiro_agent.py` に、macOS と Linux、社内用ファイルのあるときとないときのテストを足す。

### Claude Code と Codex

新しく `run_register-mcp.sh.tmpl` を作る。中身はこうする。

- 登録するサーバーの一覧をスクリプトの中に持つ。1行に、名前、command、args を書く。OpenScreen のエントリは macOS のときだけ出力する。
- `claude` があれば、各サーバーについて `~/.claude.json` の `.mcpServers` にその名前があるかを jq で調べ、なければ `claude mcp add --scope user <name> -- <command> <args...>` を実行する。
- `codex` があれば、`codex mcp get <name>` で調べ、なければ `codex mcp add <name> -- <command> <args...>` を実行する。
- CLI がないときは何もしない。`mcp add` が失敗したら、警告を出して次のサーバーに進み、最後に失敗があれば非ゼロで終わる。
- 登録済みのサーバーの設定が一覧と違っていても、書き換えない。直すときは手で削除して、apply し直す。

テストを足して、macOS では OpenScreen が一覧に入ること、Linux では入らないこと、登録済みのサーバーには `mcp add` を呼ばないこと、CLI がないときは何もしないことを確かめる。

### skill

`run_install-skills.sh` に `install_skills getopenscreen/openscreen '*'` を足す。skill 同士が参照し合っているので、`'*'` にする。

### `after` の整理

いまの `run_` スクリプトのうち、chezmoi が置くファイルやほかのスクリプトの結果に依存しないものから、`after` を外す。

| スクリプト | 判断 | 理由 |
|---|---|---|
| `run_after_sync-git-agents-md.sh.tmpl` | `run_sync-git-agents-md.sh.tmpl` にする | ソースディレクトリの `git/AGENTS.md` を直接読むので、ほかのターゲットを待たない |
| `run_after_sync-muse-skills.sh.tmpl` | そのまま | `run_install-skills.sh` が入れた skill をリンクする |
| `run_onchange_after_build-materialize-dataless.sh.tmpl` | `run_onchange_build-materialize-dataless.sh.tmpl` にする | `.chezmoitemplates` の C ソースから直接ビルドし、出力先のディレクトリも自分で作る |
| `run_onchange_after_reload-local-cache-cleanup.sh.tmpl` | そのまま | chezmoi が置いた LaunchAgent の plist を読み込む |
| `run_before_create-external-cache-dirs.sh.tmpl` | そのまま | ほかのターゲットが置かれる前にキャッシュのディレクトリを作る |

`tests/test_materialize_dataless.py` が参照するファイル名も直す。スクリプトはデプロイされるファイルではないので、`.chezmoiremove` には足さない。

`AGENTS.md` の「Managed files」に、次の規則を足す。

- `run_before_` と `run_after_` は、スクリプトがほかのターゲットやスクリプトの前後に動く必要があるときだけ使い、その依存関係をスクリプトのコメントに書く。それ以外は `run_` にする。

## 実装する人に任せること

- `run_register-mcp.sh.tmpl` でサーバーの一覧をどう持つか（配列、ヒアドキュメントなど）。
- テストで `claude` と `codex` を偽物にする方法。既存の `tests/test_install_skills.py` のやり方に合わせる。
- 名前を変えたあとの `run_onchange_` スクリプトは、chezmoi が中身のハッシュで覚えているので、再実行されなくてもよい。
