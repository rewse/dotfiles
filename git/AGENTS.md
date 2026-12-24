# Repository Location

Before starting a git-related task, check whether the target repository is already cloned under `~/git`. Reuse the existing clone when it is present. When it is not, clone it into `~/git` and work there. Do not clone into any other directory.

# Updating Before Working

Run `git pull` in the target repository before making any change, and check out the default branch first when the clone is on a stale feature branch. The remote often carries commits that are not in the local clone, and building on an outdated base means the work has to be rebased or reapplied later.

# Python Lockfiles

Run `uv lock` with an empty user-level configuration, for example `XDG_CONFIG_HOME=$(mktemp -d /tmp/uvcfg.XXXXXX) uv lock`. Otherwise the `exclude-newer` settings in the user's `uv.toml` are written into `uv.lock`, and `uv sync --locked` in CI, which lacks them, rejects the lockfile as stale.

# GitHub Configuration

Read the `github-config` skill before creating a `rewse/*` repository and before creating, changing, or reviewing anything under `.github`, `.pre-commit-config.yaml`, linter settings in `pyproject.toml` or `pyrightconfig.json`, tool configuration files such as `cliff.toml`, or repository settings such as rulesets, secrets, and merge methods, even for a one-line edit. It holds the rules that keep these consistent across the `rewse/*` repositories.

Even when an edit seems too small to need the skill, pin each workflow step's `uses:` in a repository with `.github/workflows/actions.lock` to a full version tag (`@vX.Y.Z`) and rerun `gh actions-lock` after any change to one, and pin reusable workflow calls, every `uses:` inside an `action.yml`, and every `uses:` in a repository without that lockfile to a full commit SHA followed by `# vX.Y.Z`. Set top-level workflow `permissions` to `contents: read` and grant anything more on the job that needs it, and never rename `release.yml`, because PyPI and npm Trusted Publishing are bound to that file name.

Fix lint and type findings instead of suppressing them. Suppress one only where the rule conflicts with a deliberate design or the cause lies outside the repository, and state the reason on the same line.

# Repository Security Settings

Keep every GitHub security feature that `gh secure` checks turned on in every repository of the `rewse` account: private vulnerability reporting, secret scanning with push protection, Dependabot alerts and security updates, and CodeQL default setup. Check a repository with `gh secure status --repo rewse/<repo>`. Turn a missing feature on with `gh api` for that feature, not with `gh secure --yes`, which also adds legacy branch protection on top of the `Protect main` ruleset. `gh secure` reports branch protection as off whenever legacy branch protection is absent, because it does not count rulesets, so the result says nothing either way. Check instead that `gh api repos/rewse/<repo>/rulesets` lists an active `Protect main` ruleset.

These repositories are exceptions:

- Archived repositories: leave them as they are.
- Private repositories: GitHub Free offers them only the Dependabot features, so turn on those alone.
- Forks: leave them as they are, except a fork run in production, such as `rewse/teslamate`. In such a fork, protect the default branch with `Protect main` as in the other public repositories, allowing merge commits as well when its upstream upgrades merge with one, and turn on only the security features that report without opening pull requests: secret scanning with push protection, Dependabot alerts, and CodeQL default setup. Keep Dependabot security updates off, and limit `.github/dependabot.yml` to the actions that only the fork's own workflows use, because pull requests for anything upstream also uses duplicate upstream's and conflict at the next upgrade. GitHub does not run version updates on a fork until Dependabot version updates is enabled under Settings > Advanced Security, so enable it there once. Keep private vulnerability reporting off so that reports go to upstream.
