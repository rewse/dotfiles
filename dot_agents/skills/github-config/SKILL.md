---
name: github-config
description: Use when creating a rewse/* GitHub repository, or when creating, changing, or reviewing anything under .github (workflows, dependabot.yml), .pre-commit-config.yaml, linter settings in pyproject.toml or pyrightconfig.json, tool configuration files such as cliff.toml, or repository settings such as rulesets, secrets, merge methods, and security features in a rewse/* repository.
---

# GitHub Configuration

## Scope

Keep `.github` consistent across the `rewse/*` repositories cloned under `~/git`. A repository may differ only for a reason stated in this skill or in its own `AGENTS.md`. Forks of upstream projects are out of scope, and projects on gitlab.aws.dev follow the `gitlab-config` skill.

## New repository setup

Every repository allows only squash merges and has Dependabot alerts and Dependabot security updates enabled, and every repository has the three `dependabot-review` secrets. Set them up when the repository is created:

1. Allow only squash merges: `gh api -X PATCH repos/rewse/<repo> -F allow_merge_commit=false -F allow_rebase_merge=false -F allow_squash_merge=true -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=BLANK`. The squash commit body stays blank because the commit list repeats every step of a feature branch and a Dependabot body carries whole release notes; the `(#N)` suffix in the subject links to the pull request.
2. Enable Dependabot alerts and Dependabot security updates. Security updates open a pull request as soon as an advisory is published, regardless of the weekly schedule. They also ignore the cooldown, which Dependabot cannot apply to them, so a fix release gets no minimum package age; `dependabot-review` is the only check before it merges.
3. Register `DEPENDABOT_APP_CLIENT_ID`, `DEPENDABOT_APP_PRIVATE_KEY`, and `KIRO_API_KEY` as Dependabot secrets with `gh secret set --app dependabot`, not as Actions secrets, because a workflow that Dependabot starts reads only Dependabot secrets. The client ID and the private key file are in the 1Password item `rewse-dependabot-review`, and the Kiro API key is the `credential` of `Kiro`; pipe them from `op read` so they never reach the terminal. The review fails on every Dependabot pull request until all three exist.
4. Confirm that the `rewse-dependabot-review` App is installed on the repository.
5. In a public repository, create the branch ruleset `Protect main` (see [Rulesets](#rulesets)).
6. If the repository has a `release.yml`, create the tag ruleset `Protect release tags` (see [Rulesets](#rulesets)).
7. Add the files described below: `.github/dependabot.yml`, the workflows, and `.pre-commit-config.yaml`.

## Dependabot

Give every repository a `.github/dependabot.yml` that covers `github-actions` and each package ecosystem it uses (`docker`, `npm`, `pre-commit`, `uv`).

- Each entry runs weekly. The `docker` entry in `rewse/actions` runs daily, because its TruffleHog image updates are released to every repository.
- Each entry groups all updates of the ecosystem into one pull request.
- Each entry sets `cooldown.default-days: 5`, because Dependabot counts whole days and 4 can admit a release about 80 hours after publication, short of the 96-hour minimum package age. zizmor asks for at least 7 days, so end each `default-days: 5` line with `# zizmor: ignore[dependabot-cooldown]` and the reason instead of raising the value.
- Exempt `rewse/*` from the cooldown in the `github-actions` entry, since those are our own actions.
- Keep Ubuntu container images on an LTS release. In the `docker` entry, ignore `version-update:semver-major` and `version-update:semver-minor` for each Ubuntu image (for example, `dependency-name: ubuntu/ubuntu`), so Dependabot still updates the digest of the current tag but never proposes an interim release such as 26.10, whose nine-month support window is too short for a base image. Move to the next LTS by hand.

## Workflows

### Every workflow

- Pin every `uses:`, including reusable workflows, to a full commit SHA followed by `# vX.Y.Z`. Do not reference tags or branches, because a tag can be moved to malicious code; Dependabot keeps the pins current.
- Set top-level `permissions` to `contents: read` and grant anything more on the job that needs it.
- Set `persist-credentials: false` on `actions/checkout`.
- Give every job a `name`.
- Use Node.js 24 unless a dependency's `engines` rules it out, and read the Python version from `.python-version`.
- Give each repository's scheduled workflows their own cron minutes so they do not run at the same time.
- Name a workflow file after the tool it runs or the job it does (`gitleaks.yml`, `dependency-scan.yml`, `release.yml`), use the `.yml` extension, and never rename `release.yml`, because PyPI and npm Trusted Publishing are bound to that file name.

### Specific workflows

Every repository has `dependabot-review.yml`, `gitleaks.yml`, and `trufflehog.yml`, and every repository with a lockfile has `dependency-scan.yml`.

- `dependabot-review.yml` calls `rewse/actions/dependabot-review`. It needs the Dependabot secrets from [New repository setup](#new-repository-setup).
- `gitleaks.yml` runs on push, pull request, and a weekly schedule.
- `trufflehog.yml` runs as a weekly sweep through `rewse/actions/trufflehog`, which pins the TruffleHog image so that Dependabot updates it with the action. Exclude a detector (`--exclude-detectors`) or a path (`--exclude-paths`) in its `extra-args` only in a repository where it reported a false positive, and state the reason in a comment.
- `dependency-scan.yml`, in every repository with a lockfile, installs dependencies through Aikido Safe Chain and calls the OSV-Scanner reusable workflow, but on pull requests calls `osv-scanner-reusable-pr.yml` instead, which fails only on vulnerabilities the pull request introduces, so one already on the default branch does not block every pull request, including the one that fixes it. Pass `upload-sarif: false` in a private repository, since Code Scanning there requires GitHub Code Security.
- `lint.yml` runs `uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files` after `rewse/actions/setup-safe-chain`, so the hook environments are installed through Safe Chain. Set setup-uv's `cache-dependency-glob` to `.github/workflows/lint.yml` and `.pre-commit-config.yaml`, because the job runs only the tools pinned there and the default globs match only project dependency files, or none, which leaves the cache never invalidated.
- `test.yml` runs the tests; do not run them in `dependency-scan.yml`.

### Aikido Safe Chain

Install Aikido Safe Chain with `rewse/actions/setup-safe-chain`, which takes the newest immutable release at least 96 hours old and verifies its checksum; do not pipe an installer from a branch into `sh`.

## pre-commit

Give every repository a `.pre-commit-config.yaml` with the hooks for the languages it contains, which match what Zed runs:

- Everywhere: actionlint, check-jsonschema, and zizmor.
- Python: basedpyright and ruff.
- Shell scripts: shellcheck.
- Ansible: ansible-lint.

Pin each `rev:` to a full commit SHA followed by `# frozen: vX.Y.Z`. Set basedpyright's `typeCheckingMode = "standard"` in `pyproject.toml` or `pyrightconfig.json`. Set ruff's `lint.isort` to `force-single-line = true` with `single-line-exclusions = ["collections.abc", "typing"]` to keep Google style's one import per line. Run `uvx --with pre-commit-uv==4.3.0 pre-commit@4.6.2 run --all-files` before committing.

## Rulesets

Private repositories cannot have rulesets on GitHub Free.

### Protect main

Give every public repository the branch ruleset `Protect main`:

- Target the default branch (`~DEFAULT_BRANCH`).
- Block force pushes and deletion.
- Require the job names in `test.yml` (`Test`, or each job where they differ, as in `rewse/actions`) and `lint.yml` (`pre-commit`) to pass, with GitHub Actions (app ID 15368) as their source and without requiring the branch to be up to date. A repository without one of these workflows requires only the checks it has.
- Let only the repository admin role bypass it, always.

The required checks stop a pull request, including a Dependabot one, from being merged while CI fails, and the bypass keeps direct pushes of one-commit changes working, since a new commit has no check results yet.

### Protect release tags

Give every repository with a `release.yml` the tag ruleset `Protect release tags`:

- Target `refs/tags/v*`.
- Restrict creation, update, and deletion.
- Let only the repository admin role bypass it. In `rewse/actions`, the release-only App that `trufflehog-auto-tag.yml` uses may bypass it too, because that workflow tags TruffleHog image updates automatically.

A tag pushed with a GitHub App token starts `release.yml`, and the dependabot-review App holds `contents: write` across the repositories, so a leaked App key could otherwise publish to npm or PyPI.

## Tool configuration

Keep tool configuration at the path the tool reads by default (for example, `cliff.toml` at the repository root) so it works locally without extra flags.
