---
name: ticktick
description: Use when the user wants to read or change TickTick data, such as tasks, lists (projects), tags, checklists, reminders, recurring tasks, habits, focus records, or countdowns, or mentions TickTick or one of its lists, even without naming the ticktick CLI.
---

# TickTick

Use the `ticktick` CLI (`@ticktick/ticktick-cli`) for every TickTick request. It wraps the TickTick Open API v1 and is already signed in; check with `ticktick auth status` when a call fails with an authentication error, and ask the user to run `ticktick auth login` rather than handling a token yourself.

## Usage

Check the options of a subcommand before calling it, because the CLI is young and its flags change between releases.

```bash
ticktick --help
ticktick task create --help
ticktick project list                      # list IDs and names
ticktick project data <projectId> --json   # open tasks of one list
ticktick task get <projectId> <taskId> --json
```

Add `--json` when the output feeds another step; the default output is for people and omits fields. A list in the TickTick app is a project in the CLI, and the CLI takes project IDs, not names, so resolve a name with `ticktick project list` first.

## Conventions

- Write task titles in English using imperative mood, such as "Review PR feedback" or "Submit expense report".
- Do not put `#` before a word in a title, because TickTick turns `#word` into a tag. Write "PR 12", not "PR #12". Remove an unwanted tag with `--tags ""`.
- Give a task a time only when the user names one. Otherwise create it as an all-day task with `--all-day`, the date at midnight in Asia/Tokyo, and `--time-zone Asia/Tokyo`, for example `--due-date 2026-06-08T00:00:00+0900`, so TickTick does not add a timed reminder.
- Leave completion to the user. `task update` changes only the fields it is given; pass `--status 2` or run `task complete` only when the user asks to complete a task, and reopen a task completed by mistake with `--status 0`.
- `task update` needs the task ID twice, as the positional argument and as `--id`, plus `--project`: `ticktick task update <taskId> --id <taskId> --project <projectId> --title "..."`.
- Pass long content with `--content "$(cat file.md)"`, writing the file with the file-write tool first.
- Ask before deleting a task, a list, or a tag.
