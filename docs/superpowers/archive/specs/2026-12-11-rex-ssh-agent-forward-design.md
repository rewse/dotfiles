# Rex の SSH エージェント転送をパレットとショートカットから始める

## 目的

会社の Mac の Rex から自宅の Mac のセッションを操作していると、自宅の Mac で ssh や ansible が 1Password に求める承認ダイアログが自宅の Mac の画面に出てしまい、承認できない。`rex -S <server> forward ssh-agent -s <session> --agent <1Password のソケット>` を手で実行すれば会社の Mac の 1Password を転送できるが、毎回このコマンドを打つのは手間なので、Rex のコマンドパレットとショートカットキーから始められるようにする。

## ゴールとしないこと

- ゴール: フォーカスしているセッションへの転送を、パレットの項目とショートカットキーで始め、パレットの項目で止められること。転送中のターミナルでは、ssh、git、ansible が追加のオプションなしで転送された鍵を使うこと。
- しないこと: リモートのセッションを開いたときに自動で転送を始めること。iPhone 版の Rex への対応（iOS 版はアクションをセッション側のサーバーで実行するので、手元の 1Password を転送できない）。
- 失敗とみなすこと: 転送していないときの ssh の動作が今と変わること。Terminal.app を使う手順に頼ること。

## 制約

- Rex for Mac は、フォーカスしているセッションがリモートでも、手元の設定ファイルにあるアクションを手元で実行する。したがってアクションは会社の Mac の 1Password を転送する。
- アクションには 30 秒の制限があり、戻ると起動したコマンドは止められる。`rex.exec.start` に `detach = true` を付けたものだけが残る。
- `rex forward ssh-agent` はセッションごとに転送をひとつ持ち、新しく始めたものが古いものを置き換える。止めるとターミナルはサーバー側の Mac のエージェントに戻る。
- `~/.ssh/config` の `Host *` は `IdentityAgent` を 1Password のソケットに固定している。ssh は最初に読んだ値を使うので、転送中でもこの指定が `SSH_AUTH_SOCK` より優先される。

## 検討した方法

- 手動で始めるアクション（採用）: パレットとショートカットから始め、パレットから止める。転送する範囲と期間を利用者が決められる。
- リモートのセッションを開いたら自動で始める: 手間はなくなるが、意図しないセッションにも鍵が渡る。利用者が採らないと決めた。
- シェルの関数やエイリアス: Rex の外でも使えるが、セッション ID を自分で調べる必要があり、パレットやショートカットから使えない。

## 設計

両方の Mac に入る `.chezmoitemplates/rex-init.lua` に、二つのアクションを足す。`dot_config/rex/modify_init.lua.tmpl` がこれを `init.lua` に描画する。

- 「Forward SSH Agent to This Session」: `ctx.session_id` と `ctx.server` から `rex [-S <ctx.server>] forward ssh-agent -s <ctx.session_id> --agent "$HOME/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"` を組み立て、`rex.exec.start(..., { detach = true })` で起動する。`ctx.server` がない手元のセッションでは `-S` を省く。ショートカットは ⌥⌘A（`alt+cmd+a`）にする。Rex for Mac の標準ショートカットとはかぶらない。
- 「Stop SSH Agent Forward」: `rex forward ls` でそのセッションの転送を探し、`rex forward close` で閉じる。ショートカットは付けない。

`private_dot_ssh/private_config.tmpl` の macOS の部分で、`Host *` より前に次を足す。

```
Match exec "case \"$SSH_AUTH_SOCK\" in */rex/agent/*) ssh-add -l >/dev/null 2>&1 ;; *) exit 1 ;; esac"
  IdentityAgent SSH_AUTH_SOCK
```

`SSH_AUTH_SOCK` が Rex のターミナル専用のソケット（`~/Library/Application Support/rex/agent/...`）を指し、しかもそのエージェントが鍵を持っているときだけ、そのエージェントを使う。転送していない Rex のターミナルでは Rex のソケットが鍵を持たないので、今までどおり `Host *` の 1Password を使う。Rex の外（ほかのターミナル、IDE、launchd のジョブなど）では、macOS の標準のエージェントに鍵が入っていても条件に合わないので、動作は変わらない。ソケットの場所で絞るのは設計者の判断で、会社の Mac では社内のツールが標準のエージェントに鍵や証明書を入れることがあるためである。両方の Mac に同じ設定を入れる。

## 注意点

転送中は、どのホストへの ssh も会社の Mac の 1Password の鍵だけを使い、自宅の Mac の 1Password には戻らない。会社の Mac の 1Password には自宅の Mac から使うすべての鍵が入っているので、これで困らない。

会社の Mac で一度承認すると、1Password はロックされるまで承認を記憶する。そのため転送中は、自宅の Mac で同じユーザーとして動くプロセスならどれでも、新しい承認なしでこの鍵を使える。使い終わったら停止アクションで閉じる。

## 実装で確かめること

- `ctx.server` の値がそのまま `rex -S` に渡せるか。渡せなければ変換する。
- アクションから起動した転送でも、1Password の承認ダイアログが会社の Mac の画面に出るか。
- 停止アクションで閉じたとき、detach で起動した `rex forward ssh-agent` のプロセスが終わるか。終わらなければ停止アクションでプロセスも止める。
- 転送中のターミナルの `SSH_AUTH_SOCK` が Rex のソケットのパスのままか。変わるなら `case` のパターンを合わせる。
- `ssh-add -l` の終了コード（鍵あり 0、鍵なし 1、接続できない 2）と、`Match exec` の動作。転送が orphaned のとき `ssh-add -l` が待たされずにすぐ失敗するか。
- テストは `tests/test_rex_init.py` と `tests/test_ssh_config.py` に足す。
