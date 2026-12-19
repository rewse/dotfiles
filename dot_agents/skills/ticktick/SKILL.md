---
name: ticktick
description: Use when the user wants to read or change TickTick data, such as tasks, lists (projects), tags, checklists, reminders, recurring tasks, habits, focus records, or countdowns, or mentions TickTick or one of its lists, even without naming the ticktick CLI.
---

# TickTick

Use the `ticktick` CLI (`@ticktick/ticktick-cli`) for every TickTick request. It is already signed in. When a call fails with an authentication error, run `ticktick auth status` and ask the user to run `ticktick auth login`; do not handle a token yourself. The CLI writes the token to `~/.config/ticktick-cli/config.json` with mode 0644, so chezmoi keeps that directory at 0700. If `ls -ld ~/.config/ticktick-cli` shows any group or other permission, run `chmod 700 ~/.config/ticktick-cli` before signing in, and never read `config.json`.

The commands below cover tasks, projects, and tags. Run `--help` only for a command or option this file does not list, such as `habit`, `focus`, `countdown`, reminders, or recurrence.

## Rules

- Write task titles in English in imperative mood, even when the user asks in Japanese: 「牛乳を買う」 becomes "Buy milk".
- Never put `#` before a word in a title, because TickTick turns `#word` into a tag. Write "Review PR 45", not "Review PR #45".
- Create a task without a time unless the user names one: pass `--all-day`, `--time-zone Asia/Tokyo`, and the date at midnight JST, such as `--due-date 2026-12-25T00:00:00+0900`.
- Pass `--status 2` or run `task complete` only when the user asks to complete a task.
- Ask before deleting a task, a project, or a tag.
- Add `--json` when another step reads the output.

## Find IDs

The app's lists are projects, and every command takes IDs, not names.

```bash
ticktick project list                           # "<projectId> <name> <color>" per line
ticktick project data <projectId> --json        # .tasks[]: open tasks with id, title, dueDate, tags, status
ticktick task search "Hugo" --projects <projectId> --status 0   # "<taskId> [priority] <title> due:<UTC>"
```

There is no `task list`; use `project data` for a list's open tasks and `task search` or `task filter` to find tasks across lists.

`project list` leaves out the Inbox. Its ID is `inbox` followed by the user ID, and it appears as the `projectId` of tasks completed in the Inbox; widen the date range if this prints nothing:

```bash
ticktick task completed --start-date 2026-01-01T00:00:00+0900 \
  --end-date 2026-12-31T23:59:59+0900 --json | jq -r '.[].projectId' | rg -m1 '^inbox'
```

## Tasks

```bash
# Create (--project is required; pass the Inbox ID for the Inbox). Optional: --content,
# --priority 0|1|3|5, --tags a,b, --start-date, --items "Step 1,Step 2", --parent-id,
# --reminders, --repeat
ticktick task create --title "Buy milk" --project <projectId> \
  --all-day --time-zone Asia/Tokyo --due-date 2026-12-25T00:00:00+0900

# Update: the task ID goes both positionally and in --id, and --project is required.
# Only the given fields change. Clear a date with null, and tags with --tags "".
ticktick task update <taskId> --id <taskId> --project <projectId> --title "Buy milk"
ticktick task update <taskId> --id <taskId> --project <projectId> --due-date null
ticktick task update <taskId> --id <taskId> --project <projectId> --status 0   # reopen

ticktick task get <projectId> <taskId> --json
ticktick task complete <projectId> <taskId>
ticktick task complete-batch --project <projectId> --tasks <id1>,<id2>   # max 50
ticktick task delete <projectId> <taskId>
ticktick task move --from <fromProjectId> --to <toProjectId> --task <taskId>

# Search and filter across lists. --projects narrows to lists (comma-separated).
# Search keywords are optional; leave them out to match on the flags alone.
ticktick task search --tags blog --status 0 \
  --due-from 2026-12-01T00:00:00+0900 --due-to 2026-12-31T23:59:59+0900
ticktick task filter --tag blog --priority 3,5 --status 0 \
  --start-date 2026-12-01T00:00:00+0900 --end-date 2026-12-31T23:59:59+0900
ticktick task completed --projects <projectId> \
  --start-date 2026-12-01T00:00:00+0900 --end-date 2026-12-31T23:59:59+0900
```

Dates take `yyyy-MM-ddTHH:mm:ss` with an offset. Output prints dates in UTC, so an all-day task due on 2026-12-25 JST shows `due:2026-12-24T15:00:00.000+0000`. Status is `-1` abandoned, `0` open, `2` completed; write a negative as `--status=-1,0`. Note the flag names: `search` takes `--tags` and `--due-from`/`--due-to`, while `filter` takes `--tag` and `--start-date`/`--end-date` for the due date range.

## Projects

```bash
ticktick project get <projectId> --json
ticktick project create --name "Errands" --color "#F18181" --view-mode list --kind TASK
ticktick project update <projectId> --name "New name"
ticktick project update <projectId> --closed      # archive; --no-closed to restore
ticktick project delete <projectId>
```

## Tags

Tags are addressed by name, and a name is lowercase.

```bash
ticktick tag list                                    # "<name> <label> <color>" per line
ticktick tag create --name errands --label errands   # label must equal the name when lowercased
ticktick tag update --name errands --color "#3D8BFD" --parent home
ticktick tag rename --name kyn --new-name knowyournetwork   # also retags every task
ticktick tag delete --name errands                   # removes it from every task
```
