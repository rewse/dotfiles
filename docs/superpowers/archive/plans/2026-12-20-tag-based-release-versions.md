# リリースのバージョンをタグから決める 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 5つのリポジトリのリリースをタグのプッシュだけにし、そのあと `Protect main` の管理者バイパスを `pull_request` にする。

**Architecture:** 各リポジトリに、タグを検証してバージョンをファイルに書き込む `set` スクリプトを足し、`release.yml` がビルドの前に呼ぶ。既存のリリーススクリプトは、最新の `v*` タグから次のバージョンを計算してタグだけを作る形に書き換える。リポジトリ内のバージョンは `0.0.0` にする。

**Tech Stack:** bash、GitHub Actions、hatchling(Python)、npm、Info.plist。

**Spec:** `docs/superpowers/archive/specs/2026-12-20-tag-based-release-versions-design.md`(dotfiles)

## Global Constraints

- 新しいアクションや依存を足さない。`release.yml` のファイル名、Trusted Publishing の設定、ジョブの権限分けは変えない。
- リポジトリ内のバージョンは `0.0.0`。
- タグの形は `^v[0-9]+\.[0-9]+\.[0-9]+$`。これに合わないタグは計算にも使わず、`set` スクリプトは拒否する。
- リリースのコマンド名(`make release-*`、`npm run release:*`)とスクリプトの引数(`{major|minor|patch} [--push]`)は変えない。
- 安全確認(作業ツリーがきれい、`main` 上、`origin/main` と一致、タグが手元にも origin にもない)は残す。
- 各リポジトリでの作業は、そのリポジトリの clone で `git switch -c feat/tag-based-release-versions` したブランチで行う。コミットは Conventional Commits、コメントと文書は英語。各リポジトリの AGENTS.md の検証コマンドを通す。
- プッシュ、PR 作成、ルールセットの変更は外部への書き込みなので、利用者に言葉で確認を取ってから行う。

## 共通のインターフェース

各リポジトリで同じ名前、同じ動きの2つのスクリプトを置く。シェルスクリプトのファイル名は Google Shell Style Guide に合わせてアンダースコア区切りにする。

| リポジトリ | `set` スクリプト | `bump` スクリプト |
|---|---|---|
| continuum-github | `scripts/set_version.sh`(新規) | `scripts/bump_version.sh`(書き換え) |
| enecoq-data-fetcher | `scripts/set_version.sh`(新規) | `scripts/bump_version.sh`(書き換え) |
| outlook-to-icloud-calendar | `scripts/set_version.sh`(新規) | `scripts/bump_version.sh`(`bump-version.sh` を改名して書き換え) |
| textlint-config-rewse | `scripts/set_version.sh`(新規) | `scripts/bump_version.sh`(新規) |
| textlint-rule-ja-space-around-phrase | `scripts/set_version.sh`(新規) | `scripts/bump_version.sh`(新規) |

- `set_version.sh <tag>`: 引数の数が違えば usage を出して exit 2。タグが形に合わなければ `error: invalid release tag '<tag>'` で exit 1。合えば `v` を除いた値をバージョンファイルに書き込み、書き込んだ値を読み戻してタグと一致しなければ exit 1。outlook-to-icloud-calendar だけは、テスト用に2つ目の引数で Info.plist のパスを渡せる(省略時は `Resources/Info.plist`)。
- `bump_version.sh {major|minor|patch} [--push]`: `git fetch --quiet --tags origin main` のあと、形に合う最新のタグ(`git tag --list 'v*' --sort=-v:refname` から形でふるう)から次のバージョンを計算する。タグが1つもなければ `No release tag found` で失敗する。安全確認のあと HEAD に軽量タグを作る。コミットは作らない。`--push` のときは `git push origin "refs/tags/$tag"` だけを行い、ないときはそのコマンドを表示する。

## Review Focus

- 手元に origin のタグがない clone: 古いタグから計算して既存のバージョンを作らないよう、`git fetch --tags` のあとに計算し、origin に同じタグがあれば拒否する。各リポジトリの bump のテストで「origin にだけあるタグ」を置いて確かめる。
- 形に合わないタグ(`v1.2.3-rc1`、`1.2.3`): 計算から外れること、`set` が拒否することを各テストで確かめる。
- ワークフローの再実行: 毎回新しい checkout に書き込むので結果は同じになる。`set` を2回続けて呼んでも同じ値になることをテストで確かめる。
- 仮のバージョン `0.0.0` のまま公開されること: 書き込みのあとに成果物のバージョンをタグと照らす。Python は wheel のファイル名、npm は `package.json`、outlook は `check_tag_version.sh`。
- `set` がファイルの形を壊すこと: 書き込みは該当行だけを置き換え、Python と npm はビルドやテストが通ることで確かめる。

---

### Task 1: continuum-github

**Files:**
- Create: `scripts/set_version.sh`、`tests/test_set_version.py`
- Modify: `scripts/bump_version.sh`、`tests/test_bump_version.py`、`tests/test_version.py`、`src/continuum_github/__init__.py`、`.github/workflows/release.yml`、`Makefile`(help の文言)、`AGENTS.md`(リリースの段落)

**Interfaces:** 共通のインターフェースのとおり。`set_version.sh` は `src/continuum_github/__init__.py` の `^__version__ = "…"$` の1行を書き換える。

- [ ] **Step 1: 失敗するテストを書く**
  - `tests/test_set_version.py`: `test_set_writes_the_tag_version`(`v1.2.4` で `__version__ = "1.2.4"`)、`test_set_is_repeatable`(2回呼んでも同じ)、`test_set_rejects_invalid_tags`(`1.2.4`、`v1.2`、`v1.2.4-rc1` で exit 1、ファイルは `0.0.0` のまま)、`test_set_requires_one_argument`(exit 2、`Usage`)。作業用ディレクトリにスクリプトと `__init__.py` をコピーして動かす。
  - `tests/test_bump_version.py`: 作業 repo の初期コミットに `v1.2.3` を付けて origin にプッシュし、ファイルは `0.0.0` にする。`test_bump_patch_tags_head_without_commit`(タグ `v1.2.4` が HEAD に付き、コミット数とファイルが変わらない)、`test_bump_minor_and_major_reset_lower_parts`、`test_bump_with_push_sends_only_the_tag`(origin に `v1.2.4` が増え、origin の main は変わらない)、`test_bump_uses_tags_only_on_origin`(origin にだけ `v1.3.0` があると `patch` は `v1.3.1`)、`test_bump_ignores_malformed_tags`(`v9.9.9-rc1` を無視)、`test_bump_fails_without_tags`、既存の拒否のテスト4つ(作業ツリー、別ブランチ、未プッシュ、既存タグ)と引数のテスト。拒否ではタグが増えないことを確かめる。
  - `tests/test_version.py`: `__version__` が `0.0.0` であることを確かめるテストに変える。

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run pytest -q tests/test_set_version.py tests/test_bump_version.py tests/test_version.py`
Expected: FAIL(`set_version.sh` がない、bump がコミットを作る、版が `0.7.0`)。

- [ ] **Step 3: 実装する**
  - `set_version.sh` と新しい `bump_version.sh` を書き、`__init__.py` を `0.0.0` にする。
  - `release.yml` の `Build package` の前に `Set the version from the tag` を足し、`TAG_NAME: ${{ github.ref_name }}` で `scripts/set_version.sh "$TAG_NAME"` を呼ぶ。既存の wheel 名の確認は残し、コメントを「書き込みが効いたことを確かめる」に直す。
  - `Makefile` の help を「Tag the next patch version and push the tag」などに直す。`AGENTS.md` のリリースの段落を、タグだけを作ってプッシュし、`release.yml` がバージョンを書き込む形に書き換える。

- [ ] **Step 4: テストを通す**

Run: `uv run pytest -q` と `uvx pre-commit run --all-files`(新しいファイルは先に stage する)
Expected: どちらも成功。

- [ ] **Step 5: Commit**

`feat: derive the release version from the tag`

### Task 2: enecoq-data-fetcher

**Files:**
- Create: `scripts/set_version.sh`、`tests/test_set_version.py`
- Modify: `scripts/bump_version.sh`、`tests/test_bump_version.py`、`tests/run_tests.sh`(新しいスイートを足す)、`src/enecoq_data_fetcher/__init__.py`、`.github/workflows/release.yml`、`Makefile`、`AGENTS.md`

**Interfaces:** Task 1 と同じ。対象行は `src/enecoq_data_fetcher/__init__.py` の `__version__`。

- [ ] **Step 1: 失敗するテストを書く** — Task 1 Step 1 の `set` と `bump` のテストと同じ内容。このリポジトリのテストは pytest を使わず、各ファイルの `if __name__ == "__main__":` から走らせる形に合わせる。
- [ ] **Step 2: 失敗を確かめる** — Run: `./tests/run_tests.sh`(先に `uv sync --extra test`)。Expected: 新しいテストが FAIL。
- [ ] **Step 3: 実装する** — Task 1 Step 3 と同じ。`release.yml` は `build` ジョブの `Build package` の前に書き込みを足し、そのあとに `test -f "dist/enecoq_data_fetcher-${TAG_NAME#v}-py3-none-any.whl"` の確認を足す。
- [ ] **Step 4: テストを通す** — Run: `./tests/run_tests.sh` と `uvx pre-commit run --all-files`。Expected: 成功。
- [ ] **Step 5: Commit** — `feat: derive the release version from the tag`

### Task 3: outlook-to-icloud-calendar

**Files:**
- Create: `scripts/set_version.sh`
- Rename: ハイフン区切りのスクリプト8本をアンダースコア区切りにする(`scripts/` の `build-app.sh`、`build-dmg.sh`、`bump-version.sh`、`check-signature.sh`、`check-tag-version.sh`、`ci-import-signing-identity.sh`、`create-signing-identity.sh` と `scripts/tests/make-throwaway-p12.sh`。例: `build_app.sh`)
- Modify: `scripts/bump_version.sh`、`scripts/tests/test_release_checks.sh`、`Resources/Info.plist`、`.github/workflows/release.yml`、`.github/workflows/test.yml`、`Makefile`、`AGENTS.md`、ほか改名したスクリプトを参照するファイルすべて

- [ ] **Step 0: 改名だけのコミットを作る** — `git mv` で8本を改名し、`rg -n "build-app|build-dmg|bump-version|check-signature|check-tag-version|ci-import-signing-identity|create-signing-identity|make-throwaway-p12" --glob '!docs/superpowers/archive/**' --glob '!CHANGELOG*'` が何も出さなくなるまで参照を直す。`bash scripts/tests/test_release_checks.sh` と pre-commit が通ることを確かめて、`refactor: name shell scripts with underscores` でコミットする。

**Interfaces:** `set_version.sh <tag> [<Info.plist>]` は既定で `Resources/Info.plist` の `CFBundleShortVersionString` を書き換え、書き込んだあと `check_tag_version.sh` で照らす。`check_tag_version.sh` は変えない。

- [ ] **Step 1: 失敗するテストを書く** — `test_release_checks.sh` の `expect` を使って足す。`set_version.sh v1.2.4 <plist>` で exit 0 のあと `check_tag_version.sh v1.2.4 <plist>` が exit 0、2回目も同じ、`1.2.4` と `v1.2.4-rc1` で exit 1 と `invalid release tag`、引数なしで exit 2。bump のテストは Task 1 の bump のテストと同じ観点(HEAD へのタグ、コミットなし、タグだけのプッシュ、origin だけのタグ、形に合わないタグ、タグなし、拒否)に書き換える。
- [ ] **Step 2: 失敗を確かめる** — Run: `bash scripts/tests/test_release_checks.sh`。Expected: FAIL が出て exit 1。
- [ ] **Step 3: 実装する** — 2つのスクリプトを書き、Info.plist を `0.0.0` にする。`release.yml` の `release` ジョブと `dmg` ジョブの `Check the tag against the app version` を、`scripts/set_version.sh "$TAG_NAME"` を呼ぶ `Set the version from the tag` に置き換える(照合は `set_version.sh` の中で行う)。`dmg` ジョブではビルドの前に来ることを確かめる。AGENTS.md の Releases の節を書き換える。
- [ ] **Step 4: テストを通す** — Run: `bash scripts/tests/test_release_checks.sh` と `DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files`。Expected: 成功。
- [ ] **Step 5: Commit** — `feat: derive the release version from the tag`

### Task 4: textlint-config-rewse

**Files:**
- Create: `scripts/set_version.sh`、`scripts/bump_version.sh`、`scripts/tests/test_release_scripts.sh`
- Modify: `package.json`(`version` と `release:*`)、`package-lock.json`(`version`)、`.github/workflows/release.yml`、`.github/workflows/test.yml`(テストの実行を足す)、`AGENTS.md`(Releasing の節)

**Interfaces:** `set_version.sh <tag>` は `npm version --no-git-tag-version --allow-same-version "${tag#v}"` で `package.json` と `package-lock.json` を書き換え、`node -p "require('./package.json').version"` で読み戻して照らす。`release:<type>` は `scripts/bump-version.sh <type> --push`。

- [ ] **Step 1: 失敗するテストを書く** — `test_release_scripts.sh` を outlook-to-icloud-calendar の `test_release_checks.sh` と同じ `expect` 形式で書く。`set` は作業ディレクトリに `package.json` と `package-lock.json`(`0.0.0`)を置いて、Task 3 の `set` と同じ観点を確かめる。`bump` は Task 1 の bump のテストと同じ観点。
- [ ] **Step 2: 失敗を確かめる** — Run: `bash scripts/tests/test_release_scripts.sh`。Expected: スクリプトがなく FAIL。
- [ ] **Step 3: 実装する** — 2つのスクリプトを書き、`npm version 0.0.0 --no-git-tag-version` で版を `0.0.0` にし、`release:*` を差し替える。`release.yml` の `publish` ジョブで、checkout のあと `Publish to npm` の前に `scripts/set_version.sh "$TAG_NAME"` を呼ぶ。依存のインストールは足さない。`test.yml` にテストスクリプトを走らせるステップを足す。AGENTS.md の Releasing を書き換える。
- [ ] **Step 4: テストを通す** — Run: `bash scripts/tests/test_release_scripts.sh`、`npm test`、`uvx pre-commit run --all-files`。Expected: 成功。
- [ ] **Step 5: Commit** — `feat: derive the release version from the tag`

### Task 5: textlint-rule-ja-space-around-phrase

**Files:** Task 4 と同じ構成(`AGENTS.md` は Release の節)。

**Interfaces:** Task 4 と同じ。

- [ ] **Step 1: 失敗するテストを書く** — Task 4 Step 1 と同じ。
- [ ] **Step 2: 失敗を確かめる** — Run: `bash scripts/tests/test_release_scripts.sh`。Expected: FAIL。
- [ ] **Step 3: 実装する** — Task 4 Step 3 と同じ。`release.yml` は1つのジョブなので、`Publish to npm via Trusted Publishing` の直前に書き込みを足す。
- [ ] **Step 4: テストを通す** — Run: `bash scripts/tests/test_release_scripts.sh`、`npm run build`、`npm test`、`uvx pre-commit run --all-files`。Expected: 成功。
- [ ] **Step 5: Commit** — `feat: derive the release version from the tag`

### Task 6: PR とバイパスの切り替え

- [ ] **Step 1: 利用者に5つのブランチのプッシュの確認を取り、プッシュして PR を作る**(タイトル `feat: derive the release version from the tag`、本文は `issue-pr-format` スキル)。
- [ ] **Step 2: 各 PR で Pullfrog のレビューを待ち、マージされなかったら指摘への対応案を利用者に示す**(共通ルールの Pull Request Standards)。
- [ ] **Step 3: 5つがマージされたら、利用者の確認を取ってバイパスを切り替える** — 各リポジトリの `Protect main` の `bypass_actors` の `RepositoryRole` を `pull_request` にする。
- [ ] **Step 4: 読み戻す** — Run: 5リポジトリで `gh api repos/rewse/<repo>/rulesets/<id> -q '.bypass_actors|map(.bypass_mode)' | cat`。Expected: すべて `["pull_request"]`。
- [ ] **Step 5: dotfiles の spec と plan を archive に移し、dotfiles の PR にする。**
