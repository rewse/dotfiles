# SSH 鍵の Ed25519 への移行 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 個人の SSH 鍵を 1Password の Ed25519 鍵に替え、fox・hotel・alfa・htch-runtime から個人の秘密鍵のファイルをなくし、Mac からのエージェント転送と用途を絞った 2 本の鍵で今の経路をすべて動かし続ける。

**Architecture:** Mac（youth と corporate Mac）は 1Password のエージェントで新しい鍵を使い、fox・hotel・alfa には darwin の ssh 設定の `ForwardAgent yes` でエージェントを渡す。人のいないときに動く処理には、hotel の root が fox に入る鍵と、fox で stock-price-fetcher を読む deploy key をそれぞれのホスト上で作る。Mac の GitHub は `insteadOf` で HTTPS に回す。新しい鍵を全部の登録先に足して確かめてから、chezmoi の `id_rsa` の配布をやめ、最後に RSA 鍵を外す。

**Tech Stack:** chezmoi テンプレート、OpenSSH クライアント設定、1Password SSH エージェント、git の `url.<base>.insteadOf`、Ansible（`community.crypto.openssh_keypair`、`ansible.builtin.git`）、unittest（chezmoi）、pytest（ansible-playbooks）。

**Spec:** `docs/superpowers/archive/specs/2026-11-30-ssh-ed25519-agent-forwarding-design.md`（chezmoi）

## Global Constraints

- chezmoi の作業場所: `~/git/chezmoi/.worktrees/ssh-ed25519`（ブランチ `feat/ssh-ed25519`）。以下 `$C` と書く。
- ansible-playbooks の作業場所: `/Volumes/ExternalHD/git/ansible-playbooks/.worktrees/ssh-ed25519`（ブランチ `feat/ssh-ed25519`、Task 2 で作る）。以下 `$A` と書く。playbook は `direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook ...` で流す。
- 新しい 1Password アイテム: 金庫 `chezmoi`、名前 `id_ed25519`、種類 SSH Key、鍵の種類 Ed25519。
- 公開されているリポジトリなので、1Password のアイテム ID を spec、plan、コミットメッセージに書かない。公開鍵は inventory には書いてよいが、コミットメッセージには書かない。
- `ForwardAgent yes` は darwin の描画だけで、`Host fox fox.rewse.jp`、`Host hotel hotel.rewse.jp`、`Host alfa alfa.rewse.jp` の 3 つに付ける。
- `insteadOf` は darwin の描画だけ: `[url "https://github.com/"]` の `insteadOf = git@github.com:`。
- hotel の root 用の鍵: `/root/.ssh/id_ed25519_primary`。fox 側の制限は `from="192.168.0.40",restrict`。hotel のスクリプトの ssh には `-i`、`-o IdentitiesOnly=yes`、`-o AddressFamily=inet` を付ける。hotel は fox に IPv6 でも届き、IPv6 のプレフィックスは ISP から変わりうるので、IPv4 に固定して `from=` を 1 つのアドレスで書く。
- stock-price-fetcher の deploy key: fox の `/root/.ssh/id_ed25519_stock_price_fetcher`、GitHub では読み取り専用。
- 外への書き込み（GitHub への鍵の登録と削除、push、プルリクエストのマージ）は、その都度ユーザーに確認してから行う。
- 新しい鍵を足して確かめる前に、古い鍵を外さない。Task 2 と Task 3 の確認が済むまで、chezmoi で `id_rsa` を消さない（Task 6）。
- 検証: chezmoi は `uv run python -m unittest discover -s tests` と `uvx pre-commit run --all-files`。ansible-playbooks は `uv run --with pytest --with ansible-core pytest tests` と `uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files --show-diff-on-failure`。

## Review Focus

- hotel のスクリプトで `-i` を付け忘れた ssh の呼び出しが 1 つでもあると、chezmoi が `id_rsa` を消した時点でその処理だけ止まる。とくに failover は fox を「届かない」と判断する。Task 2 の `test_every_ssh_call_uses_the_primary_key` で、6 か所すべてを数えて固定する。
- hotel の ssh が IPv6 で fox に入ると `from="192.168.0.40"` に合わず拒否される。Task 2 の同じテストで `AddressFamily=inet` も 6 か所すべてにあることを確かめる。
- deploy key がまだない初回の check mode で、stock-price-fetcher の checkout が失敗する。Task 3 の `test_checkout_skips_in_check_mode_without_the_key` で固定する。
- `.chezmoiremove` の `.ssh/id_rsa` が darwin でも描画されると、Mac の手元の `~/.ssh/id_rsa` が消える。Task 6 の `test_macs_keep_their_local_key_files` で固定する。
- `ForwardAgent` が github.com、sierra、youth、alfa のトンネル用の別名、または Linux の描画に漏れると、管理の外のホストにエージェントを渡す。Task 5 の `test_agent_is_forwarded_only_to_the_managed_servers` と `test_linux_hosts_forward_no_agent` で固定する。

---

### Task 1: 新しい鍵を作り、確かめる前提をそろえる

コードの変更はない。ユーザーの手作業と、エージェントが行う確認からなる。

**Files:** なし

**Interfaces:**
- Produces: 1Password の `chezmoi` 金庫のアイテム `id_ed25519`。その公開鍵を書いた一時ファイル `$RUN/id_ed25519.pub`（`RUN=$(mktemp -d /tmp/ssh-ed25519.XXXXXX)`）。後のタスクの確認で `ssh -o IdentitiesOnly=yes -i $RUN/id_ed25519.pub` として、新しい鍵だけで接続するのに使う。

- [ ] **Step 1: ユーザーに 1Password でアイテムを作ってもらう**

手順を伝える: 1Password アプリで金庫 `chezmoi` を開き、New Item > SSH Key > Add Private Key > Generate New Key > Ed25519 > Generate、名前を `id_ed25519` にして Save。

- [ ] **Step 2: 公開鍵を一時ファイルに書く**

Run: `RUN=$(mktemp -d /tmp/ssh-ed25519.XXXXXX) && op read "op://chezmoi/id_ed25519/public key" > "$RUN/id_ed25519.pub" && ssh-keygen -l -f "$RUN/id_ed25519.pub"`
Expected: `256 SHA256:... (ED25519)` が 1 行出る。

- [ ] **Step 3: 今エージェントに載っている鍵を確かめる**

Run: `SSH_AUTH_SOCK=~/Library/Group\ Containers/2BUA8C4S2C.com.1password/t/agent.sock ssh-add -l`
Expected: RSA 鍵の 1 行だけが出る（新しい鍵はまだ載っていない）。

- [ ] **Step 4: agent.toml に新しい鍵を足して youth に当てる**

`$C/dot_config/private_1Password/private_ssh/private_agent.toml` の末尾に `[[ssh-keys]]` / `vault = "chezmoi"` / `item = "id_ed25519"` のブロックを足す（RSA のブロックは Task 5 まで残す）。

Run: `chezmoi apply --source "$C" ~/.config/1Password/ssh/agent.toml && SSH_AUTH_SOCK=~/Library/Group\ Containers/2BUA8C4S2C.com.1password/t/agent.sock ssh-add -l`
Expected: RSA と ED25519 の 2 行が出る。

- [ ] **Step 5: ユーザーの確認を得て、GitHub に認証用の鍵として登録する**

ユーザーに登録してよいか確認する。gh のトークンには `admin:public_key` がないので、ユーザーに Settings > SSH and GPG keys > New SSH key（Key type: Authentication Key、Title: `id_ed25519`）から `$RUN/id_ed25519.pub` の内容を登録してもらう。

Run: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" -T git@github.com`
Expected: `Hi rewse! You've successfully authenticated` が出る。

- [ ] **Step 6: fox、hotel、alfa の ubuntu の `authorized_keys` に足す**

各ホストに既存の鍵で入り、`/home/ubuntu/.ssh/authorized_keys` の末尾に公開鍵を 1 行足す。足す前に `sudo cp -p /home/ubuntu/.ssh/authorized_keys /home/ubuntu/.ssh/authorized_keys.rsa-migration` で控えを取る。ファイルが改行で終わっていなければ改行を補ってから足す。

Run（ホストごと）: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" ubuntu@<host> true`（alfa は `ssh/config.tmpl` の Host 設定のとおり `alfa` で、User は `-l ubuntu` で指定する）
Expected: 3 台とも終了コード 0。

- [ ] **Step 7: tats の `authorized_keys` に反映する**

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-primary.yml --tags ubuntu_user --diff`、同じく `home-secondary.yml` と `cloud-workstation.yml`
Expected: 3 つとも終了コード 0。それぞれ `user | Write authorized_keys for admin` が changed になる。

Run（ホストごと）: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" <host> true`
Expected: 3 台とも終了コード 0。

- [ ] **Step 8: sierra の root に鍵を足す**

sierra の鍵は UniFi の設定ではなく、手で置いた `/root/.ssh/authorized_keys` にある。Step 6 と同じ方法で、控え（`/root/.ssh/authorized_keys.rsa-migration`）を取ってから足す。

Run: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" sierra true`
Expected: 終了コード 0。

- [ ] **Step 9: 転送したエージェントへの要求で 1Password が承認を求めるか確かめる**

Run: `ssh -A -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" fox 'ssh -o BatchMode=yes hotel true; echo exit=$?'`
Expected: youth の画面に 1Password の承認が出て、ユーザーが承認すると `exit=0`。承認が出ずに通った場合は、ユーザーに報告して方針を相談する（spec の「確かめること」の 1 つ目）。

- [ ] **Step 10: corporate Mac の gh がログインしているか、ユーザーに確かめてもらう**

ユーザーに corporate Mac で `gh auth status | cat` を実行してもらう。
Expected: `Logged in to github.com account rewse`。ログインしていなければ、Task 5 を corporate Mac に当てる前に `gh auth login` してもらう。

---

### Task 2: hotel の root が fox に入る専用の鍵

**Files:**
- Modify: `$A/requirements.yml`（`community.crypto` を足す）
- Create: `$A/roles/homeassistant_ha_secondary/tasks/sshkey.yml`
- Modify: `$A/roles/homeassistant_ha_secondary/tasks/main.yml`（先頭に `sshkey.yml` を import）
- Modify: `$A/roles/homeassistant_ha_secondary/vars/main.yml`
- Modify: `$A/roles/homeassistant_ha_secondary/templates/homeassistant-failback.j2`、`homeassistant-failover.j2`、`homeassistant-sync.j2`、`sslcert-sync.j2`
- Modify: `$A/inventory/host_vars/fox.rewse.jp/ubuntu.yml`
- Test: `$A/tests/test_homeassistant_ha_secondary_ssh.py`

**Interfaces:**
- Produces: 変数 `homeassistant_ha_secondary_primary_ssh_key`（値 `/root/.ssh/id_ed25519_primary`）、タグ `homeassistant_ha_secondary_sshkey`。

- [ ] **Step 1: ansible-playbooks の worktree を作る**

Run: `cd /Volumes/ExternalHD/git/ansible-playbooks && git -P fetch -q && git worktree add .worktrees/ssh-ed25519 -b feat/ssh-ed25519 origin/main`
Expected: `HEAD is now at` が出る。

- [ ] **Step 2: 失敗するテストを書く**

```python
"""Contract tests for the secondary's SSH access to the primary."""

import pathlib
import re
import unittest

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
ROLE = REPO_ROOT / "roles" / "homeassistant_ha_secondary"
KEY = "/root/.ssh/id_ed25519_primary"
# Matches an ssh command line (`ssh \` continued, or `-e "ssh ...`), not ssh_primary.
SSH_CALL = re.compile(r'(\bssh \\\n(?:.*\\\n)*.*|"ssh [^"]*")')
EXPECTED_CALLS = {
    "homeassistant-failback.j2": 3,
    "homeassistant-failover.j2": 1,
    "homeassistant-sync.j2": 1,
    "sslcert-sync.j2": 1,
}


class PrimarySshTest(unittest.TestCase):
    def test_key_path_is_a_role_constant(self):
        values = yaml.safe_load((ROLE / "vars" / "main.yml").read_text())
        self.assertEqual(values["homeassistant_ha_secondary_primary_ssh_key"], KEY)

    def test_key_is_generated_as_ed25519_on_the_secondary(self):
        tasks = yaml.safe_load((ROLE / "tasks" / "sshkey.yml").read_text())
        (task,) = [t for t in tasks if "community.crypto.openssh_keypair" in t]
        args = task["community.crypto.openssh_keypair"]
        self.assertEqual(args["path"], "{{ homeassistant_ha_secondary_primary_ssh_key }}")
        self.assertEqual(args["type"], "ed25519")
        self.assertEqual(args["mode"], "0600")

    def test_sshkey_is_imported_first(self):
        main = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
        self.assertEqual(main[0]["ansible.builtin.import_tasks"], "sshkey.yml")
        self.assertEqual(main[0]["tags"], ["homeassistant_ha_secondary_sshkey"])

    def test_every_ssh_call_uses_the_primary_key(self):
        for name, count in EXPECTED_CALLS.items():
            calls = SSH_CALL.findall((ROLE / "templates" / name).read_text())
            with self.subTest(template=name):
                self.assertEqual(len(calls), count)
                for call in calls:
                    self.assertIn("-i [% homeassistant_ha_secondary_primary_ssh_key %]", call)
                    self.assertIn("-o IdentitiesOnly=yes", call)
                    self.assertIn("-o AddressFamily=inet", call)

    def test_primary_accepts_the_key_only_from_the_secondary(self):
        keys = yaml.safe_load(
            (REPO_ROOT / "inventory" / "host_vars" / "fox.rewse.jp" / "ubuntu.yml").read_text()
        )["ubuntu_admin_extra_authorized_keys"]
        (entry,) = [k for k in keys if k.endswith(" root@hotel")]
        self.assertTrue(entry.startswith('from="192.168.0.40",restrict ssh-ed25519 '))
```

- [ ] **Step 3: テストが失敗するのを確かめる**

Run: `cd $A && uv run --with pytest --with ansible-core pytest tests/test_homeassistant_ha_secondary_ssh.py -v`
Expected: 5 件とも FAIL（`KeyError: 'homeassistant_ha_secondary_primary_ssh_key'`、`FileNotFoundError` など）。

- [ ] **Step 4: `community.crypto` を `requirements.yml` に足す**

`collections` に `- name: community.crypto` / `version: ">=3.5.1"` を、名前の順（`community.crypto` は `community.docker` の前）で足す。

- [ ] **Step 5: 変数と `sshkey.yml` を書き、`main.yml` の先頭で import する**

`vars/main.yml` に `homeassistant_ha_secondary_primary_ssh_key: /root/.ssh/id_ed25519_primary` を、何に使う鍵かを書いたコメント付きで足す。`sshkey.yml` は 1 タスク `sshkey | Generate key for the primary`（`community.crypto.openssh_keypair`、`path`、`type: ed25519`、`comment: root@hotel`、`owner: root`、`group: root`、`mode: "0600"`）。`main.yml` の先頭に `Import sshkey tasks`（タグ `homeassistant_ha_secondary_sshkey`）を置く。

- [ ] **Step 6: 4 つのテンプレートの ssh 6 か所に 3 つのオプションを足す**

`-i [% homeassistant_ha_secondary_primary_ssh_key %] -o IdentitiesOnly=yes -o AddressFamily=inet` を、既存の `-o BatchMode=yes` と同じ並びに足す。

- [ ] **Step 7: `sshkey` タグだけを hotel に当てる**

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-secondary.yml --tags homeassistant_ha_secondary_sshkey --check --diff`、続けて `--check` なしで同じ
Expected: check で終了コード 0 と changed=1、本番で終了コード 0 と changed=1。

- [ ] **Step 8: hotel の公開鍵を fox の inventory に足す**

Run: `ssh hotel 'sudo cat /root/.ssh/id_ed25519_primary.pub'`
`inventory/host_vars/fox.rewse.jp/ubuntu.yml` の `ubuntu_admin_extra_authorized_keys` に、`from="192.168.0.40",restrict ` を前に付けた 1 行を、用途を書いたコメント付きで足す。コメント部分は `root@hotel` で終わること。

- [ ] **Step 9: テストが通るのを確かめる**

Run: `cd $A && uv run --with pytest --with ansible-core pytest tests/test_homeassistant_ha_secondary_ssh.py -v`
Expected: 5 件とも PASS。

- [ ] **Step 10: fox の tats に鍵を足し、hotel にスクリプトを当てる**

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-primary.yml --tags ubuntu_user --diff`
Expected: 終了コード 0。差分に `root@hotel` の 1 行が増える。

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-secondary.yml --tags homeassistant_ha_secondary_rsync,homeassistant_ha_secondary_failover,homeassistant_ha_secondary_sslcert --diff`
Expected: 終了コード 0。4 つのスクリプトが changed。

- [ ] **Step 11: hotel の処理が新しい鍵で動くのを確かめる**

Run: `ssh hotel 'sudo ssh -i /root/.ssh/id_ed25519_primary -o IdentitiesOnly=yes -o AddressFamily=inet -o BatchMode=yes -p 11022 tats@fox.rewse.jp "sudo -n rsync --version >/dev/null && echo ok"'`
Expected: `ok`。

Run: `ssh hotel 'sudo systemctl start homeassistant-sync.service sslcert-sync.service && systemctl is-failed homeassistant-sync.service sslcert-sync.service'`
Expected: 2 行とも `inactive`（失敗していない）。

Run: `ssh fox "sudo journalctl -u ssh --since '-5 min' --no-pager | grep 'Accepted publickey for tats from 192.168.0.40'" | tail -3`
Expected: ED25519 の鍵での受け入れが出る。

- [ ] **Step 12: lint を通してコミットする**

Run: `cd $A && git add -A requirements.yml roles/homeassistant_ha_secondary inventory/host_vars/fox.rewse.jp/ubuntu.yml tests/test_homeassistant_ha_secondary_ssh.py && uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files --show-diff-on-failure`
Expected: すべて Passed。

```bash
git commit -m "feat(homeassistant_ha_secondary): reach the primary with a dedicated key"
```

---

### Task 3: stock-price-fetcher の deploy key と orascript の HTTPS

**Files:**
- Modify: `$A/roles/zabbix_money_market/tasks/app.yml`
- Modify: `$A/roles/zabbix_money_market/vars/main.yml`
- Modify: `$A/roles/database_client/tasks/orascript.yml`
- Test: `$A/tests/test_git_checkout_keys.py`

**Interfaces:**
- Produces: 変数 `zabbix_money_market_deploy_key`（値 `/root/.ssh/id_ed25519_stock_price_fetcher`）。

- [ ] **Step 1: 失敗するテストを書く**

```python
"""Contract tests for how roles authenticate their git checkouts."""

import pathlib
import subprocess
import unittest

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MONEY = REPO_ROOT / "roles" / "zabbix_money_market"
KEY = "/root/.ssh/id_ed25519_stock_price_fetcher"


def task(path: pathlib.Path, name: str) -> dict:
    return next(t for t in yaml.safe_load(path.read_text()) if t["name"] == name)


class GitCheckoutKeyTest(unittest.TestCase):
    def test_no_role_reads_the_personal_key(self):
        tracked = subprocess.run(
            ["git", "grep", "-l", "id_rsa", "--", "roles", "inventory"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(tracked.stdout, "")

    def test_deploy_key_is_generated_as_ed25519(self):
        values = yaml.safe_load((MONEY / "vars" / "main.yml").read_text())
        self.assertEqual(values["zabbix_money_market_deploy_key"], KEY)
        args = task(MONEY / "tasks" / "app.yml", "app | Generate deploy key")[
            "community.crypto.openssh_keypair"
        ]
        self.assertEqual(args["path"], "{{ zabbix_money_market_deploy_key }}")
        self.assertEqual(args["type"], "ed25519")

    def test_checkout_uses_the_deploy_key(self):
        git = task(MONEY / "tasks" / "app.yml", "app | Check out repository")
        self.assertEqual(git["ansible.builtin.git"]["key_file"], "{{ zabbix_money_market_deploy_key }}")

    def test_checkout_skips_in_check_mode_without_the_key(self):
        git = task(MONEY / "tasks" / "app.yml", "app | Check out repository")
        when = git["when"] if isinstance(git["when"], str) else " and ".join(git["when"])
        self.assertIn("ansible_check_mode", when)
        self.assertIn("__zabbix_money_market_deploy_key", when)

    def test_orascript_is_checked_out_over_https(self):
        git = task(
            REPO_ROOT / "roles" / "database_client" / "tasks" / "orascript.yml",
            "orascript | Check out repository",
        )["ansible.builtin.git"]
        self.assertEqual(git["repo"], "https://github.com/rewse/orascript.git")
        self.assertNotIn("key_file", git)
```

- [ ] **Step 2: テストが失敗するのを確かめる**

Run: `cd $A && uv run --with pytest --with ansible-core pytest tests/test_git_checkout_keys.py -v`
Expected: 5 件とも FAIL（`test_no_role_reads_the_personal_key` は 2 ファイルを挙げて失敗する）。

- [ ] **Step 3: `zabbix_money_market` に deploy key を作るタスクを足す**

`vars/main.yml` に `zabbix_money_market_deploy_key` を足す。`app.yml` の `app | Check out repository` の前に `app | Generate deploy key`（`community.crypto.openssh_keypair`、`type: ed25519`、`comment: stock-price-fetcher@fox`、`owner: root`、`group: root`、`mode: "0600"`、`register: __zabbix_money_market_deploy_key`）を置く。checkout の `key_file` を変数に替え、`when: not ansible_check_mode or __zabbix_money_market_deploy_key is not changed` を付ける。理由（check mode では鍵が作られない）をコメントに書く。

- [ ] **Step 4: orascript の checkout を HTTPS に替える**

`repo` を `https://github.com/rewse/orascript.git` にし、`key_file` と `accept_hostkey` を消す。

- [ ] **Step 5: テストが通るのを確かめる**

Run: `cd $A && uv run --with pytest --with ansible-core pytest tests/test_git_checkout_keys.py -v`
Expected: 5 件とも PASS。

- [ ] **Step 6: check mode が失敗しないのを確かめる**

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-primary.yml --tags zabbix_money_market_app --check --diff`
Expected: 終了コード 0。`app | Generate deploy key` が changed、`app | Check out repository` が skipped。

- [ ] **Step 7: fox に鍵を作る**

deploy key は GitHub に登録する前なので、この実行は checkout で止まる。それより前のタスクは今と同じ内容で、止まっても困る状態は残らない。

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-primary.yml --tags zabbix_money_market_app --diff`
Expected: `app | Generate deploy key` が changed、`app | Check out repository` が `Permission denied (publickey)` で failed。

- [ ] **Step 8: ユーザーの確認を得て、deploy key を GitHub に登録する**

Run: `ssh fox 'sudo cat /root/.ssh/id_ed25519_stock_price_fetcher.pub' > "$RUN/stock-price-fetcher.pub" && gh repo deploy-key add "$RUN/stock-price-fetcher.pub" --repo rewse/stock-price-fetcher --title "fox (zabbix_money_market)" | cat`
Expected: 登録できた旨が出る。`--allow-write` は付けない。

- [ ] **Step 9: fox と alfa に当てる**

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-primary.yml --tags zabbix_money_market_app --diff`
Expected: 終了コード 0。

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook cloud-workstation.yml --tags database_client_orascript --diff`
Expected: 終了コード 0。`/opt/orascript` の remote が HTTPS に変わる（`ssh alfa 'git -C /opt/orascript remote get-url origin'` が `https://github.com/rewse/orascript.git`）。

- [ ] **Step 10: lint を通してコミットする**

Run: `cd $A && git add roles/zabbix_money_market roles/database_client tests/test_git_checkout_keys.py && uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files --show-diff-on-failure`
Expected: すべて Passed。

```bash
git commit -m "feat: check out repositories without the personal SSH key"
```

---

### Task 4: youth の `authorized_keys` に新しい鍵を足し、ansible-playbooks を main に入れる

**Files:**
- Modify: `$A/inventory/group_vars/darwin_personal/darwin.yml`
- Test: `$A/tests/test_darwin_sshd.py`

**Interfaces:**
- Consumes: Task 1 の `$RUN/id_ed25519.pub`。

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_darwin_sshd.py` の `SshdTest` クラスに足す:

```python
    def test_personal_mac_accepts_the_1password_key(self):
        keys = yaml.safe_load(
            (REPO_ROOT / "inventory" / "group_vars" / "darwin_personal" / "darwin.yml").read_text()
        )["darwin_sshd_authorized_keys"]
        self.assertEqual(sum(k.startswith("ssh-ed25519 ") for k in keys), 1)
```

- [ ] **Step 2: テストが失敗するのを確かめる**

Run: `cd $A && uv run --with pytest --with ansible-core pytest tests/test_darwin_sshd.py -v -k 1password`
Expected: FAIL（`0 != 1`）。

- [ ] **Step 3: `darwin_sshd_authorized_keys` に `$RUN/id_ed25519.pub` の内容を足す**

コメントは `# The 1Password SSH key, used from youth and the business Mac.`。

- [ ] **Step 4: テストが通るのを確かめる**

Run: `cd $A && uv run --with pytest --with ansible-core pytest tests/test_darwin_sshd.py -v`
Expected: すべて PASS。

- [ ] **Step 5: youth に当てる**

Run: `cd $A && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook darwin-personal.yml --tags darwin_sshd --diff`
Expected: 終了コード 0。become を求められた場合はユーザーに `-K` 付きで流してもらう。

Run: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" youth true`
Expected: 終了コード 0。

- [ ] **Step 6: コミットし、全体のテストと lint を通す**

```bash
git add inventory/group_vars/darwin_personal/darwin.yml tests/test_darwin_sshd.py
git commit -m "feat(darwin): accept the 1Password Ed25519 key on the personal Mac"
```

Run: `cd $A && uv run --with pytest --with ansible-core pytest tests && uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files --show-diff-on-failure`
Expected: すべて PASS と Passed。

- [ ] **Step 7: ユーザーの確認を得て push し、プルリクエストを作ってマージする**

issue-pr-format のスキルを読んで本文を書く。タイトルは `feat: move host automation off the personal SSH key`。マージは squash。マージ後に worktree を消す。

---

### Task 5: chezmoi でエージェント転送と HTTPS を設定する

**Files:**
- Modify: `$C/dot_config/private_1Password/private_ssh/private_agent.toml`
- Modify: `$C/private_dot_ssh/config.tmpl`
- Modify: `$C/dot_config/git/config.tmpl`
- Test: `$C/tests/test_ssh_config.py`、`$C/tests/test_ssh_key.py`（新規）

**Interfaces:**
- Consumes: Task 1 Step 4 の agent.toml の変更（このタスクで RSA のブロックを消す）。

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_ssh_config.py` に足す:

```python
MANAGED_SERVERS = ("fox", "fox.rewse.jp", "hotel", "hotel.rewse.jp", "alfa", "alfa.rewse.jp")
OTHER_HOSTS = ("github.com", "sierra", "youth", "alfa-vnc", "alfa-rewse-pg", "alfa-northwind", "example.com")


@unittest.skipUnless(SSH and shutil.which("chezmoi"), "needs ssh and chezmoi")
class SshAgentForwardingTest(unittest.TestCase):
    def render(self, chezmoi_data: dict[str, str]) -> RenderedSshConfig:
        rendered = RenderedSshConfig(chezmoi_data)
        self.addCleanup(rendered.cleanup)
        return rendered

    def test_agent_is_forwarded_only_to_the_managed_servers(self) -> None:
        rendered = self.render({"os": "darwin", "hostname": "test"})
        for host in MANAGED_SERVERS:
            with self.subTest(host=host):
                self.assertEqual(rendered.options(host, "forwardagent"), {"yes"})
        for host in OTHER_HOSTS:
            with self.subTest(host=host):
                self.assertEqual(rendered.options(host, "forwardagent"), {"no"})

    def test_linux_hosts_forward_no_agent(self) -> None:
        for hostname in ("fox", "htch-runtime"):
            rendered = self.render({"os": "linux", "hostname": hostname})
            for host in MANAGED_SERVERS:
                with self.subTest(hostname=hostname, host=host):
                    self.assertEqual(rendered.options(host, "forwardagent"), {"no"})
```

新規 `tests/test_ssh_key.py`:

```python
"""Tests for where the personal SSH key lives and how git reaches GitHub."""

import pathlib
import shutil
import subprocess
import tempfile
import tomllib
import unittest

from tests import chezmoi_template

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT_CONFIG = REPO_ROOT / "dot_config" / "git" / "config.tmpl"
AGENT = REPO_ROOT / "dot_config" / "private_1Password" / "private_ssh" / "private_agent.toml"


def insteadof(chezmoi_data: dict[str, str]) -> str:
    rendered = chezmoi_template.execute_template(GIT_CONFIG.read_text(), chezmoi_data)
    if rendered.returncode != 0:
        raise AssertionError(rendered.stderr)
    with tempfile.NamedTemporaryFile("w", suffix=".gitconfig") as config:
        config.write(rendered.stdout)
        config.flush()
        return subprocess.run(
            ["git", "config", "--file", config.name, "--get", "url.https://github.com/.insteadof"],
            capture_output=True, check=False, text=True,
        ).stdout.strip()


class SshKeyTest(unittest.TestCase):
    def test_agent_offers_only_the_ed25519_key(self) -> None:
        agent = tomllib.loads(AGENT.read_text())
        self.assertEqual(agent["ssh-keys"], [{"vault": "chezmoi", "item": "id_ed25519"}])

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_macs_reach_github_over_https(self) -> None:
        self.assertEqual(
            insteadof({"os": "darwin", "hostname": "youth", "homeDir": "/Users/test"}),
            "git@github.com:",
        )

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_linux_hosts_reach_github_over_ssh(self) -> None:
        self.assertEqual(insteadof({"os": "linux", "hostname": "fox", "homeDir": "/home/test"}), "")
```

- [ ] **Step 2: テストが失敗するのを確かめる**

Run: `cd $C && uv run python -m unittest tests.test_ssh_config tests.test_ssh_key -v`
Expected: `test_agent_is_forwarded_only_to_the_managed_servers`、`test_agent_offers_only_the_ed25519_key`、`test_macs_reach_github_over_https` が FAIL。`test_linux_hosts_forward_no_agent` と `test_linux_hosts_reach_github_over_ssh` は今の設定でも PASS する（後退を防ぐためのテスト）。

- [ ] **Step 3: agent.toml の RSA のブロックを消す**

残すのは `vault = "chezmoi"` / `item = "id_ed25519"` の 1 ブロックだけ。

- [ ] **Step 4: ssh の設定に `ForwardAgent yes` を足す**

`Host fox fox.rewse.jp`、`Host hotel hotel.rewse.jp`、`Host alfa alfa.rewse.jp` の 3 ブロックに、`{{- if eq .chezmoi.os "darwin" }}` で囲んだ `ForwardAgent yes` を足す。fox と hotel のブロックの前に、Linux のホストは Mac から転送されたエージェントで GitHub と残りのホストに入る、という趣旨のコメントを 1 つ書く。

- [ ] **Step 5: git の設定に `insteadOf` を足す**

`[credential "https://gist.github.com"]` の後に、`{{ if eq .chezmoi.os "darwin" -}}` で囲んだ `[url "https://github.com/"]` / `insteadOf = git@github.com:` を足す。Mac の GitHub は gh のトークンで認証し、画面の前に人がいなくても 1Password の承認なしに通る、という趣旨のコメントを付ける。

- [ ] **Step 6: テストが通るのを確かめる**

Run: `cd $C && uv run python -m unittest tests.test_ssh_config tests.test_ssh_key -v`
Expected: すべて PASS。

- [ ] **Step 7: youth に当てて確かめる**

Run: `chezmoi apply --source "$C" ~/.ssh/config ~/.config/git/config ~/.config/1Password/ssh/agent.toml && SSH_AUTH_SOCK=~/Library/Group\ Containers/2BUA8C4S2C.com.1password/t/agent.sock ssh-add -l`
Expected: ED25519 の 1 行だけ。

Run: `git -C "$C" ls-remote origin HEAD`
Expected: HTTPS で通り、1Password の承認が出ない。

Run: `ssh fox 'ssh -o BatchMode=yes hotel true && ssh -o BatchMode=yes alfa true && ssh -T -o BatchMode=yes git@github.com; echo exit=$?'`
Expected: youth に 1Password の承認が出て、承認後に `Hi rewse!` と `exit=1`（`ssh -T git@github.com` は成功しても 1 を返す）。

- [ ] **Step 8: iPhone から youth の Rex に入ったときの push を、ユーザーに確かめてもらう**

youth の画面をロックした状態で、iPhone の Rex から youth に入り、`git -C ~/git/chezmoi fetch && git -C ~/git/chezmoi push --dry-run` を実行してもらう。
Expected: 認証のエラーが出ない。gh がキーチェーンを読めずに失敗した場合は、ユーザーに報告して方針を相談する（spec の「確かめること」の 2 つ目）。

- [ ] **Step 9: Mac の Rex から fox の Rex サーバーに入ったときのエージェントを確かめる**

ユーザーに Mac の Rex から fox に入ってもらい、そのシェルで `ssh-add -l; echo exit=$?` を実行してもらう。
Expected: 結果をそのままユーザーに報告する。ED25519 が出れば対処は要らない。`Could not open a connection to your authentication agent` なら、`~/.ssh/rc` で固定のパスにシンボリックリンクを張る方法を提案し、入れるかどうかをユーザーに決めてもらう（入れる場合は別のタスクとして spec と plan を直す）。

- [ ] **Step 10: lint を通してコミットする**

Run: `cd $C && git add tests/test_ssh_key.py && uvx pre-commit run --all-files`
Expected: すべて Passed。

```bash
git add dot_config/private_1Password/private_ssh/private_agent.toml private_dot_ssh/config.tmpl dot_config/git/config.tmpl tests/test_ssh_config.py tests/test_ssh_key.py
git commit -m "feat(ssh): forward the 1Password agent to the servers and use HTTPS for GitHub on Macs"
```

---

### Task 6: chezmoi で `id_rsa` の配布をやめ、main に入れる

Task 2 の Step 11 と Task 3 の Step 8 が済んでから始める。

**Files:**
- Delete: `$C/private_dot_ssh/private_id_rsa.tmpl`、`$C/private_dot_ssh/id_rsa.pub.tmpl`
- Modify: `$C/.chezmoiignore`、`$C/.chezmoiremove`、`$C/AGENTS.md`（1Password の名前の例 `id_rsa` を `id_ed25519` に）
- Test: `$C/tests/test_ssh_key.py`

- [ ] **Step 1: 失敗するテストを書く**

`tests/test_ssh_key.py` に足す:

```python
def rendered_lines(name: str, chezmoi_data: dict[str, str]) -> list[str]:
    rendered = chezmoi_template.execute_template((REPO_ROOT / name).read_text(), chezmoi_data)
    if rendered.returncode != 0:
        raise AssertionError(rendered.stderr)
    return rendered.stdout.splitlines()


KEY_FILES = (".ssh/id_rsa", ".ssh/id_rsa.pub")


class PersonalKeyFileTest(unittest.TestCase):
    def test_no_source_writes_the_private_key(self) -> None:
        self.assertFalse((REPO_ROOT / "private_dot_ssh" / "private_id_rsa.tmpl").exists())
        self.assertFalse((REPO_ROOT / "private_dot_ssh" / "id_rsa.pub.tmpl").exists())

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_linux_hosts_remove_the_deployed_key_files(self) -> None:
        for hostname in ("fox", "htch-runtime"):
            lines = rendered_lines(".chezmoiremove", {"os": "linux", "hostname": hostname, "homeDir": "/home/test"})
            for path in KEY_FILES:
                with self.subTest(hostname=hostname, path=path):
                    self.assertIn(path, lines)

    @unittest.skipUnless(shutil.which("chezmoi"), "needs chezmoi")
    def test_macs_keep_their_local_key_files(self) -> None:
        data = {"os": "darwin", "hostname": "youth", "homeDir": "/Users/test"}
        for name in (".chezmoiremove", ".chezmoiignore"):
            lines = rendered_lines(name, data)
            for path in KEY_FILES:
                with self.subTest(name=name, path=path):
                    self.assertNotIn(path, lines)
```

- [ ] **Step 2: テストが失敗するのを確かめる**

Run: `cd $C && uv run python -m unittest tests.test_ssh_key -v`
Expected: `test_no_source_writes_the_private_key`、`test_linux_hosts_remove_the_deployed_key_files`、`test_macs_keep_their_local_key_files`（`.chezmoiignore` の subTest）が FAIL。

- [ ] **Step 3: 2 つのテンプレートを消し、`.chezmoiignore` の 2 行を消す**

Run: `cd $C && git rm -q private_dot_ssh/private_id_rsa.tmpl private_dot_ssh/id_rsa.pub.tmpl`

- [ ] **Step 4: `.chezmoiremove` に 2 行を足す**

`{{- if ne .chezmoi.os "darwin" }}` で囲み、`# Linux hosts borrow the 1Password key from the Macs by agent forwarding. The Macs keep their own local key files.` という趣旨のコメントを付ける。

- [ ] **Step 5: AGENTS.md の名前の例を直す**

`` `id_rsa` have no meaningful System `` を `` `id_ed25519` have no meaningful System `` にする。

- [ ] **Step 6: テストが通るのを確かめる**

Run: `cd $C && uv run python -m unittest discover -s tests`
Expected: すべて OK。

- [ ] **Step 7: lint を通してコミットする**

Run: `cd $C && uvx pre-commit run --all-files`
Expected: すべて Passed。

```bash
git add .chezmoiignore .chezmoiremove AGENTS.md tests/test_ssh_key.py
git commit -m "feat(ssh): stop deploying the personal private key to Linux hosts"
```

- [ ] **Step 8: ユーザーの確認を得て push し、プルリクエストを作ってマージする**

push の前に、spec と plan を `docs/superpowers/archive/specs/` と `docs/superpowers/archive/plans/` に移すコミット（`docs: archive the SSH key migration spec and plan`）をブランチに足す。squash でマージのコミットに入る。issue-pr-format のスキルを読んで本文を書く。タイトルは `feat(ssh): move to an Ed25519 key in the 1Password agent`。以後の Task 7 と Task 8 は、移した先の plan で進める。

---

### Task 7: 各ホストに反映し、全部の経路を確かめる

**Files:** なし

- [ ] **Step 1: youth に反映する**

Run: `chezmoi update && chezmoi -P diff ~/.ssh ~/.config/git/config ~/.config/1Password/ssh/agent.toml`
Expected: diff が空。`ls ~/.ssh/id_rsa` の有無は Task 7 の前と変わらない。

- [ ] **Step 2: fox、hotel、alfa の tats と root に反映する**

Run（ホストごと）: `ssh <host> 'chezmoi update && sudo -i chezmoi update; ls ~/.ssh/id_rsa ~/.ssh/id_rsa.pub; sudo ls /root/.ssh/id_rsa /root/.ssh/id_rsa.pub'`
Expected: 4 つの `ls` がすべて `No such file or directory`。1Password の読み込みで失敗した場合は、ユーザーに報告して反映してもらう。

- [ ] **Step 3: htch-runtime と corporate Mac への反映をユーザーに頼む**

htch-runtime で `chezmoi update` のあと `ls ~/.ssh/id_rsa` が `No such file or directory` になること、corporate Mac で `chezmoi update` のあと `ssh-add -l`（1Password のソケット）が ED25519 の 1 行になることを確かめてもらう。

- [ ] **Step 4: Mac から入った先の経路を確かめる**

Run: `ssh fox 'ssh -o BatchMode=yes hotel true && ssh -o BatchMode=yes alfa true && echo hops-ok; ssh -T -o BatchMode=yes git@github.com 2>&1 | head -1'`、同じく `ssh hotel '...fox と alfa...'`、`ssh alfa '...fox と hotel...'`
Expected: 3 台とも `hops-ok` と `Hi rewse!` が出る（承認は youth に出る）。

- [ ] **Step 5: 人のいない処理を確かめる**

Run: `ssh hotel 'systemctl list-timers homeassistant-sync.timer sslcert-sync.timer homeassistant-failover.timer --no-pager; systemctl is-failed homeassistant-sync.service sslcert-sync.service homeassistant-failover.service'`
Expected: 次回の実行が予定されていて、3 行とも `inactive`。

ルートの clone はほかのセッションが使っていることがあるので、origin/main を detached の worktree に出して流す。

Run: `cd /Volumes/ExternalHD/git/ansible-playbooks && git -P fetch -q && git worktree add --detach .worktrees/apply-ssh-ed25519 origin/main && cd .worktrees/apply-ssh-ed25519 && direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-primary.yml --tags zabbix_money_market_app --check --diff`
Expected: 終了コード 0、changed=0。確かめたら `git worktree remove .worktrees/apply-ssh-ed25519` で消す。Task 8 の playbook もこの方法で流す。

---

### Task 8: RSA 鍵を外す

Task 7 がすべて済んでから始める。

**Files:** なし

- [ ] **Step 1: fox、hotel、alfa の ubuntu から RSA 鍵を外す**

各ホストの `/home/ubuntu/.ssh/authorized_keys` から、`$RUN` に控えた RSA 公開鍵（`op read "op://chezmoi/id_rsa/public key"`）と同じ行を消す。既存のセッションを 1 本開いたまま行う。

Run（ホストごと）: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" -l ubuntu <host> true`
Expected: 終了コード 0。

- [ ] **Step 2: tats に反映する**

Run: Task 7 Step 5 と同じ detached の worktree で `direnv exec /Volumes/ExternalHD/git/ansible-playbooks ansible-playbook home-primary.yml --tags ubuntu_user --diff`、同じく `home-secondary.yml` と `cloud-workstation.yml`
Expected: 3 つとも終了コード 0。差分は RSA の 1 行が消えるだけ。

- [ ] **Step 3: youth の `authorized_keys` から RSA 鍵の行を消す**

Run: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" youth true`
Expected: 終了コード 0。

- [ ] **Step 4: sierra と alfa の root から RSA 鍵を外し、ユーザーに GitHub の RSA 鍵を消してもらう**

既存のセッションを 1 本開いたまま、sierra の `/root/.ssh/authorized_keys` から RSA 鍵の行を消す。alfa の `/root/.ssh/authorized_keys` にある RSA 鍵の行（cloud-init が置いた、ubuntu でログインするよう促す `command=` 付きの行）も消す。GitHub の Settings > SSH and GPG keys の RSA 鍵は、ユーザーに消してもらう。

Run: `ssh -o IdentitiesOnly=yes -i "$RUN/id_ed25519.pub" sierra true && ssh -T git@github.com`
Expected: sierra は終了コード 0、GitHub は `Hi rewse!`。

- [ ] **Step 5: 控えのファイルを消し、ユーザーに 1Password の `id_rsa` をアーカイブしてもらう**

`$RUN` が再起動などで消えていたら、`mktemp -d /tmp/ssh-ed25519.XXXXXX` で作り直し、`op read "op://chezmoi/id_ed25519/public key"` で公開鍵を書き直す。

Run（fox、hotel、alfa）: `ssh <host> 'sudo rm /home/ubuntu/.ssh/authorized_keys.rsa-migration'`、`ssh sierra 'rm /root/.ssh/authorized_keys.rsa-migration'`、`command rm -r "$RUN"`
Expected: どれも終了コード 0。
