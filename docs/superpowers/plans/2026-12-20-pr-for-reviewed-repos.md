# 自動レビューのあるリポジトリでは1コミットでも PR にする 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 自動 PR レビューのあるリポジトリでは1コミットでも PR にするルールに変え、公開リポジトリ11個では GitHub が直接プッシュを拒否するようにする。

**Architecture:** 共通ルール、github-config スキル、project-dep-update スキルの文面を書き換え、11リポジトリの `Protect main` ルールセットで管理者ロールの `bypass_mode` を `pull_request` に変える。コードの変更はない。

**Tech Stack:** Markdown(chezmoi 管理のルールとスキル)、GitHub REST API(`gh api`)。

**Spec:** `docs/superpowers/specs/2026-12-20-pr-for-reviewed-repos-design.md`

## Global Constraints

- ルールとスキルは英語で書き、段落は改行しない(Line Wrapping)。
- コミットは Conventional Commits。`dot_*` と `.chezmoitemplates/*` は `docs:` にしない(このリポジトリの AGENTS.md)。
- ルールセットを変更する対象は次の11個に限る: actions、ansible-playbooks、cloudfront-waf、dotfiles、gnucash-import-agent、gnucash-quick-expense、mac-power-monitor-mqtt、rewse-blog、textlint-config-rewse、textlint-rule-ja-space-around-phrase、zenn-content。
- continuum-github、enecoq-data-fetcher、outlook-to-icloud-calendar のルールセットには触れない。
- ルールセットの変更は外部への書き込みなので、実行直前に利用者の確認を取る。

## Review Focus

- このブランチの PR 自体: dotfiles のバイパスを先に変えると、マージ前の修正プッシュ以外に main への直接プッシュができなくなる。Task 4 は PR を作ったあと、マージの前後どちらでもよいが、main に直接プッシュする予定の作業が他のセッションに残っていないか利用者に確認してから実行する。
- 管理者権限で main に直接プッシュする自動処理: 11リポジトリの workflow や fox 上のジョブが、利用者の PAT や SSH 鍵で main にプッシュしていると止まる。Task 4 Step 1 で確認する。
- 非公開リポジトリでの PR: Pullfrog は自動マージしないので、ルールの「Pullfrog が merge しなければ利用者に頼む」で回ることを Task 1 の文面で確かめる。
- Pullfrog の Fix CI のプッシュ: PR ブランチへのプッシュはルールセットの対象外(default branch のみ)なので影響しない。Task 4 Step 4 で `target` と `conditions` を変えていないことを確かめる。
- レビューのないリポジトリ(フォーク、`.github`): ルールの条件から外れ、直接プッシュのままになることを Task 1 の文面で確かめる。

---

### Task 1: 共通ルールを書き換える

**Files:**
- Modify: `.chezmoitemplates/rules/common-standards.md`(Pull Request Standards の2段落目)

- [ ] **Step 1: 2段落目を次の文に置き換える**

```markdown
Bring every change in through a pull request in a repository where an automated reviewer such as Pullfrog reviews pull requests, which in the user's `rewse/*` repositories means one with `.github/workflows/pullfrog.yml`, even when the change is one commit. In a repository without one, do work that takes more than one commit on a branch or worktree and bring it in through a pull request, and push a one-commit change straight to the default branch. Create the branch before writing the spec for work that has a spec or plan, and move the work to a branch before pushing when a change that started as one commit needs a second.
```

- [ ] **Step 2: Pullfrog の段落が非公開リポジトリを読み違えないか確かめる**

`In the user's rewse/* repositories on GitHub, Pullfrog merges low-risk pull requests automatically.` の段落を、`In the user's public rewse/* repositories on GitHub, Pullfrog merges low-risk pull requests automatically. Ask the user to merge a pull request only when Pullfrog has not merged it, which includes every pull request in a private repository.` に置き換える。

- [ ] **Step 3: 描画を確かめる**

Run: `chezmoi -S . --no-pager diff ~/.agents/rules/common-standards.md | cat`(worktree のソースで描画する)
Expected: Step 1 と Step 2 の差分だけが出る。

- [ ] **Step 4: Commit**

```bash
git commit -m "feat(rules): require pull requests in repositories with automated review" -- .chezmoitemplates/rules/common-standards.md
```

### Task 2: github-config スキルの Protect main を書き換える

**Files:**
- Modify: `dot_agents/skills/github-config/SKILL.md`(`### Protect main`)

- [ ] **Step 1: バイパスの箇条書きを置き換える**

`- Let only the repository admin role bypass it, always.` を `- Let only the repository admin role bypass it, and only on pull requests (bypass mode \`pull_request\`).` にする。

- [ ] **Step 2: 理由の段落を置き換える**

`The bypass keeps direct pushes of one-commit changes working, since a new commit has no check results yet.` を `Because a new commit has no check results yet, the required checks reject every direct push to the default branch, which enforces bringing every change in through a pull request; the bypass only lets the admin merge a pull request whose checks fail.` にする。`Never add the Pullfrog App ...` の文は残す。

- [ ] **Step 3: Commit**

```bash
git commit -m "feat(github-config): limit the Protect main admin bypass to pull requests" -- dot_agents/skills/github-config/SKILL.md
```

### Task 3: project-dep-update スキルを PR の手順にする

**Files:**
- Modify: `dot_agents/skills/project-dep-update/SKILL.md`

- [ ] **Step 1: 手順を書き換える**

- `## 1. git pull` に、`git pull --rebase` のあと `git switch -c chore/update-dependencies-YYYY-MM-DD`(当日の日付)を足す。
- `## 6. git push` を `## 6. Pull requests` にし、手順を次にする: (1) 各プロジェクトで `git push -u origin HEAD` し、`gh pr create --fill` で PR を作る。(2) `gh pr checks --watch` で各 PR のチェックが通るのを待つ。(3) 公開リポジトリは Pullfrog の自動マージを `gh pr view --json state | cat` で確かめ、マージされない PR と非公開の stock-price-fetcher の PR は URL を並べて利用者にマージを頼む。
- frontmatter の description の `then push the changes and verify GitHub Actions` を `then open pull requests and verify their checks` にする。

- [ ] **Step 2: Commit**

```bash
git commit -m "feat(project-dep-update): open pull requests instead of pushing to main" -- dot_agents/skills/project-dep-update/SKILL.md
```

### Task 4: 11リポジトリのバイパスを PR 経由のみにする

**Files:** なし(GitHub の設定)

- [ ] **Step 1: 管理者権限で main に直接プッシュする自動処理がないか確かめる**

11リポジトリの `.github/workflows/*.yml` を `rg -n "git push|contents: write"` で調べ、`GITHUB_TOKEN` 以外のトークンで default branch にプッシュするものを探す。fox のジョブは `~/git/ansible-playbooks` を `rg -n "git push"` で調べる。見つかったら止めて利用者に相談する。

- [ ] **Step 2: 利用者の確認を取る**

対象11リポジトリと、変更が `bypass_actors` の `bypass_mode` だけであることを示して確認を取る。

- [ ] **Step 3: 各リポジトリで変更する**

`Protect main` の ID を `gh api repos/rewse/<repo>/rulesets` で取り、`gh api repos/rewse/<repo>/rulesets/<id>` の `bypass_actors` をそのまま使って `bypass_mode` だけを `pull_request` にし、`gh api -X PUT repos/rewse/<repo>/rulesets/<id> --input -` で `bypass_actors` だけを送る。

- [ ] **Step 4: 結果を確かめる**

Run: 11リポジトリで `gh api repos/rewse/<repo>/rulesets/<id> -q '"\(.target) \(.conditions.ref_name.include) \(.bypass_actors|map("\(.actor_type)/\(.bypass_mode)"))"' | cat`
Expected: すべて `branch ["~DEFAULT_BRANCH"] ["RepositoryRole/pull_request"]`。除外した3リポジトリは `RepositoryRole/always` のまま。

### Task 5: 検証して PR にする

- [ ] **Step 1: 検証する**

Run: `uvx pre-commit run --all-files` と `uv run python -m unittest discover -s tests`
Expected: どちらも成功。hooks が整形したファイルがあればコミットする。

- [ ] **Step 2: spec と plan を archive に移す**

`docs/superpowers/specs/2026-12-20-pr-for-reviewed-repos-design.md` と本計画を `docs/superpowers/archive/` の対応する場所に `git mv` し、`docs:` でコミットする。

- [ ] **Step 3: 利用者の確認を取ってプッシュし、PR を作る**

`issue-pr-format` スキルに従って本文を書き、タイトルは `feat: require pull requests in repositories with automated review` にする。
