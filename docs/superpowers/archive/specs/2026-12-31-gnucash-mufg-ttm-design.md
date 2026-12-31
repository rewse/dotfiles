# gnucash スキルへの MUFG TTM 取得スクリプト追加（短い設計）

## 目的

finance の annual-income スキルにある MUFG（三菱 UFJ リサーチ＆コンサルティング）の TTM 取得を gnucash スキルへ移し、外貨経費の円換算など他のスキルからも使えるようにする。gnucash スキルは dotfiles から全スキルの共通基盤として配られるため、置き場所として適する。

## ゴールと非ゴール

- ゴール: 任意の通貨コードと日付を受け取り、その日の TTM（1 通貨単位あたりの円）を返すスクリプト。公表のない日は直前の公表日へ最大 7 日遡る。
- 非ゴール: GnuCash の `prices` への書き込み、TTS/TTB の取得、MURC が公表しない通貨（TWD、MOP など）の代替取得。

## 方式

1. 全通貨に対応する（ユーザーが選択）。通貨は `--currency` で指定する。
2. USD だけのまま移す。外貨経費に使う時点で再度改修が要るため見送った。

## 設計

- `dot_agents/skills/gnucash/scripts/mufg_ttm.py`（標準ライブラリのみ）。CLI は `python3 mufg_ttm.py --currency CODE DATE [DATE ...]`。出力は 1 日 1 行、`DATE\tRATE_DATE\tTTM` のタブ区切り（annual-income の `total --rates` の入力形式と同じ）。
- 取得先は `https://www.murc-kawasesouba.jp/fx/past_3month_result.php?y=YYYY&m=M&d=D`（ゼロ埋めなし）。リダイレクトは追わず、3xx はその日の公表なしとして扱う。本文は cp932 でデコードする。
- `table.data-table5` を `</tr>` で行に分け、3 列目の通貨コードが一致する行の 6 列目（TTM）を読む。TTM が数値でない（例: `unquoted`）場合もその日の公表なしとする。
- 100 通貨単位で公表される通貨は、表の上の注記（`以下通貨のみ100通貨単位の円相場です。` の後の `<strong>`）に日本語名で列挙される。NFKC で正規化した名前を表の 2 列目と照合し、該当する通貨の TTM は 100 で割って 1 単位あたりにする（設計者の判断。注記から読むことで通貨の追加に追従する）。
- 7 日遡っても見つからなければ、通貨と日付を示して終了コード 2。
- TTM は数字と小数点だけを受け付け、Decimal で扱う。
- テストは `tests/test_mufg_ttm.py`。gnucash スキルの SKILL.md に使い方を短く追記する。

## finance 側の後続作業

dotfiles のマージと `chezmoi apply` の後、finance の annual-income から `ttm` サブコマンドと MURC 関連のコードとテストを除き、SKILL.md を `python3 ~/.agents/skills/gnucash/scripts/mufg_ttm.py --currency USD ...` を呼ぶ形に変える。`total` のレート入力形式は変えない。
