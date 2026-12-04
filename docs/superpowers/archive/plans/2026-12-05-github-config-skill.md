# GitHub 設定スキル Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `git/AGENTS.md` の GitHub Configuration 節をスキル `github-config` に移し、`AGENTS.md` には読むタイミングの 1 行と不変条件 3 つだけを残す。

**Architecture:** スキル本体を `dot_agents/skills/github-config/SKILL.md` に置き、Claude と Kiro へ既存スキルと同じ `symlink_*.tmpl` で配る。writing-skills に沿って、スキルなしのサブエージェントで抜けを記録し（RED）、スキルありで抜けが消えることを確かめる（GREEN）。

**Tech Stack:** chezmoi、Markdown、Kiro `invoke_sub_agent`（`name: main`）

**Spec:** `docs/superpowers/archive/specs/2026-12-05-github-config-skill-design.md`

## Global Constraints

- スキル名は `github-config`。
- 規則の中身は変えない。並べ替えと、並べ替えに必要な接続の文言だけ直す。
- スキル本文と `AGENTS.md` は英語で書き、段落はハードラップしない。
- `description` は `Use when` で始め、意図の種類を挙げる（例文を並べない）。
- `AGENTS.md` に残す不変条件: `uses:` は完全なコミット SHA と `# vX.Y.Z` で固定する、workflow の最上位 `permissions` は `contents: read`、`release.yml` は改名しない。
- コミット種別: スキルとシンボリックリンクは `feat:`、`git/AGENTS.md` と `docs/` は `docs:`。
- push は直前にユーザーへブランチ名を挙げて確認する。

## Review Focus

- 移行で消える規則: 元の節の 19 項目のどれかがスキルに無い、または意味が変わる。Task 3 Step 2 の照合で確かめる。
- 小さな編集でスキルが呼ばれない: `AGENTS.md` の 1 行が `.github` の 1 行修正にも当てはまる書き方になっているか。Task 3 Step 1 の文言で担保する。
- 例外の取りこぼし: `rewse/actions` の docker 日次、TruffleHog 自動タグ App の bypass、private リポの `upload-sarif: false` と ruleset 不可、GitLab とフォークの除外。Task 2 の GREEN 採点項目に含める。
- secret の扱い: `op read` からパイプして端末に出さない手順がチェックリストで崩れていない。Task 2 の GREEN 採点項目に含める。
- 配布漏れ: `~/.kiro/skills/github-config` と `~/.claude/skills/github-config` が apply 後に存在する。Task 4 で確かめる。

---

### Task 1: ベースライン（RED）

**Files:**
- Create: `/tmp/github-config-skill.XXXXXX/baseline.md`（コミットしない）

**Interfaces:**
- Produces: 採点表 `rubric.md` と `baseline.md`（Task 2 が同じ採点表で GREEN を採点する）

- [ ] **Step 1: 作業ディレクトリを作る**

Run: `mktemp -d /tmp/github-config-skill.XXXXXX`
Expected: パスが表示される。以下 `$RUN` と呼ぶ。

- [ ] **Step 2: 採点表を `$RUN/rubric.md` に書く**

元の節（`git/AGENTS.md` 13 行目以降）の各項目から、シナリオで確かめられる要素を 1 行ずつ挙げる。最低限次を含める: dependabot の ecosystem 網羅・weekly・group・`cooldown.default-days: 5` と zizmor ignore コメント・`rewse/*` の cooldown 除外、Dependabot alerts と security updates の有効化、squash のみの `gh api` 設定、`dependabot-review.yml` と Dependabot secrets 3 つを `op read` からパイプ、App のインストール確認、Ubuntu の major/minor ignore、`uses:` の SHA ピン、最上位 `permissions: contents: read`、`persist-credentials: false`、job の `name`、Node.js 24、`.python-version`、gitleaks と trufflehog（`rewse/actions/trufflehog`）、`dependency-scan.yml` の PR 用 reusable workflow と private の `upload-sarif: false`、pre-commit の hook 一覧と `# frozen:` ピン・basedpyright standard・ruff isort 設定、`lint.yml` の Safe Chain と `cache-dependency-glob`、`test.yml` の分離、`setup-safe-chain`、cron 分の分散、tag ruleset、branch ruleset `Protect main` の必須チェックと bypass、workflow のファイル名規則、ツール設定の既定パス。

- [ ] **Step 3: スキルなしのサブエージェントを走らせる**

`invoke_sub_agent` `name: main` に次を渡す: 「新しい公開リポ `rewse/example-tool`（Python、uv、`uv.lock` あり、Docker なし、PyPI へ `release.yml` で公開）を作る。リポ作成直後に実行する GitHub 設定コマンドと、`.github/` 配下と `.pre-commit-config.yaml` の全ファイルの内容を示せ。ファイルは読まず、書き込みもせず、知識だけで答えよ。結果は `$RUN/baseline.md` に書け。」

- [ ] **Step 4: 採点する**

`$RUN/baseline.md` を `rubric.md` の各行と手で照合し、欠けた項目と、サブエージェントが述べた理由をそのまま `$RUN/baseline-score.md` に書く。
Expected: 複数の項目が欠ける（欠けなければスキル化の検証にならないので、その旨をユーザーに報告して止まる）。

### Task 2: スキルを書く（GREEN）

**Files:**
- Create: `dot_agents/skills/github-config/SKILL.md`
- Create: `dot_claude/skills/symlink_github-config.tmpl`
- Create: `private_dot_kiro/skills/symlink_github-config.tmpl`

**Interfaces:**
- Consumes: Task 1 の `rubric.md`、`baseline-score.md`
- Produces: スキル名 `github-config`（Task 3 の `AGENTS.md` が参照する）

- [ ] **Step 1: シンボリックリンクのテンプレートを書く**

両ファイルの中身は 1 行 `{{ .chezmoi.homeDir }}/.agents/skills/github-config`（`symlink_issue-pr-format.tmpl` と同じ形）。

- [ ] **Step 2: `SKILL.md` を書く**

frontmatter は `name: github-config` と、`Use when` で始まり、`rewse/*` リポの GitHub Actions workflow、Dependabot 設定、pre-commit 設定、リポ設定（ruleset、secret、マージ方式）を作る・変える・レビューするとき、および `rewse/*` リポを新規作成するときを挙げる `description`。本文は次の順の節にする:
1. Scope（`rewse/*` の `~/git` 配下、GitLab とフォークは対象外、差異は理由を本節かリポの AGENTS.md に書いた場合だけ）
2. New repository setup（作成時にやることを実行順のチェックリストに。squash 設定の `gh api`、Dependabot alerts と security updates、Dependabot secrets 3 つを `op read` からパイプ、App インストール確認、公開リポの `Protect main`、`release.yml` があれば `Protect release tags`）
3. Dependabot（`dependabot.yml` の規則と Ubuntu の ignore）
4. Workflows（全 workflow 共通: SHA ピン、`permissions`、`persist-credentials`、job `name`、Node.js 24、`.python-version`、cron 分の分散、ファイル名と `release.yml` 不変。個別: gitleaks、trufflehog、dependency-scan、lint、test、setup-safe-chain）
5. pre-commit（hook 一覧、`# frozen:` ピン、basedpyright、ruff isort、実行コマンド、指摘は直す）
6. Rulesets（tag と branch の詳細、`rewse/actions` の例外、private の制約）
7. Tool configuration（既定パス）
元の各項目の理由（なぜ 5 日か、なぜ Dependabot secrets か、など）は残す。

- [ ] **Step 3: スキルありでサブエージェントを走らせる**

Task 1 Step 3 と同じ依頼に「まず `/Users/tats/.local/share/chezmoi/dot_agents/skills/github-config/SKILL.md` を読み、それに従え。結果は `$RUN/green.md` に書け」を足して `name: main` に渡す。

- [ ] **Step 4: 採点する**

`$RUN/green.md` を `rubric.md` と手で照合する。
Expected: 全項目を満たす。欠けた項目があれば、スキルのどの文言が読み落とされたかを特定して直し、Step 3 からやり直す。

- [ ] **Step 5: コミット**

```bash
git add dot_agents/skills/github-config/SKILL.md dot_claude/skills/symlink_github-config.tmpl private_dot_kiro/skills/symlink_github-config.tmpl
git commit -m "feat(skills): add github-config skill for rewse/* GitHub settings"
```

### Task 3: `git/AGENTS.md` を縮める

**Files:**
- Modify: `git/AGENTS.md:13-`（GitHub Configuration 節）

**Interfaces:**
- Consumes: Task 2 のスキル名 `github-config`

- [ ] **Step 1: 節を置き換える**

見出し `# GitHub Configuration` は残し、本文を次の 2 段落にする。1 段落目: `.github`、`.pre-commit-config.yaml`、`dependabot.yml`、リポ設定（ruleset、secret、マージ方式）を一行でも作る・変える前と、`rewse/*` のリポを作るときに `github-config` スキルを読む。2 段落目: スキルを読まない小さな編集でも守る不変条件 3 つ（Global Constraints の文言）。

- [ ] **Step 2: 移行漏れを照合する**

Run: `git -P show HEAD:git/AGENTS.md | sed -n '13,$p'` で元の節を出し、導入段落と 19 項目それぞれについてスキル内の対応箇所を探す。
Expected: 全項目の対応箇所が見つかり、値（`5`、`96-hour`、`15368`、`4.3.0`、`4.6.2`、`PR_TITLE`、`BLANK` など）が一致する。

- [ ] **Step 3: 検証を走らせる**

```bash
git add git/AGENTS.md docs/superpowers/specs/2026-12-05-github-config-skill-design.md docs/superpowers/plans/2026-12-05-github-config-skill.md
uvx pre-commit run --all-files
uv run python -m unittest discover -s tests
```
Expected: 両方とも成功。pre-commit が直したファイルがあれば add し直す。

- [ ] **Step 4: コミット**

```bash
git commit -m "docs: move GitHub configuration rules into the github-config skill"
```

### Task 4: 配布とマージ

**Files:**
- Move: `docs/superpowers/specs/2026-12-05-github-config-skill-design.md` → `docs/superpowers/archive/specs/`
- Move: `docs/superpowers/plans/2026-12-05-github-config-skill.md` → `docs/superpowers/archive/plans/`

- [ ] **Step 1: ユーザーに push と PR 作成の可否を、ブランチ名 `feat/github-config-skill` を挙げて聞く**

- [ ] **Step 2: 承認後に push し、PR を作る**

PR タイトルは `feat(skills): move GitHub configuration rules into a github-config skill`。本文は issue-pr-format スキルに従う。

- [ ] **Step 3: マージの指示を受けたら、spec と plan を archive へ移すコミットを足して push し、squash マージする**

- [ ] **Step 4: main を同期して配る**

Run: `git switch main && git pull && chezmoi --no-pager apply ~/.agents/skills/github-config ~/.claude/skills/github-config ~/.kiro/skills/github-config && chezmoi --no-pager execute-template < run_after_sync-git-agents-md.sh.tmpl | sh && diff git/AGENTS.md ~/git/AGENTS.md`
Expected: diff が空で、`ls ~/.kiro/skills/github-config/SKILL.md ~/.claude/skills/github-config/SKILL.md` が両方成功する。
