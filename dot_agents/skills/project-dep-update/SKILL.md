---
name: project-dep-update
description: Update dependencies for the user's personal projects in ~/git, including OSV-Scanner, uv, and npm dependencies, then open pull requests and verify their checks. Use when the user asks to update, refresh, or maintain dependencies across these personal projects or invokes project-dep-update directly.
---

# Project Dependency Update

Update the following projects in `~/git` according to the procedure:

- enecoq-data-fetcher
- stock-price-fetcher
- textlint-config-rewse
- textlint-rule-ja-space-around-phrase
- zenn-content

## 1. git pull

1. Run `git pull --rebase`
2. Run `git switch -c chore/update-dependencies-YYYY-MM-DD` with today's date

## 2. Update OSV-Scanner

1. Check the latest version number from https://github.com/google/osv-scanner-action/releases
2. If `.github/workflows/dependency-scan.yml` exists in the project, update the OSV-Scanner version to the latest, keeping each `uses:` pinned to the release's full commit SHA followed by `# vX.Y.Z`

## 3. Determine if uv project or npm project

1. If it's a uv project, proceed to step 4
2. If it's an npm project, proceed to step 5

## 4. uv Project

1. Run `uv lock --upgrade --dry-run` to display packages to be updated
2. Run `uv lock --upgrade` to update dependencies
3. Review the updates
4. Run tests if available
5. Commit the changes

## 5. npm Project

1. Run `npm outdated` to display packages to be updated
2. Run `npm update` to update dependencies
3. Run `npm outdated` again to verify the updates
4. Run tests if available
5. Commit the changes

## 6. Pull requests

Execute this step after completing step 4 or 5 for all projects. Every project runs Pullfrog, so each change goes in through a pull request:

1. Run `git push -u origin HEAD` and `gh pr create --fill` in each project
2. Run `gh pr checks --watch` in each project to wait for the checks to pass
3. Run `gh pr view --json state | cat` in each project to confirm that Pullfrog merged the public projects' pull requests; list the URLs of any pull request it did not merge, including stock-price-fetcher's, which is private, and ask the user to merge them

## Notes

- When an update introduces a breaking change, adapt the code to it before committing
- Follow Conventional Commits (e.g., `chore: update dependencies`)
- If tests fail, explain the error and ask whether it's acceptable to ignore it
