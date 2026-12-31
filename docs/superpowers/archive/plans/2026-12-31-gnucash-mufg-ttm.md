# gnucash MUFG TTM スクリプト実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** gnucash スキルに、任意通貨の MUFG TTM を日付ごとに返すスクリプト `mufg_ttm.py` を追加する。

**Architecture:** 標準ライブラリだけの CLI。ページ取得関数を差し替え可能にして、解析と遡りをネットワークなしでテストする。

**Tech Stack:** Python 3 標準ライブラリ（`argparse`、`decimal`、`re`、`unicodedata`、`urllib.request`、`unittest`）。

**Spec:** `docs/superpowers/archive/specs/2026-12-31-gnucash-mufg-ttm-design.md`

## Global Constraints

- 標準ライブラリのみ。スクリプトは `dot_agents/skills/gnucash/scripts/mufg_ttm.py`、実行ビット付き（`executable_` 接頭辞ではなく既存の `rollback_copy.py` と同じ扱いに合わせる）。
- 出力は `DATE\tRATE_DATE\tTTM`。TTM は 1 通貨単位あたりの円、Decimal、指数表記なし。
- 遡りは最大 7 日。見つからなければ終了コード 2。
- テストは `tests/test_mufg_ttm.py`、`uv run python -m unittest discover -s tests` で走る。
- スキルの文書は英語。

## Review Focus

- 100 通貨単位の通貨（KRW、IDR）: 注記の日本語名を NFKC で照合し 100 で割る。Task 1 のテストで固定する。
- TTM が `unquoted` などの非数値: その日は公表なしとして遡る。Task 1 のテストで固定する。
- MURC が扱わない通貨（TWD）: 7 日遡って終了コード 2。Task 1 のテストで固定する。
- 土日・祝日・年始: 3xx を公表なしとして遡る。Task 1 のテストで固定する。
- 通貨コードの書式（小文字、3 文字以外）: 大文字 3 文字以外は引数エラー。Task 1 のテストで固定する。

---

### Task 1: `mufg_ttm.py` と SKILL.md の追記

**Files:**
- Create: `dot_agents/skills/gnucash/scripts/mufg_ttm.py`
- Create: `tests/test_mufg_ttm.py`
- Modify: `dot_agents/skills/gnucash/SKILL.md`

**Interfaces:**
- Produces:
  - `parse_ttm(html: str, currency: str) -> Decimal | None`: 1 単位あたりの TTM。表がない、行がない、TTM が数値でなければ `None`。
  - `fetch_ttm(day: date, currency: str, fetch: Callable[[str], str | None] = fetch_page) -> tuple[date, Decimal]`: 見つからなければ `LookupError`。
  - CLI `--currency CODE DATE...`。

- [ ] **Step 1: 失敗するテストを書く**

フィクスチャは MURC の形を保ったダミー HTML（`<tr>` 開始タグの欠けた行、注記の `<strong>` に `インドネシア・ルピア、韓国ウォン`、USD・KRW・MYR(`unquoted`) の行、ダミーのレート）。
`test_parse_ttm_reads_currency_row`: USD → `Decimal("150.55")`。
`test_parse_ttm_divides_per_hundred_currencies`: KRW の 12.19 → `Decimal("0.1219")`。
`test_parse_ttm_unquoted_is_none`: MYR → `None`。表なし HTML → `None`。
`test_fetch_ttm_walks_back`: 日曜を渡し、土日の URL に `None`、金曜にフィクスチャ → `(金曜, Decimal("150.55"))`、URL がゼロ埋めなし。
`test_fetch_ttm_gives_up_after_seven_days`: 常に `None` で `LookupError`、呼び出し 8 回。
`test_cli_rejects_bad_currency`: `--currency usd` で終了コード 2。

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run python -m unittest tests.test_mufg_ttm -v`
Expected: スクリプトがなく FAIL。

- [ ] **Step 3: 実装し、SKILL.md の Safety Rules の前に `## Exchange rates` を足す**

節の内容: 外貨を円にするときは `python3 "$skill_dir/scripts/mufg_ttm.py" --currency <CODE> <YYYY-MM-DD>...` を使う。出力の 3 列、公表日への遡り、TWD・MOP は公表がないこと。

- [ ] **Step 4: テストと実データの確認**

Run: `uv run python -m unittest discover -s tests`
Expected: すべて PASS。
Run: `python3 dot_agents/skills/gnucash/scripts/mufg_ttm.py --currency KRW 2026-12-29`
Expected: TTM が 0.1 前後（100 で割った値）。

- [ ] **Step 5: 検証してコミット**

Run: `uvx pre-commit run --all-files`、`git diff --check`
```bash
git add dot_agents/skills/gnucash tests/test_mufg_ttm.py
git commit -m "feat(gnucash): add MUFG TTM lookup script"
```
