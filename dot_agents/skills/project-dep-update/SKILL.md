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

1. Run `git switch main` and `git pull --rebase`
2. Run `git switch -c chore/update-dependencies-YYYY-MM-DD` with today's date; if that branch already exists, add a suffix such as `-2`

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

1. In a project whose branch has no commits (`git log main..HEAD` prints nothing), run `git switch main` and `git branch -D <branch>`, and leave it out of the steps below
2. Run `git push -u origin HEAD` and `gh pr create --fill` in each remaining project
3. Wait 1 minute so that the checks are reported, then run `gh pr checks --watch` in each project to wait for them to pass
4. Pullfrog reviews every pull request after its checks pass, which takes several minutes, and merges a public project's pull request when it approves. Run `gh pr view --json state,reviews,commits | cat` in each project every few minutes until every pull request is merged or has a Pullfrog review of its latest commit
5. For each pull request Pullfrog did not merge, read its review and decide how to address each point, following the `receiving-code-review` skill, and present that plan to the user before pushing fixes
6. List the URLs of the pull requests Pullfrog did not merge and that have no unaddressed feedback, including stock-price-fetcher's, which is private, and ask the user to merge them
7. Once every pull request is merged, run `git switch main`, `git pull --rebase`, and `git branch -D <branch>` in each project; `-d` refuses because a squash merge leaves the branch's commits unmerged

## Notes

- When an update introduces a breaking change, adapt the code to it before committing
- Follow Conventional Commits (e.g., `chore: update dependencies`)
- If tests fail, explain the error and ask whether it's acceptable to ignore it
