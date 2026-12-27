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

系統の対応は次のとおり。格(安い、中間、最上位)ごとに、相手の系統の同じ格のモデルに置き換える。どの格を使うかは表の下の決まりに従う。

| 作業中 | レビュー役の `--agent` | 安い / 中間 / 最上位 |
|---|---|---|
| Claude Code | `codex` | `global.openai.gpt-6-luna` / `global.openai.gpt-6.1-terra` / `global.openai.gpt-6.2-sol` |
| Codex | `claude` | `haiku` / `sonnet` / `opus` |
| Kiro(Claude で動作) | `kiro` | `gpt-5.6-luna` / `gpt-5.6-terra` / `gpt-5.6-sol` |
| Kiro(GPT で動作) | `kiro` | `claude-haiku-5.5` / `claude-sonnet-5.5` / `claude-opus-5.5` |

- 安い格と最上位の格は、呼び出し元のスキルが選んだ格をそのまま使う。中間の格だけは、作業中のモデルと同じ格にする(利用者の判断)。たとえば opus で動いているときの中間のレビューは sol に、sol で動いているときは opus にする。作業中のモデルの格は名前で判断する。haiku と luna は安い格、sonnet と terra は中間の格、opus、sol、それより上の fable と astra は最上位の格とする。格が分からないとき(Kiro の `auto` など)は、中間の格として扱う。
- Codex のモデル ID は Bedrock の推論プロファイルから選んだ。各格で最も新しい版を選ぶと、gpt-6.2 には sol しかないので、格ごとに版がそろわない。Astra は最上位の格だが、レート制限が厳しいので使わない。
- 相手の CLI がないとき(dispatch がタブを開く前に `<cli> not found` で終わる)や、起動に失敗したときは、同じ CLI と同じ系統のモデルで起動し直し、そのことを利用者に一言伝える。
- subagent-driven-development の修正ループで格を一段上げる指示は、置き換えた先の系統の中で上げる。
- レビュー役を `--resume` で続けるときは、最初に起動したときと同じエージェントで続ける。
- 利用者がその役のエージェントを名指ししたときは、名指しを優先する。

## 作る人に任せること

- `SKILL.md` の中での書き方と置き場所。決まりは Dispatch 節の `--agent` の説明に足すのが自然。
- writing-skills の手順に沿った、変更前後の振る舞いの確かめ方。
