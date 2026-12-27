---
name: rex-subagents
description: Use when running inside a Rex terminal (REX_BLOCK is set) and a superpowers skill such as subagent-driven-development, dispatching-parallel-agents, or requesting-code-review asks to dispatch, wait on, or resume a subagent, including on Claude Code, Codex, or Kiro CLI.
---

# Rex Subagents

## Overview

In Rex, each subagent a superpowers skill asks for runs as a headless Claude Code, Codex, or Kiro CLI session in its own background Rex tab, started by this skill's `dispatch` script. It takes the place of the harness's subagent tool for those dispatches only. The calling skill's process, prompt templates, model choices, and report contracts stay as written.

Rex has no subagent command of its own; `rex window new`, `rex wait`, and the agents' headless modes are the whole mechanism, and the script wires them together. Do not guess Rex subcommands.

## Quick Reference

| Step | Command |
| --- | --- |
| Dispatch | `bash ~/.agents/skills/rex-subagents/scripts/dispatch --agent AGENT --name NAME --model MODEL --cwd DIR --prompt-file FILE` |
| Wait | `rex wait BLOCK_ID --for 9m --json` |
| Read result | `cat RUN_DIR/result.md` |
| Resume | the dispatch command plus `--resume "$(cat RUN_DIR/session_id)"` |
| Close tab | `rex window close WINDOW_ID` |

`dispatch` prints one line of JSON with `block_id`, `window_id`, `run_dir`, `result`, and `session_file`. Record them per dispatch.

## Dispatch

Write the dispatch prompt to a file first; the script reads the prompt from that file.

```sh
bash ~/.agents/skills/rex-subagents/scripts/dispatch \
  --agent codex --name '1-1 Add config parser' \
  --model global.openai.gpt-6.2-sol --cwd "$worktree" \
  --prompt-file /tmp/sdd/task-1-dispatch.md
```

- `--agent` is `claude`, `codex`, or `kiro`. Use the agent the user named for that role. Otherwise, dispatch a reviewer on the other model family as described in Reviewers below, and every other role, such as an implementer or a fix round, on the CLI you are running in. Codex needs version 0.179.0 or later, and the script refuses older builds before opening a tab.
- `--model` is required, because the calling skills require an explicit model per dispatch. Pass a name the chosen CLI accepts: `haiku`, `sonnet`, `opus`, or `fable` for Claude Code; a model ID such as `global.openai.gpt-6.2-sol` for Codex; an ID that `kiro-cli chat --list-models` prints, such as `claude-haiku-5.5`, `claude-sonnet-5.5`, or `claude-opus-5.5`, for Kiro. `--effort` sets the effort level.
- `--cwd` is the working tree the subagent works in, normally the worktree the calling skill set up.
- `--name` labels the tab. Write it as `<task>-<dispatch> <what this subagent does>`: the plan's task number, the dispatch's sequence number within that task, then the task's action in sentence case. For Task 1, the implementer is `1-1 Add config parser`, its reviewer `1-2 Review config parser`, and the first fix round `1-3 Fix review findings`. Use `0` as the task number for work outside the plan's tasks, such as `0-1 Review whole branch`.

Each subagent runs with its CLI's automatic approval reviewer, because nobody can answer a permission prompt in a headless session: Claude Code with `--permission-mode auto`, Codex with `--approve-for-me`, and Kiro with the approve-for-me policy in the user's `permissions.yaml`, which the script enables by setting `KIRO_TRUST_CLASSIFIER_MODE=enforce` because a new tab does not inherit it. Claude Code and Codex start with their subagent tools disabled; for Kiro, the no-subagents contract in the calling skill's prompt is the only guard.

## Reviewers

A reviewer is a subagent started from one of these templates: `requesting-code-review/code-reviewer.md`, `subagent-driven-development/task-reviewer-prompt.md`, `subagent-driven-development/re-review-prompt.md`, or `brainstorming/builder-check-prompt.md`. Dispatch it on the other model family from the session model, so that it does not share the author's blind spots.

| Session | Reviewer `--agent` | Reviewer column |
| --- | --- | --- |
| Claude Code | `codex` | GPT (Codex) |
| Codex | `claude` | Claude (Claude Code) |
| Kiro on a `claude-*` model | `kiro` | GPT (Kiro) |
| Kiro on a `gpt-*` model | `kiro` | Claude (Kiro) |

Pick a reviewer's rung from the session model's rung and the model the calling skill asks for: a fast, cheap model is one rung below the session model, a standard model is the same rung, and the most capable model is one rung above. Then take that rung from the reviewer column. A fix-loop escalation of one tier is one more rung up in the same column. Choose the model of every other role as the calling skill describes, without these rungs.

| Rung | Claude (Claude Code) | Claude (Kiro) | GPT (Codex) | GPT (Kiro) |
| --- | --- | --- | --- | --- |
| 4 | `fable` | `claude-fable-5.2` | `global.openai.gpt-6.3-astra` | none |
| 3 | `opus` | `claude-opus-5.5` | `global.openai.gpt-6.2-sol` | `gpt-5.6-sol` |
| 2 | `sonnet` | `claude-sonnet-5.5` | `global.openai.gpt-6.1-terra` | `gpt-5.6-terra` |
| 1 | `haiku` | `claude-haiku-5.5` | `global.openai.gpt-6-luna` | `gpt-5.6-luna` |

For example, a Claude Code session on `opus` dispatches a fast, cheap reviewer on `global.openai.gpt-6.1-terra`, a standard one on `global.openai.gpt-6.2-sol`, and the most capable one on `global.openai.gpt-6.3-astra`.

- Read the session model's rung from the tier word in its name, whatever the version, prefix, or separator: `haiku` or `luna` is rung 1, `sonnet` or `terra` rung 2, `opus` or `sol` rung 3, and `fable` or `astra` rung 4. For example, `claude-opus-5-6` and `us.openai.gpt-6.1-sol` are both rung 3. When the name has no tier word, such as Kiro's `auto` or `amazon-ergo`, treat the session as rung 2 on the Claude side, so its reviewer comes from the GPT column.
- When the rung falls outside the column, use the column's nearest rung: rung 1 below `haiku` or luna, and rung 3 for rung 4 in GPT (Kiro).
- When a rung 4 model fails with a rate limit error, dispatch again on rung 3 of the same column.
- When the reviewer agent's CLI is missing (`dispatch` exits with `dispatch: <cli> not found`) or its session fails to start, fall back in this order, and tell the user in one line each time the reviewer moves to another agent or family:
  1. From Claude Code or Codex, dispatch on `kiro` with the same rung from the Kiro column of the other family: GPT (Kiro) from Claude Code, Claude (Kiro) from Codex.
  2. If that also fails, or the session is Kiro, dispatch on the session's own CLI with the same rung from its own family's column.
- Resume a reviewer with `--resume` on the agent that started it, because session IDs do not carry across CLIs.

## Wait and Read

```sh
rex wait "$block_id" --for 9m --json
```

Decide by stdout, not by the exit status, because `rex wait` exits with the subagent's own status once it finishes:

- Finished: stdout is `{"exit_code":N}`. Read `result.md`. A non-zero `N` or an empty result means the session failed; read `stderr.log` and the end of `run.jsonl` in the run directory.
- Still running: stdout is empty and stderr says "wait timed out". Post one line of status to the user and run the wait again as a new command.

Give the shell command a timeout longer than `--for`. In Claude Code, the Bash tool stops a command after 2 minutes unless its `timeout` parameter says otherwise, so run the wait with `timeout: 600000`, the maximum. Where the controller's shell tool cannot wait that long, lower `--for` below its limit. With several subagents running, wait on each block in turn; a block that already exited returns at once. A subagent that needs input ends and says so in its report (`NEEDS_CONTEXT`, `BLOCKED`), because its tab cannot take answers.

## Resume

When the calling skill sends a follow-up to the same agent, such as a fix round, write the follow-up to a file and dispatch it with the original session's ID, agent, and `--cwd`:

```sh
bash ~/.agents/skills/rex-subagents/scripts/dispatch \
  --agent codex --name '1-3 Fix review findings' \
  --model global.openai.gpt-6.2-sol --cwd "$worktree" \
  --prompt-file /tmp/sdd/task-1-fix-1.md \
  --resume "$(cat "$implementer_run_dir/session_id")"
```

The resumed session opens in a new tab with a new run directory. Claude Code and Codex look sessions up by working directory, so pass the original `--cwd` for every agent.

## Common Mistakes

| Mistake | Fix |
| --- | --- |
| Inventing `rex spawn`, `rex send`, or similar | Use the `dispatch` script; Rex has no subagent command. |
| Dispatching a reviewer on the CLI you are running in | Reviewer templates go to the other model family; see Reviewers. |
| Reading a reviewer's standard model as a fixed tier | Standard means the session model's rung; fast, cheap is one below and most capable one above. |
| Typing a follow-up into the subagent's tab with `rex send` | Dispatch with `--resume`; the tab runs a headless process that takes no input. |
| Naming tabs `Task 1 Impl` | Name the action: `1-1 Add config parser`. |
| Running the 9-minute wait with Claude Code's default Bash timeout | Set the Bash tool's `timeout` to 600000; the default stops the command after 2 minutes. |
| Looping `until rex wait ...` | Run one bounded wait per command; a subagent that exits non-zero makes the loop spin forever. |
| Guessing a Kiro model ID such as `claude-sonnet-5-5` | Kiro IDs use dots: `claude-sonnet-5.5`. |
| Reading `session_id` before the wait returns | Codex and Kiro write it only once the session ends. |
| Running implementers in parallel because each has its own tab | Follow the calling skill's parallelism rules; tabs share one working tree. |

Close a subagent's tab with `rex window close` once its result is read and it will not be resumed. Leave its run directory under `/tmp` for the system to purge.
