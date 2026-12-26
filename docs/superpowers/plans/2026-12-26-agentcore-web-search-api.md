# AgentCore Web Search API 移行 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Web 検索を、自前の AgentCore Gateway 経由から AWS CLI の `aws bedrock-agentcore invoke-web-search` 直呼びに移し、AgentCore を検索の第一手段に戻す。

**Architecture:** ansible-playbooks の `infra/iam.yaml` に `InvokeWebSearch` だけを持つロールを足し、chezmoi がそのロールを引き受けるプロファイルと、AWS CLI を呼ぶ自前スキル `agentcore-web-search` を配る。upstream のスキル、Python 製 CLI、`AGENTCORE_GATEWAY_URL`、Gateway のスタックは消す。

**Tech Stack:** AWS CLI 2.43.5、CloudFormation、Ansible、chezmoi、bash、Python unittest / pytest

**Spec:** `docs/superpowers/specs/2026-12-26-agentcore-web-search-api-design.md`

## Global Constraints

- AWS アカウント `070392599442`。ロール名とプロファイル名は `agentcore-websearch`、スキル名は `agentcore-web-search`。
- リージョンは `ap-northeast-1`。ポリシーのリソースは `arn:${AWS::Partition}:bedrock-agentcore:${AWS::Region}:aws:tool/web-search.v1`(スタックは ap-northeast-1 にデプロイする)。
- スキルのコマンドは毎回 `--region ap-northeast-1` と `--max-results` を明示する。`--search-query` は200字まで、`--max-results` は1から25。`--web-search-id` は `web-search.v1`。
- `private_dot_aws/private_config.tmpl` にはコメントを書かない。
- `ansible-playbooks-iam` のデプロイと、スタック `agentcore-websearch` の削除は、実行の直前に利用者の確認を取る。
- GitHub の2リポジトリ(chezmoi = `rewse/dotfiles`、`rewse/ansible-playbooks`)へのプッシュは `github-push-via-fox` スキルに従う。どちらも Pullfrog があるので PR を通し、squash でマージする。PR のタイトルと本文は `issue-pr-format` スキルに従う。PR を出したら Pullfrog のレビューを待ち、マージされなければ `receiving-code-review` スキルに従って対応方針を利用者に示してから修正する。
- dotfiles-internal(GitLab)は1コミットなので main に直接プッシュする。
- コミットの type: `AGENTS.md` と `docs/` は `docs:`、`dot_*` / `private_dot_*` と ansible の変更は intent で選ぶ。
- コードコメントは英語で、今のコードについて書く。
- 検証コマンド: chezmoi と dotfiles-internal は `uvx pre-commit run --all-files` と `uv run python -m unittest discover -s tests`、ansible-playbooks は `uvx pre-commit run --all-files` と `uv run --with pytest --with ansible-core pytest tests`。新しいファイルは先に stage する。
- Bash ツールから `chezmoi apply` するときは `--force` を付ける(付けないと TTY を求めて黙って失敗する)。

## Review Focus

- エージェントのシェルに `AWS_REGION` が別リージョン(Claude Code では `us-west-2`)で入っていても、検索は東京に飛んで成功する。Task 4 の検証を `AWS_REGION=us-west-2` のまま行う。
- プロファイルがないホスト(alfa)や、Isengard の認証情報が取れないときは、エージェントが止まらずに `tvly` に切り替える。Task 4 で、プロファイルがないときのエラーを出し、スキルの切り替え条件がそのエラーに当てはまることを確かめる。
- `--max-results` を省くと25件返ってコンテキストを食う。スキルのすべてのコマンド例に `--max-results` が入っていることを Task 4 で確かめる。
- ansible の uninstall タスクは、2回目の実行で `changed=0` になり、CLI が入っていないホストでも失敗しない。Task 3 で2回流して確かめる。
- `remove_skills agentcore-websearch` が新しい `agentcore-web-search` を巻き込まない。Task 5 の apply の後で、新旧のディレクトリと symlink の有無を確かめる。

---

### Task 1: IAM ロール `agentcore-websearch` を追加する(ansible-playbooks)

**Files:**
- Modify: `~/git/ansible-playbooks/infra/iam.yaml`

**Interfaces:**
- Produces: ロール `arn:aws:iam::070392599442:role/agentcore-websearch`。`role/Admin` と `user/tats` が引き受けられる。Task 4 のプロファイルがこれを使う。

- [ ] **Step 1: デプロイ済みのテンプレートが main と一致することを確かめ、ブランチを作る**

Run: `cd ~/git/ansible-playbooks && git fetch -q && diff <(aws cloudformation get-template --stack-name ansible-playbooks-iam --region ap-northeast-1 --query TemplateBody --output text) <(git show origin/main:infra/iam.yaml) && git switch -c feat/agentcore-web-search-api origin/main`
Expected: 差分なし(末尾の改行だけの差は無視してよい)で `Switched to a new branch 'feat/agentcore-web-search-api'`。それ以外の差があれば止めて利用者に相談する。Task 3 の change set に、この PR 以外の変更が混ざらないようにするため。

- [ ] **Step 2: `AgentcoreWebsearchRole` を `AlfaSsmRole` の前に足す**

`AlfaSsmRole` と同じ形にする: `RoleName: agentcore-websearch`、`Description: Searches the web with the AgentCore Web Search API for the agentcore-websearch profile.`、`MaxSessionDuration: 3600`、trust policy は `role/Admin` と `user/tats`。`Policies` に `PolicyName: web-search` を1つ置き、Statement は `Sid: InvokeWebSearch`、`Action: bedrock-agentcore:InvokeWebSearch`、`Resource` は Global Constraints の ARN。AWS 管理のツールの ARN はリージョンを含みアカウントを含まないことを、`Resource` の上にコメントで書く。

- [ ] **Step 3: Output `AgentcoreWebsearchRoleArn` を `AlfaSsmRoleArn` の前に足す**

既存の `*RoleArn` Output と同じ形(`Fn::GetAtt` で `Arn`)。

- [ ] **Step 4: テンプレートを検証する**

Run: `cd ~/git/ansible-playbooks && aws cloudformation validate-template --region ap-northeast-1 --template-body file://infra/iam.yaml --query Capabilities --output text && uvx pre-commit run --all-files`
Expected: `CAPABILITY_NAMED_IAM` が表示され、pre-commit がすべて `Passed`

- [ ] **Step 5: Commit**

```bash
cd ~/git/ansible-playbooks
git add infra/iam.yaml
git commit -m "feat(iam): add the agentcore-websearch role for the Web Search API"
```

### Task 2: upstream の CLI をインストールせず、入っていれば消す(ansible-playbooks)

**Files:**
- Modify: `~/git/ansible-playbooks/roles/darwin/tasks/uv.yml`
- Modify: `~/git/ansible-playbooks/roles/ubuntu/tasks/uv.yml`
- Test: `~/git/ansible-playbooks/tests/test_supply_chain_cooldown.py`

**Interfaces:**
- Produces: タスク `uv | Uninstall agentcore-websearch`(darwin / ubuntu の `uv.yml` の末尾)。Task 3 がこれを流す。

- [ ] **Step 1: テストを書き換える**

`GitToolPinTest` から `REPO`、`test_darwin_git_tool_installs_an_aged_commit`、`test_git_tool_installs_an_aged_commit` を消す。`test_no_git_source_is_unpinned` は残す。次を足す:

```python
    def test_uv_tools_have_no_git_source(self):
        for os_name in ("darwin", "ubuntu"):
            tasks = yaml.safe_load((ROLES / os_name / "tasks" / "uv.yml").read_text())
            commands = [t["ansible.builtin.command"] for t in tasks if "ansible.builtin.command" in t]
            # darwin loops over a Jinja string, which the vars check below covers.
            items = [i for t in tasks if isinstance(t.get("loop"), list) for i in t["loop"]]
            with self.subTest(os=os_name):
                self.assertFalse([c for c in commands + items if "git+" in c])
        tools = yaml.safe_load((ROLES / "darwin" / "vars" / "main.yml").read_text())["darwin_uv_tools"]
        self.assertFalse([t for t in tools if "git+" in t])


class AgentcoreWebsearchRemovalTest(unittest.TestCase):
    """The gateway CLI is uninstalled and not installed again."""

    def test_uv_tasks_uninstall_it(self):
        for os_name in ("darwin", "ubuntu"):
            tasks = yaml.safe_load((ROLES / os_name / "tasks" / "uv.yml").read_text())
            uninstall = [t for t in tasks if t.get("ansible.builtin.command") == "uv tool uninstall agentcore-websearch"]
            with self.subTest(os=os_name):
                self.assertEqual(len(uninstall), 1)
                self.assertIs(tasks[-1], uninstall[0])
                self.assertIn("is not installed", str(uninstall[0]["failed_when"]))
                self.assertIn("environment", uninstall[0])
                self.assertIn("changed_when", uninstall[0])
                self.assertNotIn("sample-agentcore-websearch-agent-skill", yaml.safe_dump(tasks))
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `cd ~/git/ansible-playbooks && uv run --with pytest --with ansible-core pytest tests/test_supply_chain_cooldown.py -k 'GitToolPin or AgentcoreWebsearch' -v`
Expected: `test_uv_tools_have_no_git_source` と `test_uv_tasks_uninstall_it` が FAIL

- [ ] **Step 3: 両方の `uv.yml` を直す**

先頭のコメント、`uv | Resolve aged agentcore-websearch commit`、`uv | Install agentcore-websearch` を消す。ファイルの末尾(legacy state の削除は最後に置く決まり)に `uv | Uninstall agentcore-websearch` を足す。`ansible.builtin.command: uv tool uninstall agentcore-websearch` を実行し、結果を `__darwin_agentcore_websearch_uninstall` / `__ubuntu_agentcore_websearch_uninstall` に register する。`changed_when` は `rc == 0`、`failed_when` は「`rc != 0` かつ stderr に `is not installed` を含まない」の2条件のリスト。`uv tool uninstall` は未インストールのツールに対して `error: \`<name>\` is not installed` を出して rc 2 で終わる。`environment` は、その OS の `uv tool install` タスクと同じ値にする(darwin は `supply_chain_cooldown_environment`、ubuntu は `supply_chain_cooldown_environment | combine(ubuntu_uv_tool_environment)`)。コメントには、uv に Ansible モジュールがないことと、この CLI が自前の AgentCore Gateway を呼んでいて AWS CLI の `invoke-web-search` に置き換わったことを書く。

- [ ] **Step 4: テストが通ることを確かめる**

Run: `cd ~/git/ansible-playbooks && uv run --with pytest --with ansible-core pytest tests && uvx pre-commit run --all-files`
Expected: pytest がすべて PASS、pre-commit がすべて `Passed`

- [ ] **Step 5: Commit**

```bash
cd ~/git/ansible-playbooks
git add roles/darwin/tasks/uv.yml roles/ubuntu/tasks/uv.yml tests/test_supply_chain_cooldown.py
git commit -m "refactor(uv): uninstall the AgentCore Gateway web search CLI"
```

### Task 3: ansible-playbooks の PR、ロールのデプロイ、CLI の削除

**Files:** なし(外部操作)

**Interfaces:**
- Consumes: Task 1 と Task 2 のコミット。
- Produces: デプロイ済みのロール `agentcore-websearch`。業務 Mac から CLI `agentcore-websearch` が消えた状態。

- [ ] **Step 1: プッシュして PR を出す**

`github-push-via-fox` スキルに従ってプッシュし、`issue-pr-format` スキルに従って PR を出す。タイトルは `feat: move AgentCore web search to the Web Search API`。Pullfrog のレビューを待ち、Global Constraints の手順で対応する。

- [ ] **Step 2: マージを確かめる**

Run: `gh pr view --repo rewse/ansible-playbooks feat/agentcore-web-search-api --json state --jq .state | cat`
Expected: `MERGED`(マージされていなければ利用者に頼む)

- [ ] **Step 3: change set を作って中身を確かめる**

Run: `cd ~/git/ansible-playbooks && git switch main && git pull -q && aws cloudformation deploy --profile admin --region ap-northeast-1 --stack-name ansible-playbooks-iam --template-file infra/iam.yaml --capabilities CAPABILITY_NAMED_IAM --no-execute-changeset`。続けて、出力に出た change set の ARN で `aws cloudformation describe-change-set --profile admin --region ap-northeast-1 --change-set-name <ARN> --query 'Changes[].ResourceChange.[Action,LogicalResourceId]' --output text | cat`
Expected: `Add	AgentcoreWebsearchRole` の1行だけ

- [ ] **Step 4: 利用者の確認を取ってから実行する**

確認後に Run: `aws cloudformation execute-change-set --profile admin --region ap-northeast-1 --change-set-name <ARN> && aws cloudformation wait stack-update-complete --profile admin --region ap-northeast-1 --stack-name ansible-playbooks-iam && aws iam get-role --role-name agentcore-websearch --query Role.Arn --output text`
Expected: `arn:aws:iam::070392599442:role/agentcore-websearch`

- [ ] **Step 5: 業務 Mac で uv コンポーネントを2回流す**

Run: `cd ~/git/ansible-playbooks && ansible-playbook darwin-business.yml --tags darwin_uv --check --diff`、続けて `ansible-playbook darwin-business.yml --tags darwin_uv` を2回
Expected: 1回目の本番実行で `uv | Uninstall agentcore-websearch` が changed、2回目は ok。どちらも exit code 0。終わった後で `command -v agentcore-websearch` が何も出さない。fox / hotel / youth / alfa で流すのは利用者に頼む。

### Task 4: プロファイル、スキル、ルールを足す(chezmoi)

**Files:**
- Modify: `private_dot_aws/private_config.tmpl`
- Create: `dot_agents/skills/agentcore-web-search/SKILL.md`
- Create: `dot_claude/skills/symlink_agentcore-web-search.tmpl`
- Create: `private_dot_kiro/skills/symlink_agentcore-web-search.tmpl`
- Modify: `.chezmoitemplates/rules/common-standards.md`

**Interfaces:**
- Consumes: Task 3 のロール `agentcore-websearch`。
- Produces: プロファイル `agentcore-websearch`、スキル `agentcore-web-search`。

ブランチ `feat/agentcore-web-search-api` は作成済みで、設計書のコミットがある。

- [ ] **Step 1: プロファイルを足す**

`[profile alfa-ssm]` の直前に、既存のロールプロファイルと同じ形で `[profile agentcore-websearch]`(`region = ap-northeast-1`、`output = yaml`、`role_arn = arn:aws:iam::070392599442:role/agentcore-websearch`、`source_profile = {{ $sourceProfile }}`)を置く。コメントは書かない。

- [ ] **Step 2: スキルを書く**

frontmatter は次のとおりにする:

```yaml
---
name: agentcore-web-search
description: Search the web through the Amazon Bedrock AgentCore Web Search API with the AWS CLI. Use for any web search, such as checking current events or recent information, confirming facts that may have changed, verifying a claim online, or finding sources and documentation pages. Crawling a site, mapping a domain, extracting a page, and multi-step research belong to tvly instead.
---
```

本文には設計書の「chezmoi 1」の各項目を書く。基本形のコマンドは設計書のとおり(`--profile agentcore-websearch --region ap-northeast-1 ... --max-results <n> --output json --query 'results[].{title:title,url:url,publishedAt:publishedAt,text:text}'`)。`tvly` に切り替える条件として、プロファイルが見つからない(`The config profile (agentcore-websearch) could not be found`)、認証情報が取れない、`AccessDeniedException`、その他の呼び出し失敗を挙げる。

- [ ] **Step 3: symlink を2つ置く**

どちらの中身も `{{ .chezmoi.homeDir }}/.agents/skills/agentcore-web-search`(既存の `symlink_ticktick.tmpl` と同じ形)。

- [ ] **Step 4: Web Search 節を書き換える**

`.chezmoitemplates/rules/common-standards.md` の `### Web Search` の本文を次の段落に置き換える:

```markdown
Search the web with the `agentcore-web-search` skill first, not with a built-in web search or fetch tool. Use `tvly` instead when the `agentcore-websearch` profile or its credentials are unavailable, when the AgentCore call fails, or when the task needs crawling a site, mapping a domain, extracting a page, or multi-step research. Before running `tvly`, read the `tavily-research` skill for `tvly research` or the `tavily-search` skill for any other subcommand, including the reference it points to for that subcommand, and follow its guidance on flags and output handling.
```

- [ ] **Step 5: 適用する**

Run: `chezmoi --no-pager diff ~/.aws/config ~/.agents/skills/agentcore-web-search ~/.claude/skills/agentcore-web-search ~/.kiro/skills/agentcore-web-search ~/.agents/rules/common-standards.md && chezmoi apply --force ~/.aws/config ~/.agents/skills/agentcore-web-search ~/.claude/skills/agentcore-web-search ~/.kiro/skills/agentcore-web-search ~/.agents/rules/common-standards.md`
Expected: 差分が上の変更だけで、apply が exit code 0

- [ ] **Step 6: 東京以外の `AWS_REGION` のまま検索できることを確かめる**

Run: `AWS_REGION=us-west-2 aws bedrock-agentcore invoke-web-search --profile agentcore-websearch --region ap-northeast-1 --web-search-id web-search.v1 --search-query "Amazon Bedrock AgentCore Web Search API" --max-results 1 --output json --query 'results[].{title:title,url:url}'`
Expected: `title` と `url` を持つ要素が1つの JSON 配列

- [ ] **Step 7: ロールが検索以外をできないことを確かめる**

Run: `aws bedrock-agentcore-control list-gateways --profile agentcore-websearch --region ap-northeast-1 2>&1 | head -2`
Expected: `AccessDeniedException`

- [ ] **Step 8: プロファイルがないときのエラーを確かめる**

Run: `AWS_CONFIG_FILE=/dev/null aws bedrock-agentcore invoke-web-search --profile agentcore-websearch --region ap-northeast-1 --web-search-id web-search.v1 --search-query test --max-results 1 2>&1 | head -2`
Expected: `The config profile (agentcore-websearch) could not be found`。スキルの切り替え条件がこのエラーに当てはまり、スキルのすべてのコマンド例に `--max-results` と `--region ap-northeast-1` が入っていることを読んで確かめる。

- [ ] **Step 9: Commit**

```bash
git add private_dot_aws/private_config.tmpl dot_agents/skills/agentcore-web-search/SKILL.md dot_claude/skills/symlink_agentcore-web-search.tmpl private_dot_kiro/skills/symlink_agentcore-web-search.tmpl .chezmoitemplates/rules/common-standards.md
git commit -m "feat(websearch): search through the AgentCore Web Search API"
```

### Task 5: upstream のスキルと Gateway の URL を消す(chezmoi)

**Files:**
- Modify: `run_install-skills.sh`
- Modify: `dot_zshenv.tmpl`
- Modify: `AGENTS.md`
- Test: `tests/test_install_skills.py`

**Interfaces:**
- Consumes: Task 4 のスキル `agentcore-web-search`(名前が違うので消されない)。

- [ ] **Step 1: テストを書く**

`InstallSkillsTest` に、ppt-master の2つのテストと同じ形で足す:

```python
    def test_agentcore_gateway_skill_is_not_installed(self) -> None:
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        sources = [call[2] for call in self.skill_adds(calls)]
        self.assertFalse([s for s in sources if s.startswith("aws-samples/")])

    def test_installed_agentcore_gateway_skill_is_uninstalled(self) -> None:
        self.write_executable(
            "skills",
            FAKE_LOGGER
            + 'if [ "$1" = list ]; then echo \'[{"name": "agentcore-websearch"}]\'; fi\n',
        )
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["skills", "remove", "-g", "-y", "agentcore-websearch"], calls)
```

- [ ] **Step 2: テストが失敗することを確かめる**

Run: `uv run python -m unittest discover -s tests -p test_install_skills.py -k agentcore_gateway -v`
Expected: 2つとも FAIL

- [ ] **Step 3: `run_install-skills.sh` を直す**

`install_skills aws-samples/sample-agentcore-websearch-agent-skill agentcore-websearch` とその上の2行のコメントを、次に置き換える:

```bash
# The aws-samples AgentCore Web Search skill needs a self-hosted gateway.
# agentcore-web-search calls the Web Search API directly, so remove it.
remove_skills agentcore-websearch
```

- [ ] **Step 4: テストが通ることを確かめる**

Run: `uv run python -m unittest discover -s tests -p test_install_skills.py -v`
Expected: すべて OK

- [ ] **Step 5: `AGENTCORE_GATEWAY_URL` を消す**

`dot_zshenv.tmpl` の `# AgentCore Web Search gateway; access is controlled by IAM.` と `export AGENTCORE_GATEWAY_URL=...` の2行と、その後の空行を消す。`# Tool environment` の見出しの下に他の項目が残ることを確かめる。

- [ ] **Step 6: 適用して、新旧のスキルを確かめる**

Run: `chezmoi apply --force && ls ~/.agents/skills/agentcore-web-search/SKILL.md && ls -d ~/.agents/skills/agentcore-websearch ~/.claude/skills/agentcore-websearch ~/.kiro/skills/agentcore-websearch 2>&1 | rg -c 'No such file'`
Expected: `SKILL.md` のパスが出て、最後の数が `3`。今のシェルは古い値を受け継いでいるので、`env -u AGENTCORE_GATEWAY_URL zsh -lic 'echo ${AGENTCORE_GATEWAY_URL:-unset}'` で `unset` になることを確かめる。

- [ ] **Step 7: Commit(スクリプトと zshenv)**

```bash
git add run_install-skills.sh tests/test_install_skills.py dot_zshenv.tmpl
git commit -m "refactor(websearch): remove the AgentCore Gateway skill and URL"
```

- [ ] **Step 8: `AGENTS.md` の Gateway の行を消して Commit**

AWS 節の `- The Web Search gateway comes from ...` の1行を消す。

```bash
git add AGENTS.md
git commit -m "docs: drop the AgentCore Web Search gateway from AGENTS.md"
```

### Task 6: dotfiles-internal の Kiro メモを直す

**Files:**
- Modify: `~/git/dotfiles-internal/private_dot_kiro/private_settings/private_amazon-internal.json.tmpl`

- [ ] **Step 1: コメントを直す**

コメントの本文を次の5行にする(`agentcore-websearch` を消して折り返し直しただけ):

```text
Keep the Kiro sandbox off. The sandbox hides ~/.aws and its creds-agent
backend does not start on this Mac, so the AWS CLI and aws-mcp find no
credentials (NoCredentials). With the sandbox off, approve-for-me and the
rules in the public repository's private_permissions.yaml.tmpl are the
only guard.
```

- [ ] **Step 2: 検証して Commit、プッシュする**

Run: `cd ~/git/dotfiles-internal && uvx pre-commit run --all-files && uv run python -m unittest discover -s tests && git commit -am "chore(kiro): stop naming the removed agentcore-websearch CLI" && git push`
Expected: pre-commit が `Passed`、テストが OK、プッシュ成功。`chezmoi --no-pager --source ~/git/dotfiles-internal diff ~/.kiro/settings/amazon-internal.json` に差分がない(コメントは描画されないので、配られるファイルは変わらない)。

### Task 7: Gateway のスタックを消し、PR を出す(chezmoi)

**Files:**
- Move: `docs/superpowers/specs/2026-12-26-agentcore-web-search-api-design.md` → `docs/superpowers/archive/specs/`
- Move: `docs/superpowers/plans/2026-12-26-agentcore-web-search-api.md` → `docs/superpowers/archive/plans/`

- [ ] **Step 1: スタックの中身を確かめる**

Run: `aws cloudformation list-stack-resources --stack-name agentcore-websearch --region us-east-1 --query 'StackResourceSummaries[].[LogicalResourceId,ResourceType]' --output text | cat; aws cloudformation describe-stacks --stack-name agentcore-websearch --region us-east-1 --query 'Stacks[0].EnableTerminationProtection' --output text`
Expected: `Gateway`、`GatewayServicePolicy`、`GatewayServiceRole`、`WebSearchTarget` の4つと `False`。違えば止めて利用者に相談する。

- [ ] **Step 2: 利用者の確認を取ってから消す**

影響(Gateway の MCP エンドポイントが使えなくなる。今は呼び出し元がいない)を示して確認を取る。確認後に Run: `aws cloudformation delete-stack --profile admin --region us-east-1 --stack-name agentcore-websearch && aws cloudformation wait stack-delete-complete --profile admin --region us-east-1 --stack-name agentcore-websearch`
Expected: exit code 0

- [ ] **Step 3: 設計書と計画をアーカイブする**

```bash
git mv docs/superpowers/specs/2026-12-26-agentcore-web-search-api-design.md docs/superpowers/archive/specs/
git mv docs/superpowers/plans/2026-12-26-agentcore-web-search-api.md docs/superpowers/archive/plans/
git commit -m "docs: archive the AgentCore Web Search API spec and plan"
```

- [ ] **Step 4: 全体を検証する**

Run: `uvx pre-commit run --all-files && uv run python -m unittest discover -s tests`
Expected: pre-commit がすべて `Passed`、テストがすべて OK。フックが整形したファイルがあればコミットする。

- [ ] **Step 5: プッシュして PR を出す**

`github-push-via-fox` スキルに従ってプッシュし、`issue-pr-format` スキルに従って PR を出す。タイトルは `feat(websearch): move AgentCore web search to the Web Search API`。Pullfrog のレビューを待ち、Global Constraints の手順で対応する。`tvly` へのフォールバックは、`tvly` の利用上限が戻ってから確かめる。
