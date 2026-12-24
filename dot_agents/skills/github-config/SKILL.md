---
name: github-config
description: Use when creating a rewse/* GitHub repository, or when creating, changing, or reviewing anything under .github (workflows, dependabot.yml), .pre-commit-config.yaml, linter settings in pyproject.toml or pyrightconfig.json, tool configuration files such as cliff.toml, or repository settings such as rulesets, secrets, merge methods, and security features in a rewse/* repository.
---

# GitHub Configuration

## Scope

Keep `.github` consistent across the `rewse/*` repositories cloned under `~/git`. A repository may differ only for a reason stated in this skill or in its own `AGENTS.md`. Forks of upstream projects are out of scope, and projects on gitlab.aws.dev follow the `gitlab-config` skill.

## New repository setup

Every repository allows only squash merges, has Dependabot alerts and Dependabot security updates enabled, and runs [Pullfrog](https://pullfrog.com/), which reviews pull requests, fixes failing CI on them, and labels new issues. In a public repository, Pullfrog's approval also auto-merges Dependabot pull requests and the owner's own. A private repository cannot have the rulesets that auto-merge needs on GitHub Free, so `rewse/actions/dependabot-review` merges its Dependabot pull requests instead. Set them up when the repository is created:

1. Allow only squash merges: `gh api -X PATCH repos/rewse/<repo> -F allow_merge_commit=false -F allow_rebase_merge=false -F allow_squash_merge=true -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=BLANK`. The squash commit body stays blank because the commit list repeats every step of a feature branch and a Dependabot body carries whole release notes; the `(#N)` suffix in the subject links to the pull request. In a public repository, also allow auto-merge with `-F allow_auto_merge=true`, which Pullfrog's merges need.
2. Enable Dependabot alerts and Dependabot security updates. Security updates open a pull request as soon as an advisory is published, regardless of the weekly schedule. They also ignore the cooldown, which Dependabot cannot apply to them, so a fix release gets no minimum package age; the Pullfrog review in a public repository, or `dependabot-review` in a private one, is the only check before it merges. The Pullfrog review rejects a version published less than 96 hours earlier unless the pull request body or a collaborator's comment links a vendor notice that explicitly asks users to update to it now.
3. Install the Pullfrog GitHub App on the repository, and register the Pullfrog Bedrock API key as the Actions secret `AWS_BEARER_TOKEN_BEDROCK` by piping it from `op read` into `gh secret set AWS_BEARER_TOKEN_BEDROCK --repo rewse/<repo>`, so it never reaches the terminal. Add the repository to the `public` or `private` list in `pullfrog/configure.sh` in `rewse/actions`, and add its pre-push hook as `pullfrog/pre-push/<repo>.sh`. The `pullfrog` section of the `rewse/actions` README describes these files.
4. In a private repository only, register `DEPENDABOT_APP_CLIENT_ID`, `DEPENDABOT_APP_PRIVATE_KEY`, and `BEDROCK_API_KEY` as Dependabot secrets with `gh secret set --app dependabot`, not as Actions secrets, because a workflow that Dependabot starts reads only Dependabot secrets. The client ID and the private key file are in the 1Password item `rewse-dependabot-review`; the Bedrock API key belongs to the IAM user `dependabot-review` that the `rewse/actions` README describes. Pipe them from `op read` so they never reach the terminal. Confirm that the `rewse-dependabot-review` App is installed on the repository. The review fails on every Dependabot pull request until all three secrets exist.
5. Add the files described below: `.github/dependabot.yml`, the workflows, and `.pre-commit-config.yaml`.
6. Once these files are on the default branch, create the branch ruleset `Protect main` in a public repository (see [Rulesets](#rulesets)), because it rejects direct pushes and the setup commits go straight to the default branch.
7. If the repository has a `release.yml`, create the tag ruleset `Protect release tags` (see [Rulesets](#rulesets)).
8. Once `pullfrog.yml` is on the default branch, which makes the repository active in Pullfrog, run `pullfrog/configure.sh <repo>` in `rewse/actions`; the Pullfrog CLI rejects a repository that is not active yet, and until the script runs Pullfrog uses its defaults, which never approve or merge. In a public repository, also turn on Review PRs > Include PRs opened by bots in the Pullfrog console, which the CLI cannot set.

## Dependabot

Give every repository a `.github/dependabot.yml` that covers `github-actions` and each package ecosystem it uses (`docker`, `npm`, `pre-commit`, `uv`).

- Each entry runs weekly. The `docker` entry in `rewse/actions` runs daily, because its TruffleHog image updates are released to every repository.
- Each entry groups all updates of the ecosystem into one pull request.
- Each entry sets `cooldown.default-days: 5`, because Dependabot counts whole days and 4 can admit a release about 80 hours after publication, short of the 96-hour minimum package age. zizmor asks for at least 7 days, so end each `default-days: 5` line with `# zizmor: ignore[dependabot-cooldown]` and the reason instead of raising the value.
- Exempt `rewse/*` from the cooldown in the `github-actions` entry, since those are our own actions.
- Keep Ubuntu container images on an LTS release. In the `docker` entry, ignore `version-update:semver-major` and `version-update:semver-minor` for each Ubuntu image (for example, `dependency-name: ubuntu/ubuntu`), so Dependabot still updates the digest of the current tag but never proposes an interim release such as 26.10, whose nine-month support window is too short for a base image. Move to the next LTS by hand.

## Workflows

### Every workflow

- In a repository with `.github/workflows/actions.lock`, write each workflow step's `uses:` with a full version tag (`@vX.Y.Z`), except `./` local actions and `docker://` images, which take no tag. `gh actions-lock` pins each tag, and the actions it uses in turn, to a commit in the lockfile; rerun it after any change to a `uses:`, including a version change, and never edit the lockfile by hand. Dependabot updates the lockfile together with the tag.
- Pin reusable workflow calls (`jobs.<id>.uses`) and every `uses:` inside an `action.yml` to a full commit SHA followed by `# vX.Y.Z` in every repository, because the lockfile covers neither, and pin every `uses:` this way in a repository without the lockfile. Never reference a branch or a partial tag such as `v4`.
- Set top-level `permissions` to `contents: read` and grant anything more on the job that needs it.
- Set `persist-credentials: false` on `actions/checkout`.
- Give every job a `name`.
- Use Node.js 24 unless a dependency's `engines` rules it out, and read the Python version from `.python-version`.
- Give each repository's scheduled workflows their own cron minutes so they do not run at the same time.
- Name a workflow file after the tool it runs or the job it does (`gitleaks.yml`, `dependency-scan.yml`, `release.yml`), use the `.yml` extension, and never rename `release.yml`, because PyPI and npm Trusted Publishing are bound to that file name.

### Specific workflows

Every repository has `gitleaks.yml`, `pullfrog.yml`, and `trufflehog.yml`, every private repository has `dependabot-review.yml`, and every repository with a package lockfile (`uv.lock` or `package-lock.json`) has `dependency-scan.yml`.

- `dependabot-review.yml`, in a private repository only, calls `rewse/actions/dependabot-review`. It needs the Dependabot secrets from [New repository setup](#new-repository-setup).
- `pullfrog.yml` is the workflow that Pullfrog dispatches on the default branch. Keep the `workflow_dispatch` inputs `prompt` and `name` of Pullfrog's template, because Pullfrog's server sends them. Run the agent with `rewse/actions/pullfrog`, not `pullfrog/pullfrog` directly, because that wrapper pins the Pullfrog release in one place, where `rewse/actions` reviews each update and releases it through its auto-tag gate; Pullfrog's review leaves a direct `pullfrog/pullfrog` pin in a workflow to a human. After changing that step, run `gh actions-lock --relock`, since a plain run does not record the wrapper's nested `pullfrog/pullfrog` pin. Before that step, run `astral-sh/setup-uv`, `rewse/actions/setup-safe-chain`, and, in a repository that uses npm, `actions/setup-node`, so the pre-push hook can run the repository's checks. Pass `AWS_REGION`, `BEDROCK_MODEL_ID`, and the secret `AWS_BEARER_TOKEN_BEDROCK` to that step in `env:`, and give the job `id-token: write`. Add any service the tests need, as `rewse/gnucash-quick-expense` does for PostgreSQL.
- `gitleaks.yml` runs on push, pull request, and a weekly schedule.
- `trufflehog.yml` runs as a weekly sweep through `rewse/actions/trufflehog`, which pins the TruffleHog image so that Dependabot updates it with the action. Exclude a detector (`--exclude-detectors`) or a path (`--exclude-paths`) in its `extra-args` only in a repository where it reported a false positive, and state the reason in a comment.
- `dependency-scan.yml`, in every repository with a package lockfile, installs dependencies through Aikido Safe Chain and calls the OSV-Scanner reusable workflow, but on pull requests calls `osv-scanner-reusable-pr.yml` instead, which fails only on vulnerabilities the pull request introduces, so one already on the default branch does not block every pull request, including the one that fixes it. Pass `upload-sarif: false` in a private repository, since Code Scanning there requires GitHub Code Security.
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
- Require a pull request before merging, with no required approvals and squash as the only allowed merge method. A production fork whose upstream upgrades merge with a merge commit, such as `rewse/teslamate`, also allows merge commits.
- Require the job names in `test.yml` (`Test`, or each job where they differ, as in `rewse/actions`) and `lint.yml` (`pre-commit`) to pass, with GitHub Actions (app ID 15368) as their source and without requiring the branch to be up to date. A repository without one of these workflows requires only the checks it has.
- Let only the repository admin role bypass it, and only on pull requests (bypass mode `pull_request`).

The required checks stop a pull request, including a Dependabot one, from being merged while CI fails, and Pullfrog's auto-merge waits for them; without at least one, Pullfrog approves but does not merge. The pull request rule rejects every direct push to the default branch, including a commit whose checks already passed on another branch, and the bypass only lets the admin merge a pull request whose checks fail or that nobody approved. Never add the Pullfrog App to the bypass list, because its pushes must stay off the default branch.

### Protect release tags

Give every repository with a `release.yml` the tag ruleset `Protect release tags`:

- Target `refs/tags/v*`.
- Restrict creation, update, and deletion.
- Let only the repository admin role bypass it. In `rewse/actions`, the release-only App that `trufflehog-auto-tag.yml` uses may bypass it too, because that workflow tags TruffleHog image updates automatically.

A tag pushed with a GitHub App token starts `release.yml`, and the Pullfrog App and the dependabot-review App hold `contents: write` across the repositories, so a leaked App key could otherwise publish to npm or PyPI.

## Tool configuration

Keep tool configuration at the path the tool reads by default (for example, `cliff.toml` at the repository root) so it works locally without extra flags.
