# superpowers のレビューを別系統のモデルに回す設計

## 目的

書き手と同じ系統のモデルがレビューすると、書き手と同じ見落としをしやすい。そこで Rex の中では、superpowers がレビュー役として起動するサブエージェントを、作業中のモデルとは別の系統のモデルで動かす。

## ゴールと非ゴール

- ゴール: 次のテンプレートで起動するサブエージェントを、作業中とは別の系統で起動する(利用者の判断で 3 種類すべてを対象にした)。
  - `requesting-code-review/code-reviewer.md`: ブランチ全体の最終レビュー。executing-plans と subagent-driven-development も使う。
  - `subagent-driven-development/task-reviewer-prompt.md` と `re-review-prompt.md`: タスクごとのレビューと再レビュー。
  - `brainstorming/builder-check-prompt.md`: builder check。
- 非ゴール: Rex の外での対応。ハーネスのサブエージェントツールでは別の CLI を起動できないため。
- 非ゴール: 実装役や修正役の起動を変えること。
- 非ゴール: superpowers のテンプレートへのパッチ。Kiro の `subagent_*` 専用ツールにも手を入れない。

## 方式の比較

1. `rex-subagents/SKILL.md` のエージェント選びの決まりに、レビュー役の扱いを足す(採用)。Rex の中では superpowers のサブエージェント起動が gate の hook によって必ずこのスキルを通るので、変更は 1 か所で済む。自前のファイルなので upstream の更新でも壊れない。弱点は、どのテンプレートがレビュー役かをエージェントが読み取って守る必要があること。
2. `run_install-skills.sh` で 4 つのテンプレートにパッチを当てる。レビューを頼むその場に指示が書かれるので見落とされにくい。ただし upstream が変わるたびにパッチの保守が要り、決まりが rex-subagents と 2 か所に分かれる。
3. dispatch スクリプトに `--role reviewer` を足し、相手の系統とモデルを自動で選ぶ。選び方は毎回同じになる。ただし Kiro が今どのモデルで動いているかをシェルから知る方法がなく、結局エージェントに渡してもらうことになる。案 1 より複雑になるのに、得られるものが少ない。

利用者は案 1 を選んだ。
## 決めたこと

レビュー役のモデルは、作業中のモデルの段を基準に、subagent-driven-development の Model Selection 節の言葉で選ぶ(利用者の判断)。この節の意図は「今と同じ、今より小さい、今より大きい」と読む。

- fast, cheap: 作業中のモデルより一段下
- standard: 作業中のモデルと同じ段
- most capable: 作業中のモデルより一段上

決まった段を、相手の系統の同じ段のモデルに置き換える。段は下から次の順とする。

| 段 | Claude(Claude Code) | Claude(Kiro) | GPT(Codex) | GPT(Kiro) |
|---|---|---|---|---|
| 1 | `haiku` | `claude-haiku-5.5` | `global.openai.gpt-6-luna` | `gpt-5.6-luna` |
| 2 | `sonnet` | `claude-sonnet-5.5` | `global.openai.gpt-6.1-terra` | `gpt-5.6-terra` |
| 3 | `opus` | `claude-opus-5.5` | `global.openai.gpt-6.2-sol` | `gpt-5.6-sol` |
| 4 | `fable` | `claude-fable-5.2` | `global.openai.gpt-6.3-astra` | なし |

相手の系統は次のとおり。

| 作業中 | レビュー役の `--agent` | 使う列 |
|---|---|---|
| Claude Code | `codex` | GPT(Codex) |
| Codex | `claude` | Claude(Claude Code) |
| Kiro(Claude で動作) | `kiro` | GPT(Kiro) |
| Kiro(GPT で動作) | `kiro` | Claude(Kiro) |

たとえば opus で動いているときは、fast, cheap が terra、standard が sol、most capable が astra になる。sonnet で動いているときは luna、terra、sol になる。

- 作業中のモデルの段は名前で判断する。Kiro の `auto` のように段が分からないときは、Claude の 2 段目として扱う。
- 段が表からはみ出したら、端の段で止める。たとえば haiku で動いているときの fast, cheap は 1 段目、Kiro で GPT 側の 4 段目を求められたら 3 段目の `gpt-5.6-sol` にする。
- `claude-fable-5.2` は Kiro の一覧で内部の開発用と書かれ、クレジットも 6 倍かかるが、使ってよい(利用者の判断)。
- fable と astra がレート制限で失敗したら、common-standards の決まりどおり、それぞれ opus と sol で起動し直す。
- Codex のモデル ID は、Bedrock の推論プロファイルから各段の最も新しい版を選んだので、段ごとに版がそろわない。Claude Code と Codex で実際に使えるモデル名は、この Mac に両方の CLI がないため確かめられていない。仕事用の Mac で確かめる issue を立て、結果で表を直す。
- 相手の CLI がないとき(dispatch がタブを開く前に `<cli> not found` で終わる)や、起動に失敗したときは、次の順に試し、試した先を変えるたびに利用者に一言伝える(利用者の判断)。
  - Claude Code と Codex: まず `kiro` で、相手の系統の Kiro の列の同じ段を使う。Claude Code なら GPT(Kiro)、Codex なら Claude(Kiro) の列。それも失敗したら、同じ CLI で、自分の系統の同じ段を使う。
  - Kiro: 同じ `kiro` で、自分の系統の同じ段を使う。
- subagent-driven-development の修正ループで格を一段上げる指示は、置き換えた先の系統の中で一段上げる。
- レビュー役を `--resume` で続けるときは、最初に起動したときと同じエージェントで続ける。
- 利用者がその役のエージェントを名指ししたときは、名指しを優先する。

## 作る人に任せること

- `SKILL.md` の中での書き方と置き場所。決まりは Dispatch 節の `--agent` の説明に足すのが自然。
- writing-skills の手順に沿った、変更前後の振る舞いの確かめ方。
