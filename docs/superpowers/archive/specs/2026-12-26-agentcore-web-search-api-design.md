# AgentCore Web Search を Gateway から Web Search API に移す

## 目的

AgentCore Web Search は、upstream の `aws-samples/sample-agentcore-websearch-agent-skill` が用意する Gateway(us-east-1 のスタック `agentcore-websearch`)と、その MCP を呼ぶ Python 製 CLI `agentcore-websearch` を通して使っている。2026年11月に Web Search API(`bedrock-agentcore` データプレーンの `InvokeWebSearch`)が出て、Gateway なしで AWS CLI から直接呼べるようになった。Gateway と upstream の CLI を自前で維持する手間をなくし、検索を AWS CLI の1コマンドにする。

あわせて、AgentCore を Web 検索の第一手段に戻す。2026-08-30(a25bcee)に `tvly` を第一手段に切り替え、その後 2026-11-01(c6016cd)に専用プロファイルを消したため、今の構成では検索が動かない。既定プロファイルの ReadOnlyAccess には `InvokeGateway` も `InvokeWebSearch` も含まれず、`agentcore-websearch --list-tools` は失敗する。

## ゴールと非ゴール

- ゴール: 通常の Web 検索を、AgentCore の Web Search API で最初に行う。
- ゴール: 検索の呼び出し元を、`InvokeWebSearch` だけを持つ専用ロールにする。
- ゴール: Gateway のスタック、upstream のスキル、upstream の CLI、`AGENTCORE_GATEWAY_URL` をなくす。
- 非ゴール: サイトの crawl、ドメインの map、ページの extract、multi-step research、URL Fetch Retry を AgentCore に移すこと。これらは引き続き `tvly` が担う。
- 非ゴール: AWS の ID を持たないホスト(alfa)で AgentCore 検索を使えるようにすること。alfa では `tvly` に落ちる。
- 非ゴール: 検索を MCP サーバーとして提供すること。
- アンチゴール: エージェントの検索が Admin や BedrockAgentCoreFullAccess のような広い権限で走ること。
- アンチゴール: AgentCore 検索の失敗が作業を止めること。失敗したら `tvly` に落ちる。

## 検討した案

- 案1(スキルから AWS CLI を直接呼ぶ): スキルに `aws bedrock-agentcore invoke-web-search` のコマンドを書く。AWS CLI は Mac にも Ubuntu にも ansible で入っており、新しく入れるものも保守するコードもない。代わりに、200字制限のチェックはエージェント任せになり、ドメインと日付のフィルタは JSON で書くことになり、本文の抜粋を切り詰められない。**これを採用した。** Gateway と upstream の CLI を手放す目的に最も合うため。
- 案2(自作のラッパーコマンド): `dot_local/bin/` に boto3 を使う uv の inline script を置き、入力チェック、フィルタ用のフラグ、抜粋を切り詰めた出力、単体テストを持たせる。自前のコードと boto3 の更新を抱えることになり、upstream の CLI を手放す意味が薄れる。
- AgentCore Python SDK や LangChain の web search tool を使う案は、検索するだけには重すぎるので外した。

## 変更内容

### ansible-playbooks

1. `infra/iam.yaml` にロール `agentcore-websearch` を追加する。trust policy は `bedrock` ロールと同じく `role/Admin` と `user/tats` を信頼する。権限はインラインポリシーで `bedrock-agentcore:InvokeWebSearch` だけを、リソース `arn:${AWS::Partition}:bedrock-agentcore:ap-northeast-1:aws:tool/web-search.v1` に許可する。リソース ARN にはリージョンが必要で、ドキュメントにあるリージョン空欄の形は拒否される(upstream の CloudFormation テンプレートのコメントによる)。管理ポリシーの BedrockAgentCoreFullAccess は AgentCore のリソースを作成・削除できるので使わない。
2. `roles/darwin/tasks/uv.yml` と `roles/ubuntu/tasks/uv.yml` から、upstream の CLI の commit 解決とインストールのタスクを消し、すでに入っているホストから `uv tool uninstall agentcore-websearch` で取り除くタスクを置く。
3. `tests/test_supply_chain_cooldown.py` の `GitToolPinTest` を、git ソースのツールがなくなった状態に合わせる。固定されていない git ソースがないことを確かめるテストは残す。
4. PR がマージされたら、スタック `ansible-playbooks-iam`(ap-northeast-1)を admin の認証情報でデプロイする。

### chezmoi(このリポジトリ)

1. スキル `agentcore-web-search` を `dot_agents/skills/agentcore-web-search/SKILL.md` に作り、`dot_claude/skills/` と `private_dot_kiro/skills/` にディレクトリの symlink を足す。名前を upstream の `agentcore-websearch` と変えるのは、`npx skills` が入れた同名のディレクトリを `remove_skills` で消すときに、chezmoi が置いた新しいスキルまで消さないようにするため。スキルに書くこと:
   - コマンドの形: `aws bedrock-agentcore invoke-web-search --profile agentcore-websearch --region ap-northeast-1 --web-search-id web-search.v1 --search-query "<query>" --max-results <n> --output json --query 'results[].{title:title,url:url,publishedAt:publishedAt,text:text}'`。`--region` は毎回明示する。環境変数 `AWS_REGION` はプロファイルの `region` より優先され、Claude Code のシェルには Bedrock 用に `AWS_REGION=us-west-2` が入っているので、省略すると東京に絞ったポリシーに拒否される。
   - `--max-results` は毎回指定する。省略すると API は25件返す。
   - `--search-query` は200字まで。
   - `--filters` の書き方(`domainFilter` の `include` / `exclude`、`publishedDateFilter` の `publishedAfter` / `publishedBefore`)。日付は RFC 3339 の UTC で、両端を含む。
   - `--user-location country=<ISO 3166-1 alpha-2>` で国を指定できること。
   - 使った結果のタイトルと URL を必ず出典として示すこと(AWS の acceptable use の要件)。
   - プロファイルがない、認証情報がない、AccessDenied になるなどで失敗したら、`tvly` に切り替えること。
   - 料金は1,000クエリ $7 であること。
   - description は Web 検索全般(最新情報や現在の出来事の確認、オンラインでの事実確認、出典探し)を意図のカテゴリで書く。例文は並べない。
2. `private_dot_aws/private_config.tmpl` に `[profile agentcore-websearch]`(`region = ap-northeast-1`、`role_arn = arn:aws:iam::070392599442:role/agentcore-websearch`、`source_profile = {{ $sourceProfile }}`)を、既存のロールプロファイルと同じブロックにアルファベット順で足す。このファイルにはコメントを書かない。
3. `.chezmoitemplates/rules/common-standards.md` の Web Search 節を書き換える: Web 検索は `agentcore-web-search` スキルで最初に行い、組み込みの Web 検索・fetch ツールは使わない。`agentcore-websearch` プロファイルや認証情報がない場合、呼び出しが失敗した場合、またはサイトの crawl、ドメインの map、ページの extract、multi-step research が必要な場合は `tvly` を使い、その前に `tavily-research` / `tavily-search` スキルを読む。URL Fetch Retry 節は変えない。
4. `run_install-skills.sh` の `install_skills aws-samples/sample-agentcore-websearch-agent-skill agentcore-websearch` とそのコメントを、`remove_skills agentcore-websearch` と、upstream のスキルを使わなくなった理由のコメントに置き換える。
5. `dot_zshenv.tmpl` から `AGENTCORE_GATEWAY_URL` とそのコメントを消す。
6. `AGENTS.md` の AWS 節から Gateway の行を消す。
7. 実装を main に入れるコミットで、この設計書を `docs/superpowers/archive/specs/` に移す。

### dotfiles-internal

1. `private_dot_kiro/private_settings/private_amazon-internal.json.tmpl` のコメントにある `agentcore-websearch` を、新しいスキルの実態(AWS CLI)に合わせて直す。AWS CLI はすでに挙がっているので、`agentcore-websearch` を消すだけでよい。

### AWS

1. 新しい経路で検索できることを確かめた後で、us-east-1 のスタック `agentcore-websearch` を削除する。削除の直前に利用者の確認を取る。

旧 IAM ユーザー `agentcore-websearch` を作ったスタック `agentcore-websearch-caller`(us-east-1)は 2026-11-01 に削除済みで、IAM ユーザーも残っていない。1Password に項目 `AWS IAM - AgentCore Web Search` が残っていても、そのキーはもう使えないので、本設計では扱わない。

## 順序

1. ansible-playbooks の PR をマージし、`ansible-playbooks-iam` をデプロイする(デプロイの前に利用者の確認を取る)。
2. 業務 Mac で `aws bedrock-agentcore invoke-web-search --profile agentcore-websearch ... --max-results 1` が結果を返すことを確かめる。業務 Mac では `source_profile` が `admin`(Isengard の Admin ロール)、fox / hotel / youth では `default`(IAM ユーザー `tats`)になる。trust policy はこの2つを信頼する。
3. chezmoi の変更をブランチ上で業務 Mac に `chezmoi apply` し、新しいスキルで検索できることと、古いスキルが消えたことを確かめる。
4. dotfiles-internal のコメントを直す。
5. スタック `agentcore-websearch` を削除する。
6. 設計書と計画をアーカイブするコミットを足して、chezmoi の PR を出す。アーカイブを実装と同じ PR に入れるために、スタックの削除を PR より前に行う。

upstream の CLI は今も動いていないので、1 で先に消しても失うものはない。

2026-12-26 時点で、この Mac の `tvly search` はプランの利用上限で失敗する。`tvly` へのフォールバックは、上限が戻ってから確かめる。それまでは AgentCore の経路だけを確かめて先に進めてよい。

## 制約

- ansible-playbooks と chezmoi には Pullfrog があるので、どちらも PR を通す。
- `ansible-playbooks-iam` のデプロイとスタック `agentcore-websearch` の削除は外部への書き込みなので、実行前に利用者の確認を取る。
- 依存の追加はない。この Mac の AWS CLI 2.43.5 はすでに `invoke-web-search` を持つ。
- コミットの type は AGENTS.md に従う(`AGENTS.md` と `docs/` は `docs:`、`dot_*` / `private_dot_*` は intent で選ぶ)。
- 検証は AGENTS.md の Validation 節(`uvx pre-commit run --all-files` と `uv run python -m unittest discover -s tests`)と、ansible-playbooks 側の lint とテストに従う。

## 実装者に任せること

- スキル本文とルール文の具体的な言い回し。
- ansible の uninstall タスクの書き方(冪等にすること)。
- ansible-playbooks の変更を1つの PR にするか、ロールの追加と CLI の削除で分けるか。
- ホストで ansible を流して CLI を消す作業は、利用者に頼むか、業務 Mac のぶんだけ実装者が流すか。
