# actions.lock への移行（パイロット）

## 目的

`rewse/*` のワークフローは、`uses:` をすべて完全なコミット SHA と `# vX.Y.Z` で固定している。この方法では、使う action がさらに内部で使う action（推移的な依存）は固定できず、ワークフローも SHA だらけで読みにくい。GitHub の workflow dependency lockfile（`.github/workflows/actions.lock`、`gh actions-lock` で生成）は推移的な依存までコミットを固定し、ワークフロー側は `@v7.0.1` のようなタグで書ける。

全リポジトリに広げる前に、性質の違う 3 リポジトリで移行し、ルールとスキルを lockfile 前提に書き換える。開始条件だった zizmor の lockfile 対応（v1.32.0 以降、impostor-commit と ref-confusion は v1.33.0 以降）と、gh-actions-lock の impostor-commit 対策（#186 は v0.3.0、#300 は v0.5.0）は、どちらもリリース済みである。

## ゴール

- 次の 3 リポジトリで、`.github/workflows/` のワークフローを actions.lock に載せる
  - `rewse/actions`: action を公開する側。composite action と、`./` で参照するローカル action がある
  - `rewse/continuum-github`: public。npm と Python があり、`dependency-scan.yml`（再利用ワークフローの呼び出し）と `release.yml` がある。composite action（`report/`、`sync/`）も公開している
  - `rewse/stock-price-fetcher`: private。Dependabot の PR を `dependabot-review` がマージする
- `~/git/AGENTS.md`（chezmoi の `git/AGENTS.md`）と `github-config` スキルの固定ルールを、lockfile 前提の形に書き換える
- Dependabot の PR をレビューする Pullfrog（`rewse/actions` の `pullfrog/review-instructions.md`）と `dependabot-review`（`dependabot-review/agent/prompt.md`）に、actions.lock の差分の読み方を教える
- 移行後も CI が通り、Dependabot の github-actions 更新が actions.lock を含めてマージまで進む

## 非ゴール

- 残りの `rewse/*` リポジトリの移行。パイロットの結果を見てから別に進める
- `lint.yml` への `gh actions-lock --verify` の job の追加（下の「アプローチ」を参照）
- Require lockfile ポリシーの有効化
- Docker イメージの固定方法の変更。lockfile は Docker イメージを固定しないので、`rewse/actions/trufflehog` の `FROM ...@sha256:...` は今のまま残す。trufflehog の Dependabot 自動マージが `version:` のタグとダイジェストを更新しない問題も、この作業では扱わない
- action のバージョンを上げること。lock するのは今固定しているバージョンである。例外は `stock-price-fetcher` で、下の「`stock-price-fetcher` のバージョンの揃え方」のとおりすべての action を最新に揃える

## アンチゴール

- タグで書いた `uses:` が lockfile に載らないまま main で動く状態。これではタグの付け替えで任意のコードが走り、SHA 固定より弱くなる
- composite action の `action.yml` や再利用ワークフローの呼び出しを、タグ参照に変えてしまうこと（下の制約を参照）

## 制約

- lockfile が固定するのは、ワークフローの step の `uses:` とその推移的な依存だけである。次のものは固定できないので、完全なコミット SHA と `# vX.Y.Z` で固定し続ける
  - 再利用ワークフローの呼び出し（`jobs.<id>.uses`）。この作業では OSV-Scanner の `osv-scanner-reusable.yml` と `osv-scanner-reusable-pr.yml` が該当する
  - composite action の `action.yml` の中の `uses:`。`rewse/actions` の `dependabot-review/action.yml` と、`continuum-github` の `report/action.yml` と `sync/action.yml` が該当する。lockfile を持たない呼び出し側からも使われるので、なおさら SHA が要る
- `./` で参照するローカル action は lockfile に載らない。他の action を使わないローカル action はそのまま動く。`rewse/actions` の `test.yml` が使う `./setup-safe-chain` と `./trufflehog` は他の action を使わないので、これに当たる
- zizmor の lockfile 対応は実験的な扱いで、GitHub 側の lockfile も仕様が変わりうる
- Dependabot は、lockfile に載ったワークフローの action を上げるときに、actions.lock の該当エントリも同じ PR で作り直す。lockfile に載っていないワークフローは onboard しない
- lock されたワークフローの `uses:` に lockfile のエントリがないと、ジョブは実行時に `lockfile missing pin` で失敗する
- `release.yml` は次のリリースまで走らない。npm と PyPI の Trusted Publishing はファイル名に結び付いているので、ファイル名は変えない
- `rewse/actions` の `trufflehog-auto-tag.yml` が許すパスには `.github/workflows/` が含まれる。actions.lock を足しても、イメージ更新の自動タグ付けの条件は変わらない
- zizmor は lint の中で `GH_TOKEN` を渡して online で動く。online の audit（impostor-commit など）は lockfile のエントリも調べる
- `stock-price-fetcher` の zizmor は v1.30.1 で、lockfile に対応していない
- `stock-price-fetcher` のワークフローは、同じ action を別のバージョンで使っていて、他のリポジトリより古いものもある（`astral-sh/setup-uv` は v10.2.0 と v10.4.0、`rewse/actions/setup-safe-chain` は v1.1.5 と v2.0.1、`actions/setup-python` は v7.0.0、`rewse/actions/trufflehog` は v1.1.6、`rewse/actions/dependabot-review` は v2.0.0）。Dependabot の grouped update が揃えるはずの状態なので、ずれていること自体が異常である

## アプローチ

検討したのは次の 2 つで、1 を選んだ。

1. 最小限（採用）: 各リポジトリで `gh actions-lock` を実行してワークフローを lockfile に載せ、ルールとスキルを書き換える。lockfile の書き忘れは、lint の zizmor の unpinned-uses と、実行時の `lockfile missing pin` で検出する
2. 1 に加えて、`lint.yml` に `gh actions-lock --verify` の job を足す: lockfile が古いことを PR の段階で知らせる。ただし CI で gh の拡張をダウンロードする手順が増え、その固定方法も別に決める必要がある。1 で検出できない問題がほとんど残らないので、採らなかった

対象の範囲も検討した。`rewse/actions` だけでは、再利用ワークフローの呼び出し、private リポジトリでの `dependabot-review` のマージ、`release.yml` を確かめられない。そこで、これらを含む `continuum-github` と `stock-price-fetcher` を加えた。全リポジトリを一度に移す案は、パイロットで問題が見つかったときの直しが 17 リポジトリに及ぶので採らなかった。

## 決めたこと

### ルールの中身

`~/git/AGENTS.md` と `github-config` スキルの固定ルールを、次の内容に書き換える。

- actions.lock があるリポジトリでは、ワークフローの step の `uses:` を完全なバージョンのタグ（`@vX.Y.Z`）で書き、`gh actions-lock` で actions.lock に載せる。`uses:` を足したり消したりしたら、`gh actions-lock` を再実行する。actions.lock は手で編集しない
- 再利用ワークフローの呼び出しと `action.yml` の中の `uses:` は、どのリポジトリでも完全なコミット SHA と `# vX.Y.Z` で固定する
- actions.lock がないリポジトリでは、移行するまで今のとおりすべてを SHA で固定する

`github-config` スキルの「every repository with a lockfile has `dependency-scan.yml`」の「lockfile」はパッケージの lockfile（`uv.lock`、`package-lock.json` など）を指すので、actions.lock と取り違えない言い方にする。

`project-dep-update` スキルの OSV-Scanner の手順は、再利用ワークフローの話なので SHA のままで正しい。変更しない。zizmor の設定ファイルはどのリポジトリにもないので、zizmor 側の設定変更もない。`docs/superpowers/archive/` の古い spec と plan は記録として残し、書き換えない。

### Dependabot の PR のレビュー

lockfile に載ったワークフローでは、Dependabot の PR に actions.lock の差分が入り、ワークフローには書かれていないコミット SHA、`owner_id`、`repo_id` が現れる。今の Pullfrog の指示と `dependabot-review` のプロンプトはどちらも「Dependabot はバージョン参照だけを変える」と前提しているので、この差分を危険信号と読んで承認しないおそれがある。そこで、両方に次の内容を足す。

- actions.lock の中で、上げた action のエントリの `ref` と `commit` が変わるのは想定どおりの変更である
- `owner_id` か `repo_id` が変わったエントリは、その名前の裏のリポジトリが lock したときと別物になったことを意味する。サプライチェーンの危険信号として扱い、承認しない（`dependabot-review` では high と評価する）

GitHub の lockfile のドキュメントがレビューで見るよう勧めている点と同じである。

反映の手順は次のとおり。

- `pullfrog/review-instructions.md` は全リポジトリで共有なので、変更後に `pullfrog/configure.sh` で全リポジトリに反映する。lockfile のないリポジトリでは差分に actions.lock が出ないので、影響しない
- `dependabot-review` は `rewse/actions` のリリース（`vX.Y.Z` のタグ）で配る。`stock-price-fetcher` の `dependabot-review.yml` をそのリリースに上げ、`gh actions-lock` で actions.lock を作り直す
- どちらも、移行後の最初の Dependabot の PR が来る前に反映を終える

### `stock-price-fetcher` のバージョンの揃え方

lock する前に、`stock-price-fetcher` のワークフローのすべての action（再利用ワークフローを含む）を、それぞれの最新のリリースに揃える。最新とは、公開から 96 時間以上たったリリースのうち一番新しいものである。`rewse/*` の action は cooldown の対象外なので、そのときの最新のリリースにする。`rewse/actions/dependabot-review` は、下の「Dependabot の PR のレビュー」で作るリリースに上げる。

揃える前に、なぜ Dependabot が揃えなかったのかを調べる。原因が Dependabot の設定や失敗にあれば、同じ PR で直す。原因を直さないと、移行後も actions.lock が更新されずにまたずれる。

### 各リポジトリでの作業

- `.github/workflows/` で `gh actions-lock` を実行して actions.lock を作る。step の `uses:` は SHA からタグ（`@vX.Y.Z`）に変わり、指すコミットは変わらない（`stock-price-fetcher` では、先に揃えた最新のバージョンのコミットになる）
- 再利用ワークフローの呼び出しと `action.yml` は SHA のまま残す
- `stock-price-fetcher` では、zizmor の pre-commit を他のリポジトリと同じ v1.33.1 に上げる
- `pre-commit run --all-files`（zizmor は `GH_TOKEN` 付きで online）と `gh actions-lock --verify` が通ることを確かめる
- リポジトリごとにブランチを切って PR を作る

## 作り手に任せること

- `~/git/AGENTS.md` と `github-config` スキルの英語の文面。上の「ルールの中身」を満たし、`AGENTS.md` には今と同じく最小限の不変条件だけを残す
- 3 リポジトリの順番。どの順でも依存はないが、`rewse/actions` を最初にすると、ローカル action と composite action の扱いを早く確かめられる（こちらの判断）
- `stock-price-fetcher` の `dependabot-review` の更新を、移行の PR に含めるか別の PR にするか
- `rewse/actions` のリリースのタグは、エージェントの環境からは push できないので、オーナーが打つ
- `gh actions-lock` は手元で `gh extension install github/gh-actions-lock --pin v0.5.1` で入れる。Ansible で管理するかは全体展開のときに決める（こちらの判断）
- `rewse/actions` の README の呼び出し例（`@<commit SHA>  # vX.Y.Z`）は、呼び出し側がまだ移行していないので変えない（こちらの判断）
- 3 リポジトリの `AGENTS.md` には固定ルールを足さない。今も固定ルールは書いておらず、`uses:` を変えて lockfile を作り直し忘れた変更は、zizmor と実行時の `lockfile missing pin` で止まる（こちらの判断）
- chezmoi のルールとスキルの変更は、3 リポジトリの PR がマージされ、main でワークフローが動いたことを確かめてからマージする（こちらの判断）
- マージ後に `lockfile missing pin` などで失敗したら、そのリポジトリの PR を revert して SHA 固定に戻し、原因を調べてからやり直す（こちらの判断）
- private の `stock-price-fetcher` で lockfile が実行時に効いていることは、マージ後のワークフローの実行ログで、action が lock したコミットで解決されていることを見て確かめる（こちらの判断）

## 完了の確認

- 3 リポジトリそれぞれで、`gh actions-lock --verify` と `pre-commit run --all-files` が通り、PR の CI が通る
- マージ後、main で各ワークフロー（`release.yml` を除く）が `lockfile missing pin` を出さずに動く
- 次の Dependabot の github-actions 更新 PR で、actions.lock も更新され、public では Pullfrog が、`stock-price-fetcher` では `dependabot-review` が、actions.lock の差分を理由に止めずにマージする。これはマージ後に観察して確かめる
- `release.yml` は次のリリースで動くことを確かめる。それまでは zizmor と `gh actions-lock --verify` の結果で代える
