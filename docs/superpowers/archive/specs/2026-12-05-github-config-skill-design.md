# GitHub 設定のスキル化

## 目的

`git/AGENTS.md`（`~/git/AGENTS.md` に配られる）の GitHub Configuration 節は全体の約 8 割を占め、`~/git` 配下のどのリポで作業しても毎回読み込まれる。中身の大半は `.github`、`.pre-commit-config.yaml`、リポ作成時の GitHub 設定を触るときにしか使わない参照資料なので、スキル `github-config` に移して常時ロードの分量を減らす。chezmoi の `AGENTS.md` もタスク固有の参照資料にはスキルを優先するよう定めている。

## ゴールと非ゴール

- ゴール: GitHub Configuration 節の規則を、意味を変えずにスキル `github-config` へ移す。
- ゴール: `.github` や pre-commit 設定を小さく触るだけの作業でも、スキルを読むか、最低限の不変条件を守れるようにする。
- 非ゴール: 規則の中身の見直しや追加。
- 非ゴール: 他リポの `AGENTS.md`（`cloudfront-waf`、`security-findings`）の参照先の書き換え。これらは `~/git/AGENTS.md` を指しており、そこからスキルへの参照をたどれるので壊れない。
- アンチゴール: スキルが読まれず、SHA ピン留めや `permissions` が抜けた workflow が書かれること。

## 方式

| 案 | 内容 | トレードオフ |
|---|---|---|
| A. 全部をスキルへ | 節を丸ごと移し、`AGENTS.md` には何も残さない | 常時ロードが最小。小さな編集でスキルが呼ばれないと規則が抜ける |
| B. スキル + 参照と不変条件を `AGENTS.md` に残す | 節をスキルへ移し、`AGENTS.md` にはスキルを読む条件の 1 行と、どの編集でも守る不変条件だけを残す | 数行の常時ロードが残る。呼ばれ漏れても致命的な規則は守られる |
| C. 現状維持 | 移さない | 呼ばれ漏れはない。毎回の読み込みが重いまま |

ユーザーは B を選んだ（スキル化に賛成し、名前を `github-config` に決めた）。

## 決めたこと

- スキル名は `github-config`（ユーザーが決めた）。
- `git/AGENTS.md` の GitHub Configuration 節は次だけにする（Kiro の判断、レビューで変えてよい）。
  - `.github`、`.pre-commit-config.yaml`、`dependabot.yml`、リポ設定（ruleset、secret、マージ方式）を作る・変える前と、`rewse/*` のリポを作るときに `github-config` スキルを読む。
  - 不変条件: `uses:` は完全なコミット SHA と `# vX.Y.Z` で固定する。workflow の最上位 `permissions` は `contents: read` にする。`release.yml` は改名しない。

## 実装者に任せること

- スキルは `dot_agents/skills/github-config/SKILL.md` に置き、`dot_claude/skills/symlink_github-config.tmpl` と `private_dot_kiro/skills/symlink_github-config.tmpl` を足す。
- `description` は「Use when」で始め、`rewse/*` リポの GitHub Actions workflow、Dependabot、pre-commit、リポ設定を作る・変える・レビューする場面と、新規リポ作成を意図の種類で挙げる。
- 本文は、適用範囲、新規リポ作成時の手順（実行順のチェックリスト）、ファイルごとの規則（`dependabot.yml`、workflow 共通、個別 workflow、`.pre-commit-config.yaml`）、ruleset の順に並べ替える。文言は元の規則を保ち、並べ替えに必要な分だけ直す。
- 検証は writing-skills に沿い、スキルなしのサブエージェントに「新しい `rewse/*` リポに CI と Dependabot を整える」作業を設計させて抜けを記録し（RED）、スキルを与えて同じ作業で抜けが消えることを確かめる（GREEN）。
- `uvx pre-commit run --all-files` と `uv run python -m unittest discover -s tests` を通す。
