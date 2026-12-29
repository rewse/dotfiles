# gnucash スキルを dotfiles の自作スキルにする

## 目的

`gnucash` スキル（GnuCash の PostgreSQL データベースへの接続、照会、手書きの変更）は、いま `rewse/gnucash-import-agent` リポジトリの `.agents/skills/gnucash/` にあり、`run_install-skills.sh` の `install_skills rewse/gnucash-import-agent gnucash` で各ホストに配っている。そのリポジトリは `rewse/finance` に改名してプライベートにし、金融関連のスキルを clone の中だけで使うリポジトリにする。プライベートになると `install_skills` は認証なしで取得できなくなり、gnucash スキルはそのリポジトリ以外（どのディレクトリからでも）で使うためのものなので、置き場所として合わない。

そこで gnucash スキルを dotfiles の自作スキルに移し、chezmoi で直接配る。finance 側の `gnucash-import` スキルは、インストールされた gnucash スキルを前提として使う（finance 側の変更は別の作業で行う）。

## ゴール

- `dot_agents/skills/gnucash/` に、いまの gnucash スキル（`SKILL.md`、`references/queries.md`、`references/schema.md`、`scripts/rollback_copy.py`）を内容を変えずに置き、`~/.agents/skills/gnucash` に配る。
- Claude と Kiro から読めるように、ほかの自作スキルと同じディレクトリのシンボリックリンクを足す。
- gnucash スキルのテスト（SKILL.md の psql コマンドの検査、`rollback_copy.py` の回帰テスト）を dotfiles の `tests/` に移し、dotfiles の検証手順（`uv run python -m unittest discover -s tests`）で回す。
- `run_install-skills.sh` から `install_skills rewse/gnucash-import-agent gnucash` とそのコメントを消す。

## 非ゴール

- gnucash スキルの中身（手順、安全ルール、クエリ）の変更。移動だけにする。
- finance 側（gnucash-import の参照の書き換え、`.agents/skills/gnucash/` と gnucash 用テストの削除）。この作業のマージ後、finance の再構成の作業で行う。
- リポジトリの改名とプライベート化、rewse/actions と security-findings の参照の更新。

## アンチゴール

- 移行の途中で、どのホストにも gnucash スキルがない状態を作ること。`install_skills` の削除と自作スキルの追加は同じコミットに入れ、`chezmoi apply` 一回で入れ替わるようにする。
- テストの実行で `dot_agents/skills/gnucash/scripts/__pycache__` のような生成物が source に残り、`chezmoi apply` で配られること。

## 制約

- dotfiles は公開リポジトリ。gnucash スキルはもともと公開リポジトリにあり、同じ内容を移すだけなので、公開範囲は変わらない。新しく書く spec、plan、コミットメッセージ、テストには配備先の詳細（ホスト名、エンドポイント、個人の勘定名）を書かない。
- dotfiles の AGENTS.md の Agent assets の決まりに従う：自作スキルは `dot_agents/skills/<name>/SKILL.md` に書き、Claude と Kiro にディレクトリのシンボリックリンクを足す。Codex は `$HOME/.agents/skills` を直接読むので何もしない。
- 既存の自作スキルのリンクは `dot_claude/skills/symlink_<name>.tmpl` と `private_dot_kiro/skills/symlink_<name>.tmpl` で、中身は `{{ .chezmoi.homeDir }}/.agents/skills/<name>`。
- `install_skills` で入れた外部スキルは `~/.agents/skills/gnucash` に実体があり、Claude と Kiro のリンクは skills CLI が作ったものかもしれない。chezmoi が同じパスに書くとき、既存のディレクトリやリンクとぶつからないことを確かめる。
- gnucash のテストは finance 側の `tests/skill_docs.py`（SKILL.md から psql コマンドを取り出す補助関数）を使っている。dotfiles に移すときはこの補助関数も一緒に移す。
- 検証は dotfiles の AGENTS.md の Validation に従う（`uvx pre-commit run --all-files` と `uv run python -m unittest discover -s tests`）。

## 方式の検討

| 方式 | 内容 | 長所 | 短所 |
|---|---|---|---|
| A. dotfiles の自作スキルにする（採用） | `dot_agents/skills/gnucash/` に置き、chezmoi で配る | 認証なしで全ホストに配れる。ほかの自作スキルと同じ扱い。公開範囲は今と同じ | テストを dotfiles に移す必要がある |
| B. finance に残し、`install_skills` で認証付きで取得する | プライベートの finance から gh の認証で取る | ファイルを動かさない | 各ホストで gh の認証が要る。clone の中だけで使うという finance の方針と合わない |
| C. 新しい公開リポジトリ `rewse/skills` を作る | 共有スキル用のリポジトリを足す | finance と dotfiles の両方から独立 | ユーザーが不要と判断した |

ユーザーは A を選んだ。

## 決まったこと

- 置き場所は `dot_agents/skills/gnucash/`。スキル名は `gnucash` のまま。
- Claude と Kiro のリンクはほかの自作スキルと同じ形式で足す。
- テストは dotfiles の `tests/` に移す。
- `run_install-skills.sh` の `install_skills rewse/gnucash-import-agent gnucash` とそのコメントを消す。

## ビルダーに任せること

- テストのファイル名と、補助関数を dotfiles のテストからどう読み込むか。
- テストが `rollback_copy.py` を読み込むときにバイトコードを書かないようにする方法（`sys.dont_write_bytecode` など）。
- 既存の `~/.agents/skills/gnucash`（skills CLI がインストールしたもの）から chezmoi 管理への切り替えで、手作業が要るかどうかの確認と、要るならその手順を PR の After merge に書くこと。
