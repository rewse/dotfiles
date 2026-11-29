# Issue と PR の本文フォーマット

## 目的

エージェントが書く PR と Issue の本文は、リポや作業ごとに見出しがばらばらになっている（`## Summary` 型、見出しなしの段落、`## Changes` 型、本文なしが混在する）。種類ごとに汎用的なテンプレートを決め、どのリポでも同じ形で書かせる。squash コミットの本文は空（`~/git/AGENTS.md`）なので、変更の理由が残る場所は PR 本文だけであり、そこを確実に埋めることも狙う。

## ゴールと非ゴール

- ゴール: PR 2 種類（fix、それ以外）と Issue 3 種類（不具合、依頼、機能要望）の見出しと必須・推奨・オプションの区分を決め、エージェントが本文を書くときに従う。
- ゴール: GitHub に限らず、GitLab の merge request や Jira などのチケットを含め、どのプラットフォームでも同じ型を使う。
- ゴール: リポの `AGENTS.md` やリポ固有スキル（例: security-findings の PR 形式とコメント形式）が形式を定めていれば、そちらを優先する。
- 非ゴール: GitHub の Web 画面で手書きするときのテンプレート（`.github/pull_request_template.md`、`ISSUE_TEMPLATE/`）。
- 非ゴール: 既存の PR や Issue の書き直し。
- アンチゴール: 見出しを機械的に埋めた結果、Summary の言い直しや空疎な節が並ぶこと。

## 方式

検討した案は次の三つ。ユーザーは A を選んだ。

| 案 | 内容 | トレードオフ |
|---|---|---|
| A. スキルのみ | `dot_agents/skills/<name>/SKILL.md` にテンプレートと書き方を置き、Claude と Kiro にシンボリックリンクで配る | 置き場所が一つで内容がずれない。Web 画面では出ない |
| B. スキル + 各リポの `.github` | 約 15 リポに PR と Issue のテンプレートを置く | Web 画面でも出る。ファイルが増え、エージェントは `--body` で渡すため使われない |
| C. スキル + `rewse/.github` | アカウント既定のテンプレートを公開リポ一つに置く | Web 画面でも出る。スキルと二重管理になり、公開リポを新設する |

最近の PR と Issue はほぼエージェントが書いているため、エージェントが確実に読む場所一つに置く A を採る。Web で手書きする機会が増えたら C を足す。

ルール（`common-standards.md`）ではなくスキルにするのは、PR と Issue を書く場面でしか使わない参照資料であり、chezmoi の `AGENTS.md` もタスク固有の参照資料にはスキルを優先するよう定めているためである。

## フォーマット

見出しは三段階に分ける。必須の見出し（全種類の Summary、PR の Tests と After merge）は常に書く。Tests と After merge は該当がなければ理由を添えて `None`、`Nothing` と書く。見出しがないと「何もない」のか「書き忘れた」のかを読み手が区別できないためである。推奨の見出しは原則として書くが、Summary の言い直しにしかならないときは省いてよい（例: 変更が一つだけの PR の Changes）。オプションの見出しは条件に当てはまるときだけ書く。各型は世の中のまとめ（Google の [Writing good CL descriptions](https://google.github.io/eng-practices/review/developer/cl-descriptions.html)、Jira などのバグ報告テンプレート、ITIL の変更依頼）と、security-findings スキルの既存 PR 形式に合わせている。

### Issue（不具合）

| 見出し | 区分 | 条件・中身 |
|---|---|---|
| Summary | 必須 | 何が起きていて、なぜ問題か（1〜3 文） |
| Expected | 推奨 | 本来どうなるべきか、その根拠 |
| Actual | 推奨 | 実際にどうなったか。短い説明と決め手になるエラー行を書き、長いログは畳む |
| Frequency | オプション | 毎回、N 回に 1 回、特定条件でのみ、などがわかるとき |
| Impact | 推奨 | 誰が何に困るか、その程度 |
| Workaround | オプション | 修正まで使える回避策があるとき |
| Environment | オプション | 特定のホスト、OS、バージョンでだけ起きるとき |
| Steps to reproduce | オプション | 操作で再現できるとき |

前半（Summary から Workaround）は優先度を決めるための情報、後半（Environment と Steps to reproduce）は直す人が手を動かすときの情報である。

### Issue（依頼）

デプロイ、権限付与、別ホストでの手作業など、誰かに作業してもらう Issue。

| 見出し | 区分 | 条件・中身 |
|---|---|---|
| Summary | 必須 | 誰に何をしてほしいか |
| Why | 推奨 | なぜ必要か、何がこの依頼の完了を待っているか |
| Prerequisites | オプション | 作業するホスト、ロール、アカウントとリージョン、ブランチ@コミットの指定があるとき |
| Steps | 推奨 | 実行順に並べた、コピーして使えるコマンド |
| Done when | 推奨 | 完了をどう確かめるか |
| Rollback | オプション | 失敗したときに戻す手順があるとき |

### Issue（機能要望）

あとで自分が設計するためのメモを含む。

| 見出し | 区分 | 条件・中身 |
|---|---|---|
| Summary | 必須 | 何をしたいか |
| Why | 推奨 | 今なにに困っているか、できると何が良くなるか |
| Workaround | オプション | この機能がない今使える回避策があるとき。その回避策がなぜ十分でないかも書く |
| Out of scope | オプション | 範囲を誤解されそうなとき。解決策より先に範囲を示す |
| Proposal | オプション | 実現方法のあてがあるとき |
| Alternatives | オプション | 検討して外した案があるとき |

### PR（fix）

| 見出し | 区分 | 条件・中身 |
|---|---|---|
| Summary | 必須 | 何を直すか、なぜか。Issue があれば、そのプラットフォームの閉じるキーワード（GitHub や GitLab の `Fixes #N` など） |
| Expected / Actual / Frequency / Impact | 推奨 | 不具合 Issue と同じ順。Issue があれば 1 行ずつの要約でよく、Frequency はわかるときだけ |
| Changes | 推奨 | 変更ごとに 1 行。何を変え、なぜそれで直るか |
| Limitations | オプション | この修正で直らない部分やアプローチの弱点があるとき |
| Tests | 必須 | 追加・変更したテスト、ローカル検証、実環境での確認 |
| Not verified | オプション | Tests で確認できなかったことと、それが誤っていた場合に起きること |
| After merge | 必須 | 実行順に並べた、コピーして使えるコマンド。なければ `Nothing` |

### PR（feat、refactor、docs、依存更新など）

| 見出し | 区分 | 条件・中身 |
|---|---|---|
| Summary | 必須 | 何をするか、なぜか |
| Why | オプション | 理由が Summary の 1 文に収まらないとき、またはアプローチの選定理由を残すとき |
| Changes | 推奨 | fix と同じ |
| Limitations | オプション | fix と同じ |
| Tests | 必須 | fix と同じ |
| Not verified | オプション | fix と同じ |
| After merge | 必須 | fix と同じ |

### 共通の書き方

- タイトルと本文は英語で書く。ユーザーが言語を指定したときはその言語で書き、見出しも同じ言語にする。
- Summary だけで、一覧や通知から判断できるようにする。
- リンク先が将来見られなくなっても本文だけで理解できるだけの文脈を書く。
- 10 行を超えるログ、コマンド出力、差分は畳む。GitHub や GitLab では `<details><summary>…</summary>` を使い、折りたたみ記法のないプラットフォームではその記法（Jira の `{expand}` など）を使うか、ログを添付して本文には決め手の行だけを書く。折りたたみの見出しには中身を一言で書く。判断に要る短い説明と決め手の行は畳まずに外へ出す。Steps と After merge のコマンドは、実行する人が見落とさないよう行数にかかわらず畳まない。
- Limitations を Changes の直後、Not verified を Tests の直後に置くのは、それぞれ直前の節を読みながら評価する情報だから。
- Limitations と Not verified を分けるのは、読む人の行動が違うため（前者は受け入れるか判断し、後者は確かめに行く）。
- 不具合 Issue に Why を置かないのは、Impact が「なぜ問題か」を担うため。fix 以外の PR で Why をオプションにするのは、Summary に理由を必ず書くため。

## 実装者に任せること

以下は Kiro の判断として決めたもので、計画で変えてよい。

- スキルは `dot_agents/skills/issue-pr-format/SKILL.md` に置き、`dot_claude/skills/` と `private_dot_kiro/skills/` にシンボリックリンクを足す（スキル名 `issue-pr-format` はユーザーが決めた）。
- `description` は PR や Issue の本文・タイトルを書く、作る、直す場面を意図の種類で列挙する。
- PR タイトルは既存ルールどおり Conventional Commits にする旨をスキルから参照する。
- security-findings スキルの形式は変更しない。
