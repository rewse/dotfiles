# Rex 内の superpowers サブエージェントを rex-subagents に強制する

## 目的

Rex の中では superpowers のスキルが頼むサブエージェントを `rex-subagents` の `dispatch` スクリプトで Rex タブに起動するルールがあるが、エージェントがハーネスのサブエージェントツールを使ってしまうことが多い。Claude Code、Codex、Kiro CLI のすべてで、PreToolUse hook がその呼び出しを止め、`rex-subagents` へ誘導する。

## ゴールと非ゴール

- ゴール: `REX_BLOCK` があり、superpowers スキルのうちサブエージェントを起動する部分(後述)をそのセッションで読んでいたら、ハーネスの汎用サブエージェントツールの呼び出しを止め、`~/.agents/skills/rex-subagents/SKILL.md` を読んで `dispatch` で起動するよう伝える。
- ゴール: 3 つの CLI で同じ条件と同じメッセージにする。
- 非ゴール: 呼び出しが superpowers に頼まれたものかを個別に見分けること。hook からは分からないので、スキルを読んだ後のセッションでは調査用のサブエージェントも止め、それも `rex-subagents` で起動する。
- アンチゴール: `dispatch` で起動したサブエージェントの中で止めること。`dispatch` はサブエージェントに `REX_BLOCK` を渡さないので、この条件で除外できる。
- アンチゴール: 対象スキルを読む前の調査用サブエージェントまで止めること。

## 検討した案

止める範囲:

- Rex 内では例外なく止める: 抜け道はないが、ちょっとした調査も毎回タブとコールドスタートになり、Kiro の `subagent_semantic_reviewer` のような専用ツールも使えなくなる。
- 対象スキルを読んだセッションの残りで止める: 無視されるのは superpowers の流れの中なので、そこを確実に止め、ふだんの調査は軽いまま残せる。**これを採用した。**

作り方:

- superpowers-gates に組み込む: スキルを読んだかどうかの検出、セッションごとの状態ディレクトリ、`SUPERPOWERS_GATES=off`、plutil での JSON の読み取り、テスト基盤を共有できる。gates の役割は「書く前にスキルを読ませる」から少し広がる。**これを採用した。** 同じ「スキルを読んだ」記録で判断するので、1 か所にまとめた方がずれない。
- 独立した hook スクリプトにする: 役割は分かれるが、スキルを読んだかどうかの検出と状態の保存を二重に持ち、片方だけ直したときにずれる。

## 変更内容

1. `dot_agents/hooks/superpowers-gates/core.sh`
   - ブロックを始めるきっかけは、サブエージェントを起動する部分を読んだこと(利用者の判断)。brainstorming は `SKILL.md` をほぼ毎回最初に読むので、`SKILL.md` を読んだ時点で始めると、ふだんの調査用サブエージェントまでほぼ止まってしまう。きっかけになるファイルは次のとおり。
     - dispatching-parallel-agents と subagent-driven-development: `SKILL.md`。起動の手順そのものなので。
     - brainstorming: `builder-check-prompt.md`。
     - executing-plans と requesting-code-review: `requesting-code-review/code-reviewer.md`。
     - writing-skills: `references/testing-skills-with-subagents.md`。
   - スキルを読んだ印を付ける既存の処理(`sg_note_skill_read`)は、書き込みを 1 回許すと消える `read-<skill>` を置いている。それとは別に、きっかけのファイルを読んだら、消えない印(例: `dispatch-skill`)を状態ディレクトリに置く。この印は、ファイルを実際に読んだときと、スキル名での明示的な呼び出しで付ける。明示的な呼び出しとは、Claude Code の `/subagent-driven-development`、Codex の `$subagent-driven-development` のような形のこと。プロンプトの文中にスキル名が出てきただけでは付けない(設計者の判断)。消えない印はセッションの残りをずっとブロックするので、ただの言及では付けないことにした。明示的な呼び出しで印を付けるのは、`SKILL.md` がきっかけになる 2 つのスキルだけ。ほかのスキルはテンプレートを読んだときに付く。
   - テンプレートを読まずに起動された場合は見逃す。起動用のプロンプトを書くにはテンプレートを読むはずなので、この穴は受け入れる。
   - 新しい関数(例: `sg_check_subagent <state-dir>`)は、`REX_BLOCK` が空でなく、消えない印があれば、ブロックのメッセージを出して 2 を返す。それ以外は 0 を返す。
   - メッセージ(英語): Rex の中では superpowers のサブエージェントを Rex タブで動かすので、`~/.agents/skills/rex-subagents/SKILL.md` を読み、その `dispatch` スクリプトで起動するよう伝える。
2. 各入口で PreToolUse のサブエージェントツールを処理する。
   - `executable_claude`: `Agent`(古い名前の `Task` も)。
   - `executable_codex`: `spawn_agent`。
   - `executable_kiro`: `invoke_sub_agent` と `use_subagent`。`subagent_semantic_reviewer` のような `subagent_*` 専用ツールは止めない(利用者の判断)。superpowers のテンプレートで起動するものではないし、`dispatch` でも代わりを動かせないので。
3. 各 CLI の hook 登録で PreToolUse の matcher にこれらを足す。
   - Claude Code は `dot_claude/modify_settings.json.tmpl`。
   - Codex は `dot_codex/modify_private_hooks.json.tmpl`。
   - Kiro は `private_dot_kiro/hooks/superpowers-gates.json.tmpl`。
   - Claude Code と Codex のテンプレートは、hook のコマンド文字列があるかどうかだけを見て、登録済みかを判断している。既存エントリの matcher を広げるだけだと、すでに登録済みのファイルには反映されない。そのため、新しいコマンド引数(例: `pre-subagent`)を使ってエントリを分ける。どのテンプレートも、一度適用したら二度目は何も変えない(冪等)ように保つ。
4. Kiro では、スキルを `load_resource`(`skill::<name>`)で読み込んだときにも PostToolUse hook が動くかを確かめる。動くなら post-tool-use の matcher と入口に足し、id の `skill::<name>` を読んだ印として扱う。動かなければ、今までどおり `read_file` と prompt だけで検出する。
5. `.chezmoitemplates/rules/common-standards.md` の Subagents in Rex を書き換える。superpowers のスキルがサブエージェントを起動し始めた後のセッションでは、調査用も含めて、ハーネスの汎用サブエージェントツールで起動するものはすべて `rex-subagents` で起動する。
6. `tests/test_superpowers_gates.py` に、3 つの CLI それぞれについて次のテストを足す。登録テンプレートのテストも更新する。
   - きっかけのファイルを読んだ後で、`REX_BLOCK` があれば止める。
   - `REX_BLOCK` がなければ通す。
   - きっかけのファイルを読む前なら通す。brainstorming の `SKILL.md` だけを読んだ状態もここに含む。
   - プロンプトの文中にスキル名が出ただけなら通す。
   - Kiro では `subagent_*` ツールを通す。
   - `SUPERPOWERS_GATES=off` なら通す。
   - 一度止めても印が消えない。

## 制約

- hook は最小限の PATH で動くので、既存の gates と同じく外部コマンドは絶対パスで呼ぶ。
- Codex の PreToolUse は `spawn_agent` にも効き、止められる(Codex の hooks ドキュメントの Tool coverage)。
- Codex の hook にも `REX_BLOCK` が届くと判断した(設計者の判断)。Codex に登録済みの `rex-naming.sh codex` が `REX_BLOCK` を見て動いているので。
- このホストには Codex と Claude Code が入っていないので、両者は単体テストでの確認だけになる。

## 実装者に任せること

- 消えない印のファイル名、関数名、メッセージの言い回し。
- matcher の書き方(既存のエントリを広げるか、エントリを分けるか)。
