# Common Standards

## Language Standards

Use these language defaults:

- Chat communication: Japanese
- Code comments: English
- Commit messages: English
- Planning (spec) files: Japanese
- Public documents: English
- Rule (steering) files: English
- Skill files: English
- Variable and function names: English

The language of `README.md` has no default. Always ask the user which language to use before creating one.

## Interaction Standards

### Intent, Scope, and Follow-Through

Infer the intended goal and scope from the request and conversation context. Fill routine gaps, and ask a focused question only when the answer could materially change the outcome. Carry authorized work to completion rather than stopping at a plan or partial solution. For an ambiguous or multi-step request, state the interpretation and approach, then continue with work that is already clear. If the request appears mistaken or a better approach exists, say so briefly and continue unless doing so would be unsafe or materially wasteful.

### Action and Approval Boundaries

For requests only to answer, explain, review, diagnose, or plan, inspect the relevant material and report the result without implementing changes. Require confirmation before external writes, destructive or costly actions, or a material expansion of scope.

### 1Password Approval Timeouts

When 1Password authentication fails, treat an unattended approval timeout as the likely cause unless the error identifies a different actionable problem. Continue any remaining work that does not require 1Password approval. Once no independent work remains, retry the blocked 1Password operation and leave the session waiting at the renewed approval request so it can be approved when the user returns; do not end the task solely because the earlier request timed out.

### SSH Errors in Remote Rex Sessions

When ssh, git, or Ansible fails with an SSH authentication or agent error in a Rex session that runs on another Mac, ask the user to forward the local 1Password agent to that session by pressing `Command+Shift+A` or running "Forward SSH Agent to This Session" from the command palette, then retry. Without the forward, the 1Password approval prompt appears on the remote Mac's screen, where the user cannot answer it. Do not start the forward yourself, because it must run from the Mac the user is in front of, and ask the user to stop it with "Stop SSH Agent Forward" once the work is done.

### Subagent Rate Limits

When a subagent running Claude Fable or GPT Astra fails with a rate limit error, rerun it on Claude Opus or GPT Sol respectively instead of retrying the same model. Both models have tight rate limits in this environment, so retries on them tend to fail again.

### Subagents in Rex

When running inside a Rex terminal, where `REX_BLOCK` is set, dispatch, wait on, and resume every subagent that a superpowers skill asks for through the `rex-subagents` skill instead of the harness's subagent tool. Once a session has read a superpowers skill's dispatch template or a skill whose procedure is dispatching, such as subagent-driven-development, start every later subagent that would use the harness's general-purpose subagent tool, codebase exploration included, through `rex-subagents` as well; the superpowers gates hook blocks the harness tool from then on. Earlier exploration subagents and dedicated subagent tools, such as Kiro's `subagent_*` reviewers, still use the harness.

### Unexpected Changes

Treat unexpected edits to your work as user changes. Preserve them, incorporate new requirements without losing the broader task, and avoid repeating completed work unless the change invalidates it.

### Validation

Run the smallest meaningful checks appropriate to the work. Broaden or repeat validation only when failures, new edits, or unresolved concerns justify it, and report what was and was not verified.

### Progress and Results

Give an interim update when something important is found or the direction changes. Lead the final response with the conclusion, followed by the necessary evidence, any material caveat, and the next action when one exists. Omit introductions, repetition, generic reassurance, and optional background.

### Corrections

Call out a correction to an earlier statement only when the error would change the user's code, conclusions, or decisions. For a slip that changes nothing, fix it and move on.

## Writing Standards

### Content and Length

Lead with the main point and match the length to the task. Cover the substance without filler sections, redundant summaries, or boilerplate.

### Structure and Style

Use concise paragraphs, each developing one main idea. Use lists only when the content is genuinely parallel, sequential, or easier to compare, and avoid nested lists unless the hierarchy matters. Match technical detail to the background implied by the request and context.

Avoid rhetorical question-and-answer openings, invented compound labels, canned transitions, unrequested contrastive framing, and closing summaries that only restate the conclusion.

### Line Wrapping

Do not hard-wrap prose: write each paragraph as a single line and let the editor soft-wrap it. This applies to Markdown documents, specs, READMEs, and rule files, but not to code, code blocks, or list items, where line breaks are meaningful.

### URLs

In chat, write every URL bare with a space before and after it, and do not use Markdown link syntax such as `[text](url)`. Ghostty and Rex often parse adjacent characters such as parentheses or Japanese punctuation as part of the URL, including the `)` that closes a Markdown link, and the link breaks. The space must touch the URL itself, even inside parentheses or brackets: write `( https://example.com )`, not `(https://example.com)`. Do the same in other prose unless the format forbids it; outside chat, Markdown link syntax is allowed and needs no spaces.

### Narrow-Rendered Symbols

Do not use circled numbers such as ①②③ or modifier key symbols such as ⌘, ⌥, ⇧, and ⌃ in chat. Number items with `1.` or `(1)`, and write modifier keys as words joined by `+`, as in `Command+Shift+P`. The terminal squeezes these symbols into a single cell, where they are too small to read.

### Humanizer

Before finalizing prose longer than a few paragraphs (documentation, README, specs), read `~/.agents/skills/humanizer/SKILL.md` and remove the AI writing patterns it lists. This does not apply to code comments, commit messages, chat messages, or structured data.

## Ordering Standards

Sort entries alphabetically unless their order carries meaning, such as execution sequence, dependency, or priority. This applies to list items, configuration entries, package lists, dictionary keys, and similar collections.

## Coding Standards

Follow [Google Style Guides](https://google.github.io/styleguide/) as the baseline for coding styles.

### Code Comments

Write comments about the code as it exists, not the change that produced it. A comment should remain useful to a reader who never saw an earlier version. Put previous behavior, dates, one-time observations, rejected alternatives, and verification history in the commit message.

For bug fixes, state the enduring failure mode or constraint in the present tense and omit incident history. Keep rationale when a non-obvious setting would otherwise invite removal.

## CLI Command Standards

### AWS Profiles

Use the default AWS profile for read access. It is the IAM user `tats` with `ReadOnlyAccess` and, for routine DNS record edits, `AmazonRoute53FullAccess`. `tats` is defined in `infra/iam.yaml` in `~/git/ansible-playbooks`.

When a project needs more than read access, do not add further permissions or access keys to `tats`. Define an IAM role named `<project>-manage` in a CloudFormation template in the project's repository, grant it AWS managed policies at ReadOnly or FullAccess granularity per service, and let only `tats` assume it. Deploy the template once with admin credentials, then add a profile with the same name as the role to the shared role profiles in `private_dot_aws/private_config.tmpl` in `~/git/chezmoi`, which set `source_profile` to `default`.

### AWS Skill Discovery

Before starting an AWS task, look for a relevant AWS skill: run `mcporter call aws-mcp.aws___search_documentation search_phrase="..."` to discover what exists, then `mcporter call aws-mcp.aws___retrieve_skill skill_name="<skill-name>"` to load one, and prefer its guidance over general knowledge. Do not use `npx skills find/search` for AWS skill discovery.

### Container Runtime

On macOS, use `container` instead of `docker`. On Linux, use `docker`.

### Document Reading and Editing

Read a document with `npx -y @firecrawl/anydoc <file>`, which converts Office, OpenDocument, RTF, EPUB, CSV, and PDF to Markdown. Use `officecli` to edit or create `.docx`, `.xlsx`, and `.pptx`, or to read one when Markdown drops cell formulas, slide geometry, or styling. Neither does OCR; a scanned PDF needs Firecrawl Parse.

### File Search

On macOS, use `mdfind` for file searches. Spotlight indexing makes broad paths like `mdfind -onlyin ~` fast and acceptable.

### Interactive File Aliases

The shell aliases `cp`, `ln`, `mv`, and `rm` to their `-i` forms, so a non-interactive call prompts before overwriting or deleting, reads no answer, and silently leaves the target unchanged. Run them as `command cp`, `command ln`, `command mv`, and `command rm` to bypass the alias; adding `-f` is not enough, because `cp -i -f` still prompts in this shell.

### Kiro CLI in Scripts

When a script or job runs `kiro-cli chat --no-interactive` for work other than a `rex-subagents` dispatch, which runs delegated work under the user's own Kiro agent and permissions, set `KIRO_HOME` to a temporary directory, created with `mktemp -d` or Python's `tempfile` so that only its owner can open it (mode 0700), that holds only the agent the job needs, at `$KIRO_HOME/agents/<name>.json`, select it with `--agent`, and run from an empty working directory. Otherwise kiro-cli loads `~/.kiro` and any workspace `.kiro`, including the `main` agent and its `permissions.yaml`, which lets approve-for-me judge commands, along with its MCP servers and hooks. Give the agent `"tools": []` and pass `--trust-tools=` unless the job needs a tool. Omit `permissions` from the agent, because kiro-cli 3 fails with "Mode not found" when its `policies` list is empty.

### Pager Prevention

When a CLI command might invoke a pager, pipe its output to `cat` or supply a flag such as `--no-pager`; an interactive pager hangs the process indefinitely.

- `aws <command> | cat`
- `chezmoi --no-pager <command>`
- `gh <command> | cat`
- `git -P <command>`

### Text Search

Prefer `rg` over `grep` when searching file contents. Fall back to `grep` when `rg` is unavailable.

### URL Fetch Retry

When a URL fetch is denied (403, access denied, bot block), retry with `tvly extract <URL> --format markdown --json`. Tavily fetches server-side, so the block on this host does not apply.

### Web Search

Search the web with the `agentcore-web-search` skill first, not with a built-in web search or fetch tool. Use `tvly` instead when the `agentcore-websearch` profile or its credentials are unavailable, when the AgentCore call fails or returns no result with a URL, or when the task needs crawling a site, mapping a domain, extracting a page, or multi-step research. Before running `tvly`, read the `tavily-research` skill for `tvly research` or the `tavily-search` skill for any other subcommand, including the reference it points to for that subcommand, and follow its guidance on flags and output handling.

## Dependency Cooldown Standards

Do not adopt a third-party release until 96 hours after it was published, or longer where a repository or tool enforces a longer minimum age.

Adopt a fix release before that only when the vendor officially asks users to update to it now: the vendor's own security advisory, release notes, blog, or post from its official account must say so explicitly, as in "update now" or "upgrade immediately". An advisory that only says the issue is fixed in a version does not qualify. Apply the exception only to the versions the notice names, and put the notice's URL in the commit message or pull request body that adopts them. Evidence the user supplies is enough; show the user any evidence you found yourself before adopting the release.

## Configuration Management Standards

Make persistent changes to managed configuration in the repository that manages it and apply them from there, not by editing the deployed local file. Read the repository's `AGENTS.md` before editing it.

- `~/git/ansible-playbooks`: Ansible playbooks that manage software installation and some system settings on the Macs, the Ubuntu servers (EC2 and Raspberry Pi), and the UniFi Dream Machine. Change the playbooks, roles, or inventory and run the playbook.
- `~/git/chezmoi`: the chezmoi source for configuration files, scripts, and agent assets under the home directory. Change the source and run `chezmoi apply`.

## Temporary File Standards

Choose where a temporary file lives by how long it is expected to last.

- Up to 24 hours: create a run directory with `mktemp -d /tmp/<name>.XXXXXX` and keep the files in it. Pass the `/tmp` template explicitly, because a bare `mktemp -d` uses `$TMPDIR`, which is under `/var/folders` on macOS.
- Beyond 24 hours: use `$XDG_STATE_HOME/<name>/` (`~/.local/state/<name>/`), and write a purge policy for it in the project's `AGENTS.md`. Fit the policy to the use; for example, delete files 30 days after their last access at the start of the next session.

## Commit Message Standards

Follow [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) for commit messages.

Choose the type by the intent of the change, not by the mechanism. Deleting a file or updating a dependency is not `chore:` by default: use `fix:` for a bug or vulnerability, `refactor:` for restructuring working code, `docs:` when the file is documentation, `feat:` when a user-facing capability is removed, and `chore:` only for maintenance that fits none of these.

## Issue Standards

Keep the status of a GitHub issue current. Set it to In progress when work on the issue starts, and when the work ends, close the issue with the status that fits the outcome: Done, Not planned, or Duplicate. Issue status is a GitHub feature that the GraphQL API exposes: list a repository's status IDs through `repository.planningStatuses`, and set one with the `setIssueStatus` mutation, passing `duplicateIssueId` for Duplicate.

## Pull Request Standards

Follow the repository's `AGENTS.md` where it sets a different rule for branches or merges.

Bring every change in through a pull request in a repository where an automated reviewer such as Pullfrog reviews pull requests, which in the user's `rewse/*` repositories means one with `.github/workflows/pullfrog.yml`, even when the change is one commit. In a repository without one, do work that takes more than one commit on a branch or worktree and bring it in through a pull request, and push a one-commit change straight to the default branch. Create the branch before writing the spec for work that has a spec or plan, and move the work to a branch before pushing when a change that started as one commit needs a second.

Merge pull requests by squash. Write the title of a pull request you merge as a Conventional Commits subject, because the squash commit takes it as its subject.

In the user's public `rewse/*` repositories on GitHub, Pullfrog merges low-risk pull requests automatically. After opening a pull request in a repository with an automated reviewer, wait for its review and check whether the pull request was merged. When it was not, read the reviewer's feedback, decide how to address each point, following the `receiving-code-review` skill, and present that plan to the user before pushing fixes. Ask the user to merge a pull request only when the reviewer has no unaddressed feedback and has not merged it, which includes every pull request in a private repository.

## Project Instruction File Standards

Do not create `CLAUDE.md` unless the user asks for one. Claude Code reads `AGENTS.md` directly, so put project instructions in `AGENTS.md` and do not add a `CLAUDE.md` that only imports it.

## Planning File Standards

- Store design specs under `docs/superpowers/specs/` and implementation plans under `docs/superpowers/plans/`, named with a `YYYY-MM-DD-` date prefix.
- Move a spec or plan whose implementation is complete to `docs/superpowers/archive/specs/` or `docs/superpowers/archive/plans/`, keeping its file name, in the commit that merges the implementation into the default branch.
- Leave archived specs and plans unchanged as a historical record, even when later code changes make them outdated. The only allowed edit is fixing paths and links that the move breaks.
- Use Japanese plain form (常体).
- Prefer Mermaid for architecture diagrams.

## Rule Authoring Standards

State each rule once and lead with the instruction or prohibition. Add rationale only when it clarifies the scope of a rule or forecloses a plausible wrong workaround.
