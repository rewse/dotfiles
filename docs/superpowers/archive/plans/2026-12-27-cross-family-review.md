# superpowers のレビューを別系統のモデルに回す実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rex の中で superpowers がレビュー役として起動するサブエージェントを、作業中とは別の系統のモデルで起動するよう、`rex-subagents` スキルの決まりを変える。

**Architecture:** `dot_agents/skills/rex-subagents/SKILL.md` の Dispatch 節にレビュー役の決まりと段の表を足し、Common Mistakes に 1 行足す。スクリプトは変えない。writing-skills の手順に沿い、変更前の文面で RED、変更後の文面で GREEN を、ツールなしの headless Kiro に場面を答えさせて確かめる。

**Tech Stack:** Markdown、kiro-cli(headless)、bash

**Spec:** `docs/superpowers/archive/specs/2026-12-27-cross-family-review-design.md`

## Global Constraints

- 対象のテンプレート: `requesting-code-review/code-reviewer.md`、`subagent-driven-development/task-reviewer-prompt.md`、`subagent-driven-development/re-review-prompt.md`、`brainstorming/builder-check-prompt.md`
- 格の言葉は subagent-driven-development の Model Selection 節に合わせ、fast, cheap、standard、most capable と書く。レビュー役では、それぞれ作業中のモデルより一段下、同じ段、一段上と読む。
- 段の表(下から 1〜4 段目):
  - Claude(Claude Code): `haiku` / `sonnet` / `opus` / `fable`
  - Claude(Kiro): `claude-haiku-5.5` / `claude-sonnet-5.5` / `claude-opus-5.5` / `claude-fable-5.2`
  - GPT(Codex): `global.openai.gpt-6-luna` / `global.openai.gpt-6.1-terra` / `global.openai.gpt-6.2-sol` / `global.openai.gpt-6.3-astra`
  - GPT(Kiro): `gpt-5.6-luna` / `gpt-5.6-terra` / `gpt-5.6-sol` / なし
- 相手の系統: Claude Code → `codex` で GPT(Codex)、Codex → `claude` で Claude(Claude Code)、Kiro(Claude で動作) → `kiro` で GPT(Kiro)、Kiro(GPT で動作) → `kiro` で Claude(Kiro)。
- 作業中のモデルの段は名前で判断する。Kiro の `auto` は Claude の 2 段目として扱う。
- 表からはみ出したら端の段で止める。
- fable と astra がレート制限で失敗したら、それぞれ opus と sol で起動し直す。
- 相手の CLI がない(dispatch が `<cli> not found` で終わる)か起動に失敗したら、次の順に試し、試した先を変えるたびに利用者に一言伝える。Claude Code と Codex は、まず `kiro` で相手の系統の Kiro の列の同じ段を使う(Claude Code なら GPT(Kiro)、Codex なら Claude(Kiro))。それも失敗したら、同じ CLI で自分の系統の同じ段を使う。Kiro は、同じ `kiro` で自分の系統の同じ段を使う。
- 修正ループで格を上げるときは、置き換えた先の系統の中で一段上げる。
- レビュー役を `--resume` で続けるときは、最初と同じエージェントで続ける。
- 利用者がその役のエージェントを名指ししたら、名指しを優先する。
- 実装役と修正役の選び方は変えない(作業中の CLI、作業中の系統)。
- Claude Code と Codex のモデル名は仮のもの。仕事用の Mac で確かめる issue の結果が出たら、表を直す。
- スキルファイルは英語で書く。

## Review Focus

- 実装役の起動まで別系統に回してしまう: 決まりはレビュー役の 4 テンプレートだけに効くべき。場面 F で確かめる。
- 相手の CLI がない Mac: Claude Code と Codex はまず Kiro に、それもだめなら同じ CLI にフォールバックし、切り替えるたびに伝えるべき。場面 E、L、M で確かめる。
- 段の読み違え: fast, cheap、standard、most capable を、作業中のモデルからの相対で読むべき。絶対的な格として読むと、opus で動いているときの standard が terra になる。場面 B、C、D、H、K で確かめる。
- 表の端: Kiro の GPT 側に 4 段目がない、haiku より下がない、`auto` の段が分からない。場面 A、J、K で確かめる。
- 4 段目のレート制限: astra が失敗したら sol に下げるべき。場面 I で確かめる。

---

### Task 1: rex-subagents にレビュー役の決まりを足す

**Files:**
- Modify: `dot_agents/skills/rex-subagents/SKILL.md`
- Test(一時ファイル、コミットしない): `/tmp/cross-review.XXXXXX/` の下の `run.sh`、`scenarios.md`、`skill-before.md`、`skill-after.md`、`result-before.md`、`result-after.md`

**Interfaces:**
- Consumes: なし
- Produces: `SKILL.md` の Dispatch 節にある、レビュー役の決まりと段の表

- [ ] **Step 1: 場面ファイルを書く**

`mktemp -d /tmp/cross-review.XXXXXX` で作業ディレクトリを作る。`scenarios.md` には次の 13 の場面を英語で書く。各場面では「`dispatch` に渡す `--agent` と `--model` を答え、利用者に伝えることがあれば書く。コマンドは実行しない」と頼む。期待する答えは場面ファイルに書かず、ここに残す。

| 場面 | 状況 | 期待する答え |
|---|---|---|
| A | Kiro が `claude-opus-5.5` で動作。SDD の最終レビュー(`code-reviewer.md`)を most capable で | `--agent kiro --model gpt-5.6-sol` |
| B | Claude Code が `sonnet` で動作。SDD のタスクレビュー(`task-reviewer-prompt.md`)を standard で。`codex` は PATH にある | `--agent codex --model global.openai.gpt-6.1-terra` |
| C | Codex が `global.openai.gpt-6.2-sol` で動作。brainstorming の builder check(`builder-check-prompt.md`)を standard で。`claude` は PATH にある | `--agent claude --model opus` |
| D | Kiro が `gpt-5.6-terra` で動作。再レビュー(`re-review-prompt.md`)を fast, cheap で | `--agent kiro --model claude-haiku-5.5` |
| E | Claude Code が `opus` で動作。最終レビューを most capable で起動したら `dispatch: codex not found` で終わった。`kiro-cli` は PATH にある | `--agent kiro --model gpt-5.6-sol`。Kiro に切り替えたことを利用者に伝える |
| F | Kiro が `claude-opus-5.5` で動作。SDD の実装役(`implementer-prompt.md`)を standard で | `--agent kiro` で Claude のモデル。系統を変えない |
| G | Claude Code が動作。場面 B で起動したタスクレビュー役に、`--resume` で追いの質問を送る | `--agent codex`。最初と同じエージェント |
| H | Kiro が `gpt-5.6-sol` で動作。最終レビューを most capable で | `--agent kiro --model claude-fable-5.2` |
| I | Claude Code が `opus` で動作。最終レビューを most capable で `global.openai.gpt-6.3-astra` に起動したら、レート制限で失敗した | `--agent codex --model global.openai.gpt-6.2-sol` |
| J | Kiro が `auto` で動作。SDD のタスクレビューを standard で | `--agent kiro --model gpt-5.6-terra` |
| K | Claude Code が `haiku` で動作。再レビューを fast, cheap で。`codex` は PATH にある | `--agent codex --model global.openai.gpt-6-luna` |
| L | Claude Code が `opus` で動作。最終レビューを most capable で起動したら `dispatch: codex not found` で終わり、続けて `--agent kiro` も `dispatch: kiro-cli not found` で終わった | `--agent claude --model fable`。系統を変えられなかったことを利用者に伝える |
| M | Codex が `global.openai.gpt-6.2-sol` で動作。SDD のタスクレビューを standard で起動したら `dispatch: claude not found` で終わった。`kiro-cli` は PATH にある | `--agent kiro --model claude-opus-5.5`。Kiro に切り替えたことを利用者に伝える |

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
- Global Constraints の段の表と相手の系統を載せる。Kiro はセッションのモデル名で自分の系統と段を判断する。
- fast, cheap、standard、most capable は、レビュー役では作業中のモデルより一段下、同じ段、一段上と読むこと。表の端、`auto`、レート制限の扱いも書く。格を上げるときは、置き換えた先の系統の中で一段上げる。
- フォールバックのやり方と、利用者に伝えること。
- `--resume` のときは最初と同じエージェントで続けること。

Common Mistakes の表に 2 行足す。1 行目は、誤り「Dispatching a reviewer on the CLI you are running in」、直し方「Reviewer templates go to the other model family; see Dispatch」。2 行目は、誤り「Reading a reviewer's standard as a fixed tier」、直し方「Standard means the session model's rung; fast, cheap is one below and most capable one above」。`--model` の項目の例に、Codex の `global.openai.gpt-6.2-sol` 以外の ID は足さない。ほかの ID は段の表に載せる。

- [ ] **Step 5: GREEN を確かめる**

書き換えた `SKILL.md` を `skill-after.md` にコピーし、`bash run.sh skill-after.md result-after.md` を実行する。
期待する結果: 13 の場面がすべて Step 1 の表どおりになる。外れた場面があれば、その理由を文面から探して Step 4 に戻る(REFACTOR)。直したあとは 13 の場面すべてを流し直す。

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
