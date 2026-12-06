# actions.lock パイロット Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `rewse/actions`、`rewse/continuum-github`、`rewse/stock-price-fetcher` のワークフローを actions.lock に移し、Dependabot の PR のレビューと、`~/git/AGENTS.md` と `github-config` スキルの固定ルールを lockfile 前提に直す。

**Architecture:** 各リポジトリで `gh actions-lock` を実行し、ワークフローの step の `uses:` を SHA からタグにして actions.lock で固定する。再利用ワークフローの呼び出しと `action.yml` の中は SHA のまま残す。先に `rewse/actions` のレビューの指示を直してリリースし、最後に chezmoi のルールを書き換えて、パイロットの確認がすんでからマージする。

**Tech Stack:** GitHub Actions、gh-actions-lock v0.5.1（`gh actions-lock`）、zizmor v1.33.1、pre-commit 4.6.2、Dependabot、Pullfrog、`rewse/actions/dependabot-review`

**Spec:** `docs/superpowers/archive/specs/2026-12-06-actions-lock-pilot-design.md`

## Global Constraints

- ワークフローの step の `uses:` は完全なバージョンのタグ（`@vX.Y.Z`）で書き、actions.lock に載せる。actions.lock は手で編集しない
- 再利用ワークフローの呼び出し（`jobs.<id>.uses`）と `action.yml` の中の `uses:` は、完全なコミット SHA と `# vX.Y.Z` のまま残す
- `release.yml` の名前を変えない
- action のバージョンは上げず、今の SHA が指すコミットを lock する。例外は `stock-price-fetcher` で、全 action を最新に揃える。最新は公開から 96 時間以上たったリリースのうち一番新しいもので、`rewse/*` の action はそのときの最新のリリースとする
- `lint.yml` に `gh actions-lock --verify` の job を足さない。`./` のローカル action を `$/` に書き換えない（`--migrate-local-actions` を使わない）
- `git push`、PR の作成とマージ、リポジトリの設定変更の前に、オーナーに確認する。リリースのタグ（`git tag vX.Y.Z && git push origin vX.Y.Z`）はエージェントの環境から push できないので、コマンドを渡してオーナーに打ってもらう
- PR はスカッシュでマージし、タイトルを Conventional Commits の subject にする。public リポジトリでは Pullfrog が自動でマージするので、マージされなかったときだけオーナーに頼む
- 一時ファイルは `mktemp -d /tmp/actions-lock.XXXXXX` で作った実行用ディレクトリ（以下 `$RUN`）に置く
- 作業前に各リポジトリで `git switch main && git pull` する

## Review Focus

- `gh actions-lock` が再利用ワークフローの呼び出しや `action.yml` を書き換える: Task 2〜4 の「SHA が残る行の確認」と `git diff --stat -- '*action.yml'` が空であることで確かめる
- 書き換えたタグが、元の SHA と違うコミットを指す（同じコミットに `v7` と `v7.0.1` が付いているときなど）: Task 2〜4 で `check_lock_matches_pins.py` が元の SHA と `# vX.Y.Z` と lock の `ref` と `commit` を突き合わせる
- lockfile に載らないワークフローが残る: 各 Task の `gh actions-lock --verify` と、lock の `workflows` に `.github/workflows/*.yml` がすべてあることの確認
- `rewse/actions` の `test.yml` の `./setup-safe-chain` と `./trufflehog` で `local-action` エラーが出る: Task 2 Step 4 で、出たらフラグで回避せずに止めて報告する
- private リポジトリで lockfile が実行時に効いていない: Task 5 で、実行ログに lock したコミットが出ることを確かめる

---

### Task 1: Dependabot の PR のレビューに actions.lock の読み方を足す（rewse/actions）

**Files:**
- Modify: `~/git/actions/pullfrog/review-instructions.md`
- Modify: `~/git/actions/dependabot-review/agent/prompt.md`

**Interfaces:**
- Produces: `rewse/actions` の新しいリリース `v2.1.0`（Task 4 が `dependabot-review` をこれに上げる）。Pullfrog の review の指示の更新

- [ ] **Step 1: ブランチを切る**

Run: `cd ~/git/actions && git switch main && git pull && git switch -c feat/review-actions-lock`

- [ ] **Step 2: `pullfrog/review-instructions.md` を直す**

「Dependabot changes only version references.」で始まる項目の文頭を「Apart from `.github/workflows/actions.lock`, Dependabot changes only version references.」に変え、その直後に次の項目を足す。

```markdown
- In `.github/workflows/actions.lock`, changed `ref` and `commit` values on the entries of the updated actions, and entries added, removed, or changed for the actions they use, are part of the update. A changed `owner_id` or `repo_id` on any entry means the repository behind that name is no longer the one that was locked; treat it as a supply chain warning sign and do not approve.
```

- [ ] **Step 3: `dependabot-review/agent/prompt.md` を直す**

「Dependabot changes only version references, so ...」の段落の直前に次の段落を足し、その段落の文頭を「Apart from that lockfile, Dependabot changes only version references, so ...」に変える。

```markdown
A pull request that updates GitHub Actions in a repository with `.github/workflows/actions.lock` also regenerates that lockfile. Changed `ref` and `commit` values on the entries of the updated actions, and entries added, removed, or changed for the actions they use, are part of the update. A changed `owner_id` or `repo_id` on any entry means the repository behind that name is no longer the one that was locked; rate the risk high.
```

- [ ] **Step 4: 検証する**

Run: `uvx pre-commit run --all-files && for t in tests/test_*.sh; do "$t" || exit 1; done`
Expected: すべて Passed、テストはすべて成功

- [ ] **Step 5: コミットする**

```bash
git add pullfrog/review-instructions.md dependabot-review/agent/prompt.md
git commit -m "feat: teach Dependabot reviews to read actions.lock changes"
```

- [ ] **Step 6: オーナーに確認してから push し、PR を作る**

Run: `git push -u origin feat/review-actions-lock && gh pr create --fill --title "feat: teach Dependabot reviews to read actions.lock changes" | cat`
Expected: PR の URL。CI が通り、Pullfrog がマージする

- [ ] **Step 7: マージ後、リリースのタグをオーナーに打ってもらう**

オーナーに渡すコマンド: `cd ~/git/actions && git switch main && git pull && git tag v2.1.0 && git push origin v2.1.0`
Run（打った後）: `gh release view v2.1.0 -R rewse/actions --json tagName,publishedAt | cat`
Expected: `v2.1.0` のリリースがある

- [ ] **Step 8: Pullfrog の指示を全リポジトリに反映する**

Run: `cd ~/git/actions && pullfrog/configure.sh`
Expected: エラーなく終わる。Pullfrog CLI の認証で失敗したら、同じコマンドをオーナーに渡す

---

### Task 2: rewse/actions のワークフローを lock する

**Files:**
- Create: `~/git/actions/.github/workflows/actions.lock`
- Modify: `~/git/actions/.github/workflows/*.yml`（step の `uses:` だけ）
- Create（コミットしない）: `$RUN/check_lock_matches_pins.py`

**Interfaces:**
- Produces: `$RUN/check_lock_matches_pins.py`（Task 3、4 でも使う）
  - `python check_lock_matches_pins.py <pins.txt> <actions.lock>`
  - `pins.txt` は 1 行に `<owner/repo[/path]> <40 桁の SHA> <vX.Y.Z>`
  - `pins.txt` の各行について、lock の `dependencies` に `<action>@<vX.Y.Z>` のエントリがあり、`ref` が `vX.Y.Z`、`commit` が SHA（`sha1-` の接頭辞は外して比べる）であることを確かめる
  - すべて合えば `OK <行数> pins` を出して 0 で終わる。合わない行は 1 行ずつ出して 1 で終わる

- [ ] **Step 1: gh-actions-lock を入れる**

Run: `gh extension install github/gh-actions-lock --pin v0.5.1 && gh actions-lock --version`
Expected: `0.5.1` を含む出力

- [ ] **Step 2: 実行用ディレクトリを作り、`check_lock_matches_pins.py` を書く**

`RUN=$(mktemp -d /tmp/actions-lock.XXXXXX)` を作り、上の Interfaces のとおりに書く。YAML は `uvx --with pyyaml python` で読む。

- [ ] **Step 3: ブランチを切り、今の SHA 固定を記録する**

Run: `cd ~/git/actions && git switch main && git pull && git switch -c ci/actions-lock && rg --no-filename -o -r '$1 $2 $3' '^\s+(?:- )?uses: ([^@\s]+)@([0-9a-f]{40})\s+# (v\S+)' .github/workflows | rg -v '/\.github/workflows/' | sort -u > "$RUN/actions-pins.txt" && wc -l "$RUN/actions-pins.txt"`
Expected: 1 以上の行数。再利用ワークフローの呼び出しは含まない

- [ ] **Step 4: lock する**

Run: `gh actions-lock`
Expected: `.github/workflows/actions.lock` ができ、step の `uses:` がタグに変わる。`local-action` エラーが出たら、`--migrate-local-actions` も `--ignore-local-actions` も付けずに止めて報告する

- [ ] **Step 5: lock が元の SHA と同じコミットを指すことを確かめる**

Run: `uvx --with pyyaml python "$RUN/check_lock_matches_pins.py" "$RUN/actions-pins.txt" .github/workflows/actions.lock`
Expected: `OK <行数> pins`

- [ ] **Step 6: SHA が残る行と、変わってはいけないファイルを確かめる**

Run: `rg -n '@[0-9a-f]{40}' .github/workflows; git diff --stat -- '*action.yml' README.md`
Expected: `rg` は何も出さない（このリポジトリのワークフローには再利用ワークフローの呼び出しがない）。`git diff --stat` も空

- [ ] **Step 7: lock の `workflows` がすべてのワークフローを含むことを確かめる**

Run: `gh actions-lock --verify && rg -c "^\s+'\.github/workflows/" .github/workflows/actions.lock`
Expected: `--verify` が 0 で終わる。数が 7（`gitleaks.yml`、`lint.yml`、`pullfrog.yml`、`release.yml`、`test.yml`、`trufflehog-auto-tag.yml`、`trufflehog.yml`）

- [ ] **Step 8: lint とテストを通す**

Run: `git add .github/workflows && GH_TOKEN=$(gh auth token) uvx pre-commit run --all-files && for t in tests/test_*.sh; do "$t" || exit 1; done`
Expected: zizmor を含めすべて Passed。zizmor が unpinned-uses を出したら、lock に載っていないワークフローがあるので Step 4 からやり直す

- [ ] **Step 9: コミットし、オーナーに確認してから push と PR**

```bash
git commit -m "ci: lock workflow actions with actions.lock"
git push -u origin ci/actions-lock
gh pr create --fill --title "ci: lock workflow actions with actions.lock" | cat
```
Expected: PR の CI（`pre-commit` と `test.yml` の各 job）が通る

---

### Task 3: continuum-github のワークフローを lock する

**Files:**
- Create: `~/git/continuum-github/.github/workflows/actions.lock`
- Modify: `~/git/continuum-github/.github/workflows/*.yml`（step の `uses:` だけ）

**Interfaces:**
- Consumes: Task 2 の `$RUN/check_lock_matches_pins.py`

- [ ] **Step 1: ブランチを切り、今の SHA 固定を記録する**

Task 2 Step 3 と同じコマンドを `~/git/continuum-github` で実行し、出力先を `"$RUN/continuum-pins.txt"` にする。
Expected: 1 以上の行数。`google/osv-scanner-action/.github/workflows/...` は含まない

- [ ] **Step 2: lock する**

Run: `gh actions-lock`
Expected: `.github/workflows/actions.lock` ができる。エラーが出たら止めて報告する

- [ ] **Step 3: lock が元の SHA と同じコミットを指すことを確かめる**

Run: `uvx --with pyyaml python "$RUN/check_lock_matches_pins.py" "$RUN/continuum-pins.txt" .github/workflows/actions.lock`
Expected: `OK <行数> pins`

- [ ] **Step 4: SHA が残る行と、変わってはいけないファイルを確かめる**

Run: `rg -n '@[0-9a-f]{40}' .github/workflows; git diff --stat -- report/action.yml sync/action.yml`
Expected: `rg` は `dependency-scan.yml` の `osv-scanner-reusable.yml` と `osv-scanner-reusable-pr.yml` の 2 行だけを出し、どちらも `# v2.7.1` が付いている。`git diff --stat` は空

- [ ] **Step 5: lock の `workflows` を確かめる**

Run: `gh actions-lock --verify && rg -c "^\s+'\.github/workflows/" .github/workflows/actions.lock`
Expected: `--verify` が 0 で終わる。数が 7（`dependency-scan.yml`、`gitleaks.yml`、`lint.yml`、`pullfrog.yml`、`release.yml`、`test.yml`、`trufflehog.yml`）

- [ ] **Step 6: lint とテストを通す**

Run: `git add .github/workflows && uv run pytest -q && GH_TOKEN=$(gh auth token) uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files`
Expected: テストと hooks がすべて通る

- [ ] **Step 7: コミットし、オーナーに確認してから push と PR**

Task 2 Step 9 と同じコミットメッセージと PR のタイトルを使う。
Expected: PR の CI が通る。`release.yml` は走らない

---

### Task 4: stock-price-fetcher を揃えてから lock する

**Files:**
- Modify: `~/git/stock-price-fetcher/.github/workflows/*.yml`
- Modify: `~/git/stock-price-fetcher/.pre-commit-config.yaml`（zizmor の `rev:`）
- Create: `~/git/stock-price-fetcher/.github/workflows/actions.lock`

**Interfaces:**
- Consumes: Task 1 の `rewse/actions` `v2.1.0`、Task 2 の `$RUN/check_lock_matches_pins.py`

このリポジトリの Dependabot Updates は 2026-09-27 から毎週 cancelled で終わっている。job のラベルが `["dependabot"]` で、self-hosted runner を待ったまま取り消されている。他のリポジトリの Dependabot は `ubuntu-latest` で動いている。リポジトリの設定の「Dependabot on self-hosted runners」が有効になっていることが原因とみられる。

- [ ] **Step 1: Dependabot の runner の設定をオーナーに直してもらう**

オーナーへの依頼: rewse/stock-price-fetcher の Settings > Advanced Security > Dependabot で「Dependabot on self-hosted runners」を無効にし、Insights > Dependency graph > Dependabot で github-actions の「Check for updates」を実行する。
Run（実行後）: `id=$(gh run list -R rewse/stock-price-fetcher -L 1 --workflow "Dependabot Updates" --json databaseId -q '.[0].databaseId') && gh api repos/rewse/stock-price-fetcher/actions/runs/$id/jobs -q '.jobs[] | "\(.labels) \(.conclusion)"' | cat`
Expected: `["ubuntu-latest"] success`。開いた Dependabot の PR があれば、`dependabot-review` のマージを待ってから次に進む

- [ ] **Step 2: ブランチを切り、揃える先のバージョンを決める**

Run: `cd ~/git/stock-price-fetcher && git switch main && git pull && git switch -c ci/actions-lock`
ワークフローと `.pre-commit-config.yaml` の zizmor の action ごとに、`gh release list -R <owner/repo> -L 10 --json tagName,publishedAt,isPrerelease | cat` から、prerelease でなく公開から 96 時間以上たった一番新しいタグを選ぶ。`rewse/actions` は `v2.1.0` 以降の最新、zizmor は `v1.33.1` 以降で同じ条件の最新にする。選んだ表を `$RUN/stock-versions.txt` に書く。

- [ ] **Step 3: 選んだバージョンに SHA と `# vX.Y.Z` で揃える**

各タグのコミットは `gh api repos/<owner>/<repo>/commits/<tag> -q .sha` で引く。ワークフローの全 `uses:`（OSV-Scanner の再利用ワークフローを含む）と zizmor の `rev:`（`# frozen: vX.Y.Z`）を書き換える。
Run: `rg --hidden --no-heading -o '(uses|rev): \S+\s+# (frozen: )?v\S+' .github/workflows .pre-commit-config.yaml | sort | cat`
Expected: 同じ action が 1 つのバージョンだけで現れ、`$RUN/stock-versions.txt` と一致する

- [ ] **Step 4: 揃えた状態で lint とテストを通し、コミットする**

Run: `uv run --extra test pytest && GH_TOKEN=$(gh auth token) uvx pre-commit run --all-files`
Expected: すべて通る
```bash
git add .github/workflows .pre-commit-config.yaml
git commit -m "fix(ci): align GitHub Actions and zizmor with their latest releases"
```

- [ ] **Step 5: 今の SHA 固定を記録し、lock する**

Task 2 Step 3 の記録のコマンドを出力先 `"$RUN/stock-pins.txt"` で実行してから、`gh actions-lock` を実行する。
Expected: `.github/workflows/actions.lock` ができる。エラーが出たら止めて報告する

- [ ] **Step 6: lock を確かめる**

Run: `uvx --with pyyaml python "$RUN/check_lock_matches_pins.py" "$RUN/stock-pins.txt" .github/workflows/actions.lock && rg -n '@[0-9a-f]{40}' .github/workflows; gh actions-lock --verify && rg -c "^\s+'\.github/workflows/" .github/workflows/actions.lock`
Expected: `OK <行数> pins`。SHA が残るのは `dependency-scan.yml` の OSV-Scanner の 2 行だけ。`--verify` が 0 で終わり、数が 7（`dependabot-review.yml`、`dependency-scan.yml`、`gitleaks.yml`、`lint.yml`、`pullfrog.yml`、`test.yml`、`trufflehog.yml`）

- [ ] **Step 7: lint とテストを通し、コミットし、オーナーに確認してから push と PR**

Run: `git add .github/workflows && uv run --extra test pytest && GH_TOKEN=$(gh auth token) uvx pre-commit run --all-files`
Expected: すべて通る
```bash
git commit -m "ci: lock workflow actions with actions.lock"
git push -u origin ci/actions-lock
gh pr create --fill --title "ci: lock workflow actions with actions.lock" | cat
```
Expected: PR の CI が通る。private なので Pullfrog は自動マージしない。マージはオーナーに頼む

---

### Task 5: マージ後に main で確かめる

**Interfaces:**
- Consumes: Task 2〜4 のマージ

- [ ] **Step 1: main のワークフローが動くことを確かめる**

3 リポジトリそれぞれで実行する。
Run: `gh run list -R rewse/<repo> -b main -L 10 --json workflowName,conclusion,event | cat`
Expected: マージ後の push で走ったワークフローがすべて success。`gitleaks.yml` と `trufflehog.yml` は `gh workflow run <file> -R rewse/<repo>` で手動実行して success を確かめる

- [ ] **Step 2: 実行時に lock が効いていることを確かめる**

`stock-price-fetcher` と `rewse/actions` の main の実行から 1 つずつ選ぶ。
Run: `gh run view <run-id> -R rewse/<repo> --log | rg -i -m5 'lock|Download action repository' | cat`
Expected: action が actions.lock の `commit` の SHA で取得されている。lock が使われた形跡がなければ止めて報告する

- [ ] **Step 3: 失敗したリポジトリは revert する**

Step 1 か Step 2 で失敗したら、そのリポジトリの lock の PR を `gh pr revert` で戻し、原因をオーナーに報告する。
Expected: revert の PR がマージされ、main が SHA 固定に戻る

- [ ] **Step 4: 次の Dependabot の github-actions 更新を観察する**

各リポジトリで次の github-actions の PR が出たら確かめる。
Run: `gh pr view <number> -R rewse/<repo> --json files,reviews,state | cat`
Expected: `files` に `.github/workflows/actions.lock` がある。public では Pullfrog が、`stock-price-fetcher` では `dependabot-review` が承認してマージする。止まったら理由をオーナーに報告する

---

### Task 6: chezmoi のルールとスキルを書き換え、マージする

**Files:**
- Modify: `~/git/chezmoi/git/AGENTS.md:17`
- Modify: `~/git/chezmoi/dot_agents/skills/github-config/SKILL.md`（`### Every workflow` の固定の項目と、`dependency-scan.yml` に触れる 2 か所の「lockfile」）
- Move: spec と plan を `docs/superpowers/archive/specs/` と `docs/superpowers/archive/plans/` へ

**Interfaces:**
- Consumes: Task 5 Step 1、2 の成功

- [ ] **Step 1: `git/AGENTS.md` の 17 行目の最初の文を書き換える**

`pin every \`uses:\`, including reusable workflows, to a full commit SHA followed by \`# vX.Y.Z\`` の部分を次に替え、`permissions` と `release.yml` の部分は残す。

```markdown
Even when an edit seems too small to need the skill, pin each workflow step's `uses:` in a repository with `.github/workflows/actions.lock` to a full version tag (`@vX.Y.Z`) and rerun `gh actions-lock` after adding or removing one, and pin reusable workflow calls, every `uses:` inside an `action.yml`, and every `uses:` in a repository without that lockfile to a full commit SHA followed by `# vX.Y.Z`; set top-level workflow `permissions` to `contents: read` ...
```

- [ ] **Step 2: `github-config` の固定の項目を 2 つに替える**

`Pin every \`uses:\`, including reusable workflows, ...` の項目を次の 2 項目に替える。

```markdown
- In a repository with `.github/workflows/actions.lock`, write each workflow step's `uses:` with a full version tag (`@vX.Y.Z`). `gh actions-lock` pins each tag, and the actions it uses in turn, to a commit in the lockfile; rerun it after adding or removing a `uses:`, and never edit the lockfile by hand. Dependabot updates the lockfile together with the tag.
- Pin reusable workflow calls (`jobs.<id>.uses`) and every `uses:` inside an `action.yml` to a full commit SHA followed by `# vX.Y.Z` in every repository, because the lockfile covers neither, and pin every `uses:` this way in a repository without the lockfile. Never reference a branch or a partial tag such as `v4`.
```

- [ ] **Step 3: `github-config` の「lockfile」を言い換える**

`every repository with a lockfile has \`dependency-scan.yml\`` と `\`dependency-scan.yml\`, in every repository with a lockfile,` の「a lockfile」を「a package lockfile (`uv.lock` or `package-lock.json`)」に替える。
Run: `rg -n 'lockfile' dot_agents/skills/github-config/SKILL.md git/AGENTS.md`
Expected: 「lockfile」が actions.lock を指すのか、パッケージの lockfile を指すのかが、どの行でも読み分けられる

- [ ] **Step 4: 検証してコミットする**

Run: `cd ~/git/chezmoi && uvx pre-commit run --all-files && uv run python -m unittest discover -s tests`
Expected: すべて通る
```bash
git add git/AGENTS.md dot_agents/skills/github-config/SKILL.md
git commit -m "feat: pin workflow actions with actions.lock where a repository has one"
```

- [ ] **Step 5: spec と plan をアーカイブに移してコミットする**

```bash
git mv docs/superpowers/specs/2026-12-06-actions-lock-pilot-design.md docs/superpowers/archive/specs/
git mv docs/superpowers/plans/2026-12-06-actions-lock-pilot.md docs/superpowers/archive/plans/
git commit -m "docs: archive actions.lock pilot spec and plan"
```

- [ ] **Step 6: オーナーに確認してから push と PR を作り、マージ後に apply する**

```bash
git push -u origin ci/actions-lock
gh pr create --fill --title "feat: pin workflow actions with actions.lock where a repository has one" | cat
```
マージ後に実行する: `git switch main && git pull && chezmoi apply ~/git/AGENTS.md ~/.agents/skills/github-config/SKILL.md && rg -n 'actions.lock' ~/git/AGENTS.md`
Expected: 新しい文面が `~/git/AGENTS.md` に出る

- [ ] **Step 7: TickTick のタスクを更新する**

パイロットの結果をタスク「Migrate GitHub Actions pinning to actions.lock」の本文に追記し、残りのリポジトリの移行は別に進めることを書く。完了にするかはオーナーに確認する。
