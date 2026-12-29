# Repository rules

Keep this file limited to repository-specific constraints that cannot be inferred from the source tree or standard chezmoi behavior.

## 1Password

- Store the credentials that chezmoi templates read in the `chezmoi` vault, and keep credentials for different systems in separate items. Skills may tell an agent to read a credential from another vault at run time, as the `gnucash` skill does from the vault it shares with other GnuCash tools.
- Use `System - Consumer` only when both parts identify the credential. Use the complete product or service name for System and a stable username or service account for Consumer. Omit a part instead of filling it with a generic purpose, category, access key ID, client ID, UUID, MAC address, or other machine identifier.
- Use one-part names when appropriate: `Zabbix MCP Server` has no distinguishing Consumer, while `Tats Shibata` and `id_ed25519` have no meaningful System.
- Use item IDs in committed Secret References so item renames do not break templates.
- Put a secret that a tool reads from an environment variable in `dot_config/environment/private_<system>.sh.tmpl`, one file per system, and have that tool's script or wrapper source it, so other commands never inherit it. `dot_zshenv.tmpl` and `dot_zshrc.tmpl` source only the files every shell needs (currently `cache.sh`), and must not hold secrets themselves, because they deploy with mode 0644. Put a secret that only an unattended job reads in a key-only file under `dot_config/<job>/private_<name>.tmpl`, and list the directory in `.chezmoiignore` for hosts that do not run the job.

## Agent assets

| Asset | Source and distribution |
|---|---|
| Custom rules | Author in `.chezmoitemplates/rules/`, render through `dot_agents/rules/`, and symlink into Claude and Kiro. `dot_codex/AGENTS.md.tmpl` includes every file in that directory by glob, so do not add an include for a new rule. |
| Custom skills | Write user-invoked workflows as skills too, not as commands. Author in `dot_agents/skills/<name>/SKILL.md` and add directory symlinks for Claude and Kiro. Codex discovers `$HOME/.agents/skills` directly, so do not add skills to `dot_codex/AGENTS.md.tmpl`. The `description` frontmatter must cover every intended trigger context; name the categories of intent rather than listing example phrases, because descriptions load on every request. |
| External rules | Configure files in `dot_agents/.chezmoiexternal.yaml`, then symlink them into Claude and Kiro and include them in `dot_codex/AGENTS.md.tmpl`. |
| External skills | Add `install_skills [--branch <branch>] <owner/repo> <skill>...` to `run_install-skills.sh`, or pass `'*'` when the repository's skills reference each other. The branch defaults to `main`; pass `--branch` when the upstream's default branch differs, because the script never reads the default branch from GitHub. Put any idempotent post-install patch immediately after its install call. |

Prefer a skill to an always-loaded rule for task-specific reference material. When changing servers in `dot_config/mcporter/private_mcporter.json.tmpl`, update both the frontmatter description and server list in `dot_agents/skills/mcporter/SKILL.md.tmpl`.

## AWS

- Keep dependent AWS resource definitions outside this repository. The CloudFormation stacks live in account `070392599442`; recover a template with `aws cloudformation get-template --stack-name <stack> --region <region> | cat` and inspect parameters and outputs with `describe-stacks`.

## Commit types

- Use `docs:` for `AGENTS.md` and files under `docs/`.
- Do not use `docs:` for `dot_*` or `private_dot_*` files; choose `feat:`, `fix:`, `refactor:`, or `chore:` by intent.

## Managed files

- Keep `AGENTS.md` and `docs` listed in `.chezmoiignore` so chezmoi does not deploy them to the home directory.
- Keep files that only Amazon-internal systems use in `~/git/dotfiles-internal`. The mcporter config and skill, the Kiro agent, and the Kiro permissions append their Amazon-internal parts from `~/git/dotfiles-internal/.chezmoitemplates/` when that checkout exists, so put such parts there rather than behind a hostname check here.
- When deleting or renaming a managed file, add its old target path to `.chezmoiremove` with a comment giving the reason, so `chezmoi apply` removes the deployed copy. Skip a path that `~/git/dotfiles-internal` still deploys, because the two applies would keep removing and recreating it.
- Prefix a run script with `run_before_` or `run_after_` only when it must run before or after other targets or scripts, and state that dependency in a comment in the script. Name every other script `run_`.
- Do not manage the whole of `~/.claude/settings.json` or `~/.codex/config.toml` with chezmoi because corporate tools rewrite them. `dot_claude/modify_settings.json.tmpl` only adds this repository's hooks and passes the file through unchanged once they are present; add Claude Code hooks there. `dot_local/bin/executable_track-config-drift` records the history of both files in `~/.local/share/config-drift.git`; add any new path to its `FILES` list.
- `~/.kiro/agents/main.json` renders from a template, so port Kiro's rewrites into `private_dot_kiro/private_agents/private_main.json.tmpl`. Name the `.kiro` directory, its `agents` and `settings` subdirectories, and their files `private_`, because Kiro and corporate tooling reset files under `~/.kiro` to mode 0600 and a 0644 source shows as modified after every apply.
- Kiro CLI runs on the v3 engine. Define its hooks in `private_dot_kiro/hooks/*.json.tmpl` and its tool permissions in `private_dot_kiro/private_settings/private_permissions.yaml.tmpl`, not in the agent. That file enables the approve-for-me policy, which judges shell commands and the other operations its rules do not settle but leaves file operations outside the workspace to a prompt, so add a rule only for an operation that must always be allowed or always prompt, or for a location outside the workspace that Kiro may read or write without asking, as the `fs_read` and `fs_write` allows for `/tmp`, `~/Desktop`, and `~/Downloads` do. It applies to every Kiro agent, including the AIM-managed ones, so allow an MCP tool there only by its exact name. Keep a `permissions` key in `private_dot_kiro/private_agents/private_main.json.tmpl`, because corporate tooling adds `allowedTools` to agent files and v3 replaces an agent that has `allowedTools` but no `permissions` with its built-in default. Do not name the agent `default`; v3 resolves that name to its built-in agent. Choosing the global scope for "Always allow" writes to `~/.kiro/settings/permissions.yaml`, which the next apply overwrites, so port such rules into the template.
- Do not add shell allow rules, or checks in `dot_agents/hooks/executable_redirect-guard-kiro.py`, to stop a particular command or option from running unprompted; leave such commands to approve-for-me. Glob rules match a command only as text, so every option, glob, or config file that changes what an allowed command does would need its own exception. The hook checks only redirect targets, which Kiro strips before matching rules. Running a file the agent wrote in the workspace through a command the classifier approves is an accepted risk.
- Treat a finding that the redirect guard can be bypassed because bash and shlex parse a command differently, or because the command redirects through a symlink it creates, as an accepted risk: close it as not planned and do not extend the parser for it. The hook guards against mistakes, and only a deliberately obfuscated command reaches the gap.
- Rex also writes `~/.codex/hooks.json`, so `dot_codex/modify_private_hooks.json.tmpl` only adds this repository's hooks and passes the file through unchanged once they are present. Add Codex hooks there rather than managing the whole file.
- Keep `private_dot_aws/private_config.tmpl` comment-free because the Codex wrapper rewrites the file through an INI parser.
- If Claude's Bedrock `/model` list disappears, delete `~/.claude/.amzn/state/recommendation-snapshot.json` and start a session. `claude post-install` does not restore the list.

## Superpowers gates

The hooks in `dot_agents/hooks/superpowers-gates/` keep their per-session marks under `~/.local/state/superpowers-gates/`; the hooks delete session directories untouched for more than 30 days whenever they open a session's marks. They parse hook input with `/usr/bin/plutil`, so on hosts without it (Linux) the gates do nothing.

## Validation

Before pushing, run `uvx pre-commit run --all-files` and `uv run python -m unittest discover -s tests`, and commit any files the hooks reformat. Stage new files first, because `--all-files` skips untracked files. CI runs the same hooks, and `core.hooksPath` points at git-defender, so `pre-commit install` cannot run them at commit time.

## Zed

Keep keys in `.chezmoitemplates/zed-settings.json`, including nested keys, in the order used by Zed's bundled `default.json` for the installed version. `dot_config/zed/modify_private_settings.json.tmpl` carries `ssh_connections` over from the live file, because Zed appends to it on every new connection; do not add it to the base settings.
