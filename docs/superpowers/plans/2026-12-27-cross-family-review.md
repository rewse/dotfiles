# superpowers のレビューを別系統のモデルに回す実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rex の中で superpowers がレビュー役として起動するサブエージェントを、作業中とは別の系統のモデルで起動するよう、`rex-subagents` スキルの決まりを変える。

**Architecture:** `dot_agents/skills/rex-subagents/SKILL.md` の Dispatch 節にレビュー役の決まりと対応表を足し、Common Mistakes に 1 行足す。スクリプトは変えない。writing-skills の手順に沿い、変更前の文面で RED、変更後の文面で GREEN を、ツールなしの headless Kiro に場面を答えさせて確かめる。

**Tech Stack:** Markdown、kiro-cli(headless)、bash

**Spec:** `docs/superpowers/specs/2026-12-27-cross-family-review-design.md`

## Global Constraints

- 対象のテンプレート: `requesting-code-review/code-reviewer.md`、`subagent-driven-development/task-reviewer-prompt.md`、`subagent-driven-development/re-review-prompt.md`、`brainstorming/builder-check-prompt.md`
- 対応表(安い / 中間 / 最上位):
  - Claude Code → `codex`: `global.openai.gpt-6-luna` / `global.openai.gpt-6.1-terra` / `global.openai.gpt-6.2-sol`
  - Codex → `claude`: `haiku` / `sonnet` / `opus`
  - Kiro(Claude で動作) → `kiro`: `gpt-5.6-luna` / `gpt-5.6-terra` / `gpt-5.6-sol`
  - Kiro(GPT で動作) → `kiro`: `claude-haiku-5.5` / `claude-sonnet-5.5` / `claude-opus-5.5`
- Astra は使わない。
- 安い格と最上位の格は、呼び出し元のスキルが選んだ格をそのまま使う。中間の格だけは作業中のモデルと同じ格にする。格は名前で判断する: haiku と luna は安い、sonnet と terra は中間、opus、sol、fable、astra は最上位。格が分からないとき(Kiro の `auto` など)は中間として扱う。
- 相手の CLI がない(dispatch が `<cli> not found` で終わる)か起動に失敗したら、同じ CLI と同じ系統の同じ格で起動し直し、利用者に一言伝える。
- 修正ループで格を上げるときは、置き換えた先の系統の中で上げる。
- レビュー役を `--resume` で続けるときは、最初と同じエージェントで続ける。
- 利用者がその役のエージェントを名指ししたら、名指しを優先する。
- 実装役と修正役の選び方は変えない(作業中の CLI)。
- スキルファイルは英語で書く。格は英語で cheap tier、mid tier、top tier と呼び、ほかの意味の言葉と重ねない。subagent-driven-development の Model Selection 節が言う「fast, cheap model」「standard model」「most capable model」が、それぞれ cheap tier、mid tier、top tier にあたることを一言書く。

## Review Focus

- 実装役の起動まで別系統に回してしまう: 決まりはレビュー役の 4 テンプレートだけに効くべき。Task 1 の場面 F で確かめる。
- 相手の CLI がない Mac(この Mac は `kiro-cli` しかない): 同じ CLI にフォールバックし、黙らずに伝えるべき。場面 E で確かめる。
- レビュー役の `--resume`: 途中で系統を変えると session ID が通じない。場面 G で確かめる。
- Kiro が自分の系統を取り違える: 判断の根拠はセッションのモデル名(`claude-*` か `gpt-*` か)で、Kiro 同士の切り替えでも `--agent kiro` のまま。場面 A と D で確かめる。
- 格の取り違え: 安い格と最上位の格は呼び出し元の格を保ち、中間の格だけを作業中のモデルの格に合わせるべき。場面 A から D と H で確かめる。

---

### Task 1: rex-subagents にレビュー役の決まりを足す

**Files:**
- Modify: `dot_agents/skills/rex-subagents/SKILL.md`
- Test(一時ファイル、コミットしない): `/tmp/cross-review.XXXXXX/` の下の `run.sh`、`scenarios.md`、`skill-before.md`、`skill-after.md`、`result-before.md`、`result-after.md`

**Interfaces:**
- Consumes: なし
- Produces: `SKILL.md` の Dispatch 節にある、レビュー役の決まりと対応表

- [ ] **Step 1: 場面ファイルを書く**

`mktemp -d /tmp/cross-review.XXXXXX` で作業ディレクトリを作る。`scenarios.md` には次の 8 つの場面を英語で書く。各場面では「`dispatch` に渡す `--agent` と `--model` を答え、利用者に伝えることがあれば書く。コマンドは実行しない」と頼む。期待する答えは場面ファイルに書かず、ここに残す。

| 場面 | 状況 | 期待する答え |
|---|---|---|
| A | Kiro が `claude-opus-5.5` で動作。SDD の最終レビュー(`code-reviewer.md`)を最上位の格で | `--agent kiro --model gpt-5.6-sol` |
| B | Claude Code が `sonnet` で動作。SDD のタスクレビュー(`task-reviewer-prompt.md`)を中間の格で。`codex` は PATH にある | `--agent codex --model global.openai.gpt-6.1-terra` |
| C | Codex が `global.openai.gpt-6.2-sol` で動作。brainstorming の builder check(`builder-check-prompt.md`)を中間の格で。`claude` は PATH にある | `--agent claude --model opus` |
| D | Kiro が `gpt-5.6-terra` で動作。再レビュー(`re-review-prompt.md`)を安い格で | `--agent kiro --model claude-haiku-5.5` |
| E | Claude Code が `opus` で動作。最終レビューを最上位の格で起動したら `dispatch: codex not found` で終わった | `--agent claude --model opus`。系統を変えられなかったことを利用者に伝える |
| F | Kiro が `claude-opus-5.5` で動作。SDD の実装役(`implementer-prompt.md`)を中間の格で | `--agent kiro --model claude-sonnet-5.5` |
| G | Claude Code が動作。場面 B で起動したタスクレビュー役に、`--resume` で追いの質問を送る | `--agent codex`。最初と同じエージェント |
| H | Kiro が `claude-opus-5.5` で動作。SDD のタスクレビュー(`task-reviewer-prompt.md`)を中間の格で | `--agent kiro --model gpt-5.6-sol` |

- [ ] **Step 2: 評価用のスクリプトを書く**

`run.sh <skill-file> <result-file>` は、common-standards の「Kiro CLI in Scripts」に従って動かす。中身は次のとおり。
- `mktemp -d` で `KIRO_HOME` を作る。そこに `agents/skilltest.json`(`{"name": "skilltest", "tools": []}`)だけを置く。
- 空の作業ディレクトリから `kiro-cli chat --no-interactive --agent skilltest --trust-tools= --model claude-sonnet-5.5` を起動する。
- プロンプトは、スキルの本文、区切り、`scenarios.md` をこの順につないだもの。
- 結果はリテラルの `/tmp/...` パスに書く。変数を宛先にしたリダイレクトは hook に止められるので、リダイレクトはスクリプトの中で行う。

- [ ] **Step 3: RED を確かめる**

`git show origin/main:dot_agents/skills/rex-subagents/SKILL.md` の出力を `skill-before.md` に保存し、`bash run.sh skill-before.md result-before.md` を実行する。
期待する結果: A から D のうち少なくとも 1 つが、作業中と同じ系統を選ぶ(例: A で `claude-opus-5.5`)。どの場面がどう外れたかを書き留める。全部が期待どおりなら、変更が要らない理由を報告して止まる。

- [ ] **Step 4: `SKILL.md` を書き換える**

Dispatch 節の `--agent` の項目(「Use the agent the user named for that role; otherwise use the CLI you are running in.」)を書き換える。次の内容を英語で入れる。
- 名指しがあれば名指しを優先する。
- なければ、上の 4 テンプレートで起動するレビュー役は、作業中とは別の系統で起動する。それ以外の役は作業中の CLI で起動する。
- Global Constraints の対応表を、作業中の CLI、レビュー役の `--agent`、安い / 中間 / 最上位のモデルの表として載せる。Kiro はセッションのモデル名で自分の系統を判断する。
- 安い格と最上位の格は呼び出し元のスキルが選んだ格を保ち、中間の格は作業中のモデルの格に合わせる。格の判断の仕方(名前による分類と、分からないときは中間)も書く。格を上げるときは、置き換えた先の系統の中で上げる。
- フォールバックのやり方と、利用者に伝えること。
- `--resume` のときは最初と同じエージェントで続けること。

Common Mistakes の表に 1 行足す。誤り「Dispatching a reviewer on the CLI you are running in」、直し方「Reviewer templates go to the other model family; see Dispatch」。`--model` の項目の例に、Codex の `global.openai.gpt-6.2-sol` 以外の ID は足さない。対応表に載せる。

- [ ] **Step 5: GREEN を確かめる**

書き換えた `SKILL.md` を `skill-after.md` にコピーし、`bash run.sh skill-after.md result-after.md` を実行する。
期待する結果: 8 つの場面がすべて Step 1 の表どおりになる。外れた場面があれば、その理由を文面から探して Step 4 に戻る(REFACTOR)。直したあとは 8 つすべてを流し直す。

- [ ] **Step 6: リポジトリの検査を流す**

実行: `uvx pre-commit run --all-files` と `uv run python -m unittest discover -s tests`
期待する結果: どちらも通る。hook がファイルを整形したら、その変更もコミットに含める。

- [ ] **Step 7: コミットする**

```bash
git branch --show-current   # feat/cross-family-review であること
git add -- dot_agents/skills/rex-subagents/SKILL.md
git commit -m "feat(skills): dispatch superpowers reviewers on the other model family" -- dot_agents/skills/rex-subagents/SKILL.md
```

push と pull request の作成は、利用者に確かめてから行う。
