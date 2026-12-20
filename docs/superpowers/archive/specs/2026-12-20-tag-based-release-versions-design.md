# リリースのバージョンをタグから決める

## 目的

continuum-github、enecoq-data-fetcher、outlook-to-icloud-calendar、textlint-config-rewse、textlint-rule-ja-space-around-phrase は、リリースのたびにバージョン更新のコミットを main に直接プッシュする。このため `Protect main` の管理者バイパスを `always` のまま残している(`docs/superpowers/archive/specs/2026-12-20-pr-for-reviewed-repos-design.md`)。リリースをタグのプッシュだけにして main へのコミットをなくし、5つのリポジトリでもバイパスを `pull_request` にする。

## ゴールと非ゴール

- ゴール: 5つのリポジトリのリリースが、`vX.Y.Z` タグのプッシュだけで今までと同じ成果物(PyPI、npm、GitHub Release の wheel や dmg)を出す。
- ゴール: 全部の移行がマージされたあと、5つのリポジトリの `Protect main` の管理者バイパスを `pull_request` にする。
- 非ゴール: 手元のビルドやソースからの実行で正しいバージョンを表示すること。手元では仮のバージョンが出てよい。
- 非ゴール: リリースノート(git-cliff)の仕組みを変えること。
- アンチゴール: 新しいビルド依存を足すこと。

## 検討した案

- 案1(採用): 5つとも、リポジトリ内のバージョンを仮の値にし、`release.yml` がビルドの前にタグの値を書き込む。新しい依存がなく、5つが同じ仕組みになる。
- 案2: Python の2つだけ hatch-vcs で git のタグから読み、npm と Swift は案1にする。手元でも本物に近いバージョンが出るが、ビルド依存(hatch-vcs、setuptools-scm)が増え、クールダウンとハッシュ固定の対象が増え、checkout に全履歴が要り、仕組みが2種類になる。

## 共通の設計

- リポジトリ内のバージョンは `0.0.0` にする(設計者の判断)。対象は Python の `__init__.py` の `__version__`、npm の `package.json` と `package-lock.json` の `version`、outlook-to-icloud-calendar の Info.plist の `CFBundleShortVersionString`。
- `release.yml` は、タグが `^v[0-9]+\.[0-9]+\.[0-9]+$` に合うことを確かめてから、ビルドの前にタグの値を書き込む。Python は `__init__.py` の1行を書き換え、npm は `npm version --no-git-tag-version`、outlook-to-icloud-calendar は Info.plist を書き換える。書き込んだあとに、成果物のバージョンがタグと一致することを今までどおり確かめる。
- リリースのコマンド名は変えない(`make release-patch` などと `npm run release:patch` など)。中身は、最新の `v*` タグから次のバージョンを計算し、手元の HEAD が origin の main と一致することを確かめて、タグだけを作ってプッシュする。今のスクリプトの安全確認(作業ツリーがきれい、main 上、origin と同期、タグが未使用)は残す。npm の2つは、Python と同じ形のスクリプトを足して呼ぶ(設計者の判断)。
- 既存のスクリプトのテストは、新しい動き(タグからの計算、コミットを作らない、タグだけをプッシュする)を確かめる形に書き換える。
- 各リポジトリの AGENTS.md のリリースの節を、新しい手順に合わせて書き換える。

## 進め方

- リポジトリごとに1つの PR にし、Pullfrog のレビューを通す。
- 移行した各リポジトリで、次のリリースは利用者が頼んだときに行う。移行の確認は、手元でのスクリプトのテストと、`release.yml` の書き込み部分を手元で再現したテストで行う。
- 5つの PR が全部マージされたら、利用者の確認を取ってから、5つのリポジトリの `Protect main` の管理者バイパスを `pull_request` に変え、読み戻して確かめる。

## 制約

- 公開リポジトリなので、デプロイの詳細はコミットや PR に書かない。
- `release.yml` のファイル名と、PyPI と npm の Trusted Publishing の設定は変えない。
- 新しいアクションや依存を足さない。

## 実装者に任せること

- 各リポジトリでの書き込みの細かいコマンド(`sed`、`perl`、`plutil` など、そのリポジトリがもう使っているもの)。
- テストの具体的な形。
