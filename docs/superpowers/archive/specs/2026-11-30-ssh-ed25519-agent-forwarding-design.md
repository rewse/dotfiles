# SSH 鍵を Ed25519 に替え、Linux ホストから秘密鍵をなくす

## 目的

今の SSH 鍵は 2048 ビットの RSA で、1Password の `chezmoi` 金庫のアイテム `id_rsa` に入っている。RSA-2048 の強さは 112 ビット相当で、NIST IR 8547 の移行案では 2030 年に非推奨、2035 年に使用不可になる。今すぐ破られる大きさではないが、移すなら手間の小さいうちがよい。

もう一つの理由は秘密鍵の置き場所である。`private_dot_ssh/private_id_rsa.tmpl` が秘密鍵を `~/.ssh/id_rsa` に書き出し、`.chezmoiignore` は darwin でだけこれを除外している。そのため chezmoi を適用した Linux ホストすべてに同じ秘密鍵が置かれる。fox、hotel、alfa では ansible の `chezmoi` ロールが root と tats の両方で `chezmoi init` するので、各ホストに 2 か所ずつある。htch-runtime（Muse の実行環境）でも chezmoi が動いているので、そこにも置かれているはずである。中を確かめられないため確定はしていない。どれか 1 台から漏れれば、GitHub にも、すべてのホスト間 SSH にも入れる。

Mac（youth と corporate Mac）は今も 1Password の SSH エージェントだけで鍵を使っており、秘密鍵のファイルはない。

## ゴール

- 1Password に Ed25519 の SSH 鍵を新しく作り、youth と corporate Mac は 1Password のエージェント経由でそれを使う。
- fox、hotel、alfa、htch-runtime から、個人の秘密鍵のファイル（`~/.ssh/id_rsa` と `~/.ssh/id_rsa.pub`）がなくなる。root と tats の両方で消える。
- youth か corporate Mac から fox、hotel、alfa のどれかに入ったとき、転送したエージェントで次のことができる。
  - そのホストから GitHub へ push する。
  - そのホストの tats から、残りの 2 台の tats へ SSH する。
- hotel の root が fox へ自動で入る処理（`homeassistant-sync`、`sslcert-sync`、`homeassistant-failover`、`homeassistant-failback`）が、hotel 専用の鍵で動き続ける。
- Ansible が fox で private の `rewse/stock-price-fetcher` を checkout する処理が、このリポジトリ専用の読み取り専用の deploy key で動き続ける。alfa で public の `rewse/orascript` を checkout する処理は HTTPS で動き続ける。
- youth と corporate Mac の GitHub への fetch と push は HTTPS になり、gh のトークンで認証する。そのため iPhone から youth の Rex サーバーに入ったときも、youth の画面で 1Password を承認せずに push できる。
- 古い RSA 鍵は、新しい鍵で全部の経路が動くのを確かめてから、登録先からすべて外す。

## 対象外

- iPhone や iPad の Rex から fox に入ったときの push とホスト間 SSH。どちらもできなくてよい。
- 2 段の SSH（例: fox から alfa に入り、さらに hotel に入る）。Linux 側の ssh ではエージェントを転送しない。
- htch-runtime から fox と hotel への SSH。Muse は `muse` アカウントに `/home/hatch/.ssh/id_ed25519` で入っており、`ssh/config.tmpl` の htch-runtime 用の分岐もそのまま残す。この経路は今回の作業で変わらない。
- 耐量子の署名鍵。OpenSSH にまだない。
- セキュリティキーの鍵（`ed25519-sk`）。1Password のエージェントでは扱えない。
- コミット署名。今は使っていない。
- corporate Mac の GitLab（`ssh.gitlab.aws.dev`）。`~/.ssh/id_ecdsa` を使っており、関係しない。

## 避けたいこと

- 移行の途中で fox、hotel、alfa、sierra に入れなくなること。新しい鍵を足して動くのを確かめてから古い鍵を外し、作業中は既存の SSH セッションを 1 本開いたままにする。
- Ansible がホストに接続できなくなること。home-primary、home-secondary、cloud-workstation の各 playbook は `remote_user: ubuntu` で接続するので、ubuntu の `authorized_keys` には新しい鍵が必ず要る。
- hotel の自動処理が fox に入れなくなること。とくに `homeassistant-failover` は、fox に SSH できないと fox を「届かない」と判断する。hotel 専用の鍵で動くのを確かめるまで、chezmoi で `id_rsa` を消さない。
- Mac の手元にある `~/.ssh/id_rsa` を chezmoi が消すこと。`.chezmoiremove` に書く消去の指定は、darwin では効かないようにする。
- 転送したエージェントを、管理の外にあるホストへ渡すこと。`ForwardAgent yes` は fox、hotel、alfa にだけ付け、`Host *` には付けない。

## 制約

- chezmoi と ansible-playbooks のリポジトリはどちらも公開されている。新しい 1Password アイテムの ID や公開鍵の値を spec や plan、コミットメッセージに書かない。ホスト名はどちらのリポジトリにもすでに出ているので、そのまま使ってよい。
- 1Password のエージェントは、鍵を使うたびに Mac の画面で承認を求める。
- fox、hotel、alfa の tats の `authorized_keys` は、ansible の ubuntu ロール（`user` コンポーネント）が `/home/ubuntu/.ssh/authorized_keys` をコピーし、`ubuntu_admin_extra_authorized_keys` を続けて書いたものである。ubuntu の `authorized_keys` はリポジトリの管理外にある。
- alfa はインターネットから直接入れず、家の外からは Session Manager を経由する（`ssh/config.tmpl` の `Match host alfa.rewse.jp`）。
- sierra（UDM）には root で入る。鍵は手で置いた `/root/.ssh/authorized_keys` にあり、ファームウェアの更新をまたいで残っている。
- youth の `authorized_keys` には、ansible の `darwin_sshd_authorized_keys`（`inventory/group_vars/darwin_personal/darwin.yml`）で Rex の鍵が足されている。今ある RSA の鍵はこの変数の外で入っている。
- hotel の自動処理は fox で sudo も使う（`homeassistant-failback`）。そのため fox 側で `command=` を使って実行できるコマンドまで絞ることはできない。
- ホスト上の処理は Ansible で管理されており、Ansible の外で入れた cron やスクリプトはない（ユーザーに確認済み）。

## 考えた方法

fox、hotel、alfa に鍵を持たせる方法を 3 つ比べ、C を選んだ。

- A. ホストごとに鍵を作る。各ホストでそれぞれ Ed25519 の鍵を作り、秘密鍵をそのホストの外に出さない。漏れたときの影響はそのホストに限られる。GitHub に登録する鍵が増え、ホスト同士の `authorized_keys` にも互いの鍵を足す必要がある。
- B. 共通の鍵を chezmoi で配る。今のやり方で、鍵を Ed25519 に替えるだけである。作業はいちばん少ないが、1 台から漏れると全部に入れる状態が続く。
- C. エージェントを転送する。Mac から入るときに 1Password のエージェントを転送し、各ホストには個人の秘密鍵を置かない。Mac から接続している間しか鍵を使えず、転送先の root は転送中の鍵を使える。

fox、hotel、alfa には直接ログインせず、必ず youth か corporate Mac から SSH で入るので、C の「接続している間しか使えない」は対話の作業では問題にならない。転送先の root が鍵を使おうとしても、1Password の承認が Mac に出るので気づける。C を選んだ。

人のいないときに動く処理は 2 つあり、C では動かない。この 2 つにだけ用途を絞った鍵を置く。

- hotel の root から fox への自動 SSH には、hotel 上で Ansible が作る専用の鍵を使う。秘密鍵は hotel の外に出さず、1Password にも入れない。fox 側では接続元を hotel に絞る。
- fox での `rewse/stock-price-fetcher` の checkout には、fox 上で作る読み取り専用の deploy key を使う。fine-grained PAT も考えたが、期限が来るたびに更新が要るのでやめた。権限がこのリポジトリの読み取りだけなので、この鍵をホストに置くことは「個人の秘密鍵を置かない」というゴールに反しないものとして扱う。

iPhone から youth の Rex サーバーに入ったときに push できないのは、youth の画面で 1Password を承認する人がいないためである。youth と corporate Mac の GitHub は HTTPS に回し、gh のトークンで認証することにした。youth には gh のトークンがキーチェーンに入っており、`dot_config/git/config.tmpl` にも `credential "https://github.com"` の helper がすでにある。fetch にも SSH の認証が要るので、`pushInsteadOf` ではなく `insteadOf` を使う。

## 決めたこと

### 1Password

- `chezmoi` 金庫に SSH Key アイテムを作り、Ed25519 で生成する。名前は既存の `id_rsa` にならい `id_ed25519` とする。
- `dot_config/private_1Password/private_ssh/private_agent.toml` のエージェントに載せる鍵を `id_ed25519` に替える。
- 古い `id_rsa` アイテムは、すべての登録先から RSA 鍵を外したあとでアーカイブする。

### chezmoi

- `private_dot_ssh/private_id_rsa.tmpl` と `private_dot_ssh/id_rsa.pub.tmpl` を消す。
- `.chezmoiignore` の darwin 用の `.ssh/id_rsa` と `.ssh/id_rsa.pub` を消す。
- `.chezmoiremove` に `.ssh/id_rsa` と `.ssh/id_rsa.pub` を足す。darwin では出力しないようにテンプレートで囲み、理由をコメントに書く。
- `private_dot_ssh/config.tmpl` の `Host fox fox.rewse.jp`、`Host hotel hotel.rewse.jp`、`Host alfa alfa.rewse.jp` に、darwin のときだけ `ForwardAgent yes` を足す。alfa のトンネル用の別名（`alfa-vnc` など）には足さない。
- `dot_config/git/config.tmpl` に、darwin のときだけ `url "https://github.com/"` の `insteadOf = git@github.com:` を足す。
- 変更に合わせて `tests/` にテストを足す。

### ansible-playbooks

- `homeassistant_ha_secondary` ロールで、hotel の root 用の Ed25519 鍵を hotel 上に作る（`community.crypto.openssh_keypair`）。`homeassistant-sync`、`sslcert-sync`、`homeassistant-failover`、`homeassistant-failback` の `ssh` には `-i` でこの鍵を明示する。
- その公開鍵を、fox の `ubuntu_admin_extra_authorized_keys`（`inventory/host_vars/fox.rewse.jp/ubuntu.yml`）に足す。`from="<hotel のアドレス>",no-agent-forwarding,no-port-forwarding,no-pty` を付ける。
- `zabbix_money_market` ロールで、stock-price-fetcher の読み取り専用の deploy key を fox 上に作り、`app | Check out repository` の `key_file` をこの鍵に替える。公開鍵は GitHub のリポジトリの Deploy keys に手で登録する（書き込みは許可しない）。
- `database_client` ロールの `orascript` の checkout を `https://github.com/rewse/orascript.git` に替え、`key_file` を消す。
- youth の `darwin_sshd_authorized_keys` に新しい公開鍵を足す。

変更が複数のコミットになるので、ansible-playbooks でもブランチを切り、プルリクエストで main に入れる。

### 鍵の登録先

新しい鍵を次の場所に足し、動くのを確かめてから RSA 鍵を外す。

| 登録先 | 足す方法 | 外す方法 |
|---|---|---|
| GitHub（認証用） | Settings の SSH keys に手で登録する | 同じ画面で RSA 鍵を消す |
| fox、hotel、alfa の ubuntu | `/home/ubuntu/.ssh/authorized_keys` に手で足す | 同じファイルから RSA 鍵の行を手で消す |
| fox、hotel、alfa の tats | ubuntu の分を直したあと、ubuntu ロールの `ubuntu_user` タグで各 playbook を流す | 同じ |
| sierra の root | `/root/.ssh/authorized_keys` に手で足す | 同じファイルから RSA 鍵の行を手で消す |
| alfa の root | なし（cloud-init が置いた、ubuntu でのログインを促す行だけがある） | RSA 鍵の行を手で消す |
| youth の tats | ansible-playbooks の `darwin_sshd_authorized_keys` に足して、`darwin_sshd` タグで流す | `~/.ssh/authorized_keys` から RSA 鍵の行を手で消す |

## 確かめること

次のことは、今の時点では確かめられていない。plan の早い段階で確かめ、結果によって方針を見直す。

- 転送したエージェントへの要求でも、1Password が Mac で承認を求めること。
- 画面をロックした youth の Rex サーバーの中から、gh がキーチェーンのトークンを読めること。読めなければ、iPhone から youth で push する部分だけ別の方法を考える。
- corporate Mac の gh が github.com にログインしていること。していないと `insteadOf` で GitHub への push が通らなくなるので、先にログインする。
- Mac の Rex クライアントから fox、hotel、alfa の Rex サーバーに入ったとき、その中のシェルからエージェントを使えるかどうか。Rex は `ssh -L` で Rex サーバーのソケットを転送し、シェルは systemd のユーザーサービスとして動く Rex サーバーが起動する。SSH の接続についてくる `SSH_AUTH_SOCK` は、そのままではシェルに届かない。
- htch-runtime に `~/.ssh/id_rsa` が実際にあるかどうか。あれば、chezmoi の適用で消えたことを確かめる。

## 確かめた結果

実装の途中で次のことを確かめた。

- 1Password が承認を覚えている間は、転送したエージェントへの要求で Mac に承認が出ない。そのため、Mac から入っている間に転送先の root が鍵を使っても気づけない。ユーザーはこれを受け入れ、承認の設定は変えないことにした。ホストに置いた秘密鍵が漏れると全部に入れる状態をなくす、という目的はこれと関係なく満たされる。
- 画面をロックした youth の Rex サーバーの中から、承認なしで HTTPS の push が通る。
- corporate Mac の gh は github.com にログインしている。
- Mac の Rex クライアントから入った fox の Rex サーバーのシェルでも、転送したエージェントの鍵が見える。`~/.ssh/rc` の対処は要らない。
- sierra の鍵は UniFi の設定ではなく、手で置いた `/root/.ssh/authorized_keys` に入っている。
- fox の root のログインシェルが `/etc/passwd` で相対パスの `zsh` になっており、Rex が置く `/etc/ssh/ssh_config.d/50-rex.conf` の `Match exec` と重なって、root の ssh がすべて失敗していた。chezmoi が保守するのは zsh の設定だけなので、ユーザーの判断で fox、hotel、alfa の root のシェルを ubuntu ロールで `/usr/bin/zsh` にそろえた。

## 作る人に任せること

- テストの書き方と、テストのファイルの分け方。
- `.chezmoiremove` のテンプレートの具体的な書き方。
- hotel の root 用の鍵と deploy key の置き場所、ファイル名、変数名。この repository の規約（変数の接頭辞、`vars/main.yml` と inventory の使い分け）に従う。
- `from=` に書く hotel のアドレスの取り方（`networks` や inventory から引くか、固定で書くか）。
- Rex サーバーの中のシェルからエージェントが使えなかった場合の扱い。`~/.ssh/rc` で固定のパスにシンボリックリンクを張り、Linux のシェルでは `SSH_AUTH_SOCK` をそのパスに向ける、という方法がある。使うかどうかは確かめた結果を見て決め、ユーザーに確認してから入れる。
- 作業の順番。ただし、新しい鍵を足して確かめる前に古い鍵を外さないこと。hotel の自動処理と stock-price-fetcher の checkout が新しい鍵で動くのを確かめる前に、chezmoi で `id_rsa` を消さないこと。
