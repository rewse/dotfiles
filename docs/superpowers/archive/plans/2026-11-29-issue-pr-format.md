# issue-pr-format スキル Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Issue と PR の本文を種類ごとの決まった見出しで書かせるスキル `issue-pr-format` を追加し、Claude と Kiro に配る。

**Architecture:** スキル本体を `dot_agents/skills/issue-pr-format/SKILL.md` に置き、既存スキルと同じく `dot_claude/skills/` と `private_dot_kiro/skills/` のシンボリックリンクテンプレートで配る。コードはなく、検証は chezmoi の配置確認と、サブエージェントにスキルあり・なしで本文を書かせる比較で行う。

**Tech Stack:** chezmoi、Markdown（スキル）

**Spec:** `docs/superpowers/archive/specs/2026-11-29-issue-pr-format-design.md`

## Global Constraints

- スキル名は `issue-pr-format`。
- スキルファイルは英語で書く（Skill files: English）。
- 散文は段落ごとに 1 行で書き、ハードラップしない。
- `description` は発動する場面を意図の種類で書き、例文を並べない（chezmoi `AGENTS.md` の Custom skills）。
- リポの `AGENTS.md` やリポ固有スキルが形式を定めていれば、そちらを優先する。security-findings スキルは変更しない。
- タイトルと本文は英語。ユーザーが言語を指定したときはその言語で書き、見出しも同じ言語にする。
- 対象は GitHub に限らない（GitLab の merge request、Jira などのチケットを含む）。
- 10 行を超えるログ、コマンド出力、差分は畳む（GitHub と GitLab は `<details>`、ほかはそのプラットフォームの記法か添付）。Steps と After merge のコマンドは畳まない。
- 必須の見出しは Summary（全種類）、PR の Tests と After merge。Tests と After merge は該当がなければ理由を添えて `None`、`Nothing`。
- 見出しの順序と必須・推奨・オプションの区分は、spec の「フォーマット」節の表を正とする。

## Review Focus

- 一つの Issue が不具合と依頼の両方の性質を持つとき（例: 不具合の報告と、別ホストでの修正作業の依頼）、どちらの型を選ぶかが決まっていないと、エージェントは見出しを混ぜる。スキルに「主な目的で一つの型を選び、もう一方の情報は該当する節に入れる」と書き、Task 1 の比較シナリオに含める。
- Dependabot など自動生成の PR 本文や、他のツールが本文を所有する Issue（security-findings の sync）は書き換えない。スキルの適用範囲から外す。
- 既存の PR や Issue の本文を編集する依頼では、全体を書き直さず該当部分だけを直す。テンプレートへの移行は頼まれたときだけ行う。
- 推奨の見出しを省いた結果、Summary が「何を」だけで「なぜ」を欠くこと。Summary には常に理由を含める旨を明記し、比較シナリオで確認する。
- ユーザーが日本語を指定したとき、見出しだけ英語で残ること。比較シナリオに日本語指定のケースを一つ入れる。

---

### Task 1: issue-pr-format スキルを追加して配る

**Files:**
- Create: `dot_agents/skills/issue-pr-format/SKILL.md`
- Create: `dot_claude/skills/symlink_issue-pr-format.tmpl`
- Create: `private_dot_kiro/skills/symlink_issue-pr-format.tmpl`

**Interfaces:**
- Consumes: なし
- Produces: `~/.agents/skills/issue-pr-format/SKILL.md`、`~/.claude/skills/issue-pr-format` と `~/.kiro/skills/issue-pr-format`（前者へのシンボリックリンク）

- [ ] **Step 1: writing-skills スキルを読む**

`~/.agents/skills/writing-skills/SKILL.md` を読み、以降のステップ（ベースライン → スキル作成 → 再テスト）をそのやり方で進める。

- [ ] **Step 2: ベースラインを取る**

スキルを置く前に、新しいサブエージェント（Kiro では `invoke_sub_agent` の `name: main`）に次の 5 シナリオで本文だけを書かせ、`mktemp -d /tmp/issue-pr-format.XXXXXX` のディレクトリに保存する。

1. 不具合 Issue: `chezmoi apply` が fox で 1Password 待ちのまま止まる。3 回に 2 回起きる。長いログ（20 行以上）付き。
2. 依頼 Issue: Corporate Mac で admin ロールを使い、CloudFormation スタックを特定コミットからデプロイしてほしい。
3. 機能要望 Issue: Kiro のフックで Otty に通知を出したい。今は手で画面を見に行っている。
4. fix PR: 1 の Issue を直す PR。マージ後に各ホストで `chezmoi apply` が要る。検証できなかったホストがある。
5. 不具合 Issue を日本語で書くよう指定されたケース（内容は 1 と同じ）。

各出力について、見出しの種類と順序、Summary に理由があるか、長いログを畳んだか、言語を記録する。

- [ ] **Step 3: `SKILL.md` を書く**

frontmatter:

```yaml
---
name: issue-pr-format
description: Use when writing or editing the title or body of a GitHub issue or pull request in any repository, including bug reports, requests for someone to carry out steps, feature requests, and fix or other pull requests.
---
```

本文の節（この順）:

1. Precedence: リポの `AGENTS.md` やリポ固有スキルが形式を定めていればそれに従う。本文を自動生成・所有するツールのもの（Dependabot の PR、security-findings sync の Issue 本文）は書き換えない。既存の本文を編集するときは該当部分だけを直す。
2. Language: spec の言語ルール。
3. Choosing a type: Issue は bug、request、feature request、PR は fix とそれ以外。複数に当てはまるときは主な目的で一つ選び、他方の情報は該当する節に入れる。PR タイトルは Conventional Commits（Pull Request Standards）。
4. Section levels: 必須・推奨・オプションの意味（spec の「フォーマット」冒頭段落）。Summary は 1〜3 文で、何をするか（何が起きているか）と、なぜかを必ず含める。
5. 型ごとのテンプレート 5 つ: spec の各表を英語に訳した「見出し / Level / When and what」の表と、見出しだけを並べたコピー用の Markdown ブロック。順序と区分は spec のとおり。
6. Writing rules: spec の「共通の書き方」のうち、Summary だけで判断できること、リンク切れに耐える文脈、10 行を超える出力の畳み方と例外。Limitations と Not verified の違いを一文で書く。

- [ ] **Step 4: シンボリックリンクテンプレートを足す**

`dot_claude/skills/symlink_issue-pr-format.tmpl` と `private_dot_kiro/skills/symlink_issue-pr-format.tmpl` に、既存の `symlink_password-policy.tmpl` と同じ形で次の 1 行を書く。

```
{{ .chezmoi.homeDir }}/.agents/skills/issue-pr-format
```

- [ ] **Step 5: 配置する**

Run: `chezmoi --no-pager diff ~/.agents/skills/issue-pr-format ~/.claude/skills/issue-pr-format ~/.kiro/skills/issue-pr-format`
Expected: 3 つの対象の追加だけが出る。

Run: `chezmoi apply ~/.agents/skills/issue-pr-format ~/.claude/skills/issue-pr-format ~/.kiro/skills/issue-pr-format && readlink ~/.claude/skills/issue-pr-format ~/.kiro/skills/issue-pr-format`
Expected: 両方が `/Users/tats/.agents/skills/issue-pr-format` を指す。

- [ ] **Step 6: スキルありで再テストする**

Step 2 と同じ 5 シナリオを、新しいサブエージェントに `~/.agents/skills/issue-pr-format/SKILL.md` を読ませてから書かせる。合格条件:

- 各出力の見出しが spec の型の順序に従い、必須の見出しがすべてある。
- Summary に理由がある。
- シナリオ 1 と 5 の長いログが `<details>` に入り、決め手の行は外にある。
- シナリオ 2 と 4 のコマンドは畳まれていない。シナリオ 4 に Not verified と After merge がある。
- シナリオ 5 は見出しも日本語。

外れた項目があれば、その原因になったスキルの文言を直して、外れたシナリオだけを再テストする。

- [ ] **Step 7: コミットする**

```bash
git add dot_agents/skills/issue-pr-format/SKILL.md dot_claude/skills/symlink_issue-pr-format.tmpl private_dot_kiro/skills/symlink_issue-pr-format.tmpl
git commit -m "feat(skills): add issue-pr-format for issue and pull request bodies"
```

### Task 1b: プラットフォームを問わない形にし、複数型の Issue を確かめる

Task 1 の後にユーザーが「あらゆるプラットフォームで使う」と要件を広げ、最終レビューが複数型シナリオの欠落を指摘したための追加タスク。

**Files:**
- Modify: `dot_agents/skills/issue-pr-format/SKILL.md`
- Modify: `/tmp/issue-pr-format.BxOPIR/scenarios.md`

**Interfaces:**
- Consumes: Task 1 の `SKILL.md`
- Produces: 同じパスの更新版

- [ ] **Step 1: RED シナリオを足す**

`scenarios.md` に次の 2 つを足す。
- Scenario 6: 同じ事実（Scenario 4 の fix）を GitLab の merge request として書く。Bitbucket や Jira 相当の折りたたみ記法がない場合の扱いも見るため、Scenario 7 として Jira のチケット（Scenario 1 の不具合、ログ付き）を書く。
- Scenario 8: fox の不具合報告と、Corporate Mac での修正作業の依頼を兼ねる Issue。

- [ ] **Step 2: 現行スキルで RED を確かめる**

新しいサブエージェントに現行の `SKILL.md` を読ませてシナリオ 6〜8 を書かせ、`red-6..8.md` に保存する。
Expected: 6 か 7 で、スキルが対象外と判断する、`<details>` を Jira にそのまま使う、`Fixes #N` を GitHub 以外でそのまま使う、のいずれかが起きる。8 は見出しが混ざるかを記録する（混ざらなければ 8 は回帰テストとして扱う）。

- [ ] **Step 3: `SKILL.md` を直す**

- description: `Use when writing or editing the title or body of an issue, ticket, pull request, or merge request on any platform (GitHub, GitLab, Bitbucket, Jira, and similar), including bug reports, requests for someone to carry out steps, feature requests, and fix or other changes.`
- Overview の後に、pull request は merge request を含むと 1 文で書く。
- Fix PR の Summary: プラットフォームの closing keyword（GitHub や GitLab の `Fixes #N` など）。
- 畳み方: GitHub と GitLab は `<details>`、それ以外はそのプラットフォームの折りたたみ記法（Jira の `{expand}` など）、なければログを添付して決め手の行だけを本文に書く。
- Precedence の Dependabot の例に Renovate を足す。

- [ ] **Step 4: GREEN を確かめる**

シナリオ 6〜8 を直した `SKILL.md` で書かせ `with-6..8.md` に保存し、シナリオ 1〜5 から 4 を回帰として再実行する。
Expected: 6 は見出しが Fix PR の型で `Fixes`/`Closes` を GitLab の書き方で使う。7 は `<details>` を使わず Jira の記法か添付にする。8 は一つの型の見出しだけを使う。4 は Task 1 と同じ合格条件を満たす。

- [ ] **Step 5: コミットする**

```bash
git add dot_agents/skills/issue-pr-format/SKILL.md
git commit -m "feat(skills): apply issue-pr-format on any issue or code review platform"
```

### Task 2: 検証して PR にする

**Files:**
- Move: `docs/superpowers/specs/2026-11-29-issue-pr-format-design.md` → `docs/superpowers/archive/specs/`
- Move: `docs/superpowers/plans/2026-11-29-issue-pr-format.md` → `docs/superpowers/archive/plans/`

**Interfaces:**
- Consumes: Task 1 のファイル
- Produces: push 済みブランチ `feat/issue-pr-format-skill` と PR

- [ ] **Step 1: リポの検証を通す**

Run: `uvx pre-commit run --all-files && uv run python -m unittest discover -s tests`
Expected: すべて Passed / OK。フックが整形したファイルがあればコミットする。

- [ ] **Step 2: spec と plan をアーカイブに移す**

`git mv` で両ファイルを archive に移し、壊れたパスやリンクだけを直してコミットする（`docs: archive the issue-pr-format spec and plan`）。

- [ ] **Step 3: push と PR 作成の許可をユーザーに求める**

許可が出たら push し、新しいスキル自身の「PR（feat）」形式で本文を書いて `gh pr create` する。タイトルは `feat(skills): add issue-pr-format for issue and pull request bodies`。マージは squash。
