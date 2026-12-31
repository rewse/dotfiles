---
name: issue-pr-format
description: Use when writing or editing the title or body of an issue, ticket, pull request, or merge request on any platform (GitHub, GitLab, Bitbucket, Jira, and similar), including bug reports, requests for someone to carry out steps, feature requests, and fix or other changes.
---

# Issue and Pull Request Format

## Overview

Every issue and pull request body follows one of five types below: the headings in the order shown, at the level shown. The Summary alone lets a reader decide from a list or a notification; the sections after it come in the order the reader needs them.

The types apply on every platform. "Issue" includes tickets, and "pull request" or "PR" includes merge requests. Write the headings in the platform's markup, such as `##` in Markdown or `h2.` in Jira.

## Precedence

- When the repository's `AGENTS.md` or a repository-specific skill defines a format, follow it instead.
- Leave bodies that a tool generates or owns, such as Dependabot or Renovate pull requests or issues a sync job rewrites, as they are.
- When editing an existing body, change only the part the request concerns. Convert it to these types only when asked.

## Language

Write the title and body in English. When the user names a language, write both in that language and translate the headings too.

Before showing a draft to the user, revise its title and prose with the `humanizer` skill when it is in English, or with the `yomiyasu` skill when it is in Japanese. Take only the revised draft from the skill, and keep the section headings, the closing offer line, commands, and quoted output unchanged. When the draft's language differs from the language you chat with the user in, show a reference translation of the revised title and body in the chat language after the draft. The translation is for the user's review only; submit the draft itself.

## Choosing a type

| Kind | Type |
|---|---|
| Issue: something behaves wrongly | Bug |
| Issue: someone has to carry out steps (deploy, grant access, run something on another host) | Request |
| Issue: something should exist that does not | Feature request |
| Pull request that fixes a bug | Fix PR |
| Any other pull request (feat, refactor, docs, dependencies) | Other PR |

When an issue fits two kinds, choose the one that matches its main purpose and use its sections. When the other kind's facts fit none of them, add that kind's sections after the last one, in that kind's order and before References: a bug that also needs someone to run a step ends with Steps and Done when, followed by References when it has any. Title a pull request as a Conventional Commits subject.

## Section levels

- **Required:** always present. When Tests or After merge has nothing to report, write `None` or `Nothing` with the reason, because a missing heading reads as forgotten.
- **Recommended:** present unless it would only restate the Summary.
- **Optional:** present only when its condition holds.

The Summary is one to three sentences and always says what happens (or what the change does) and why it matters.

## Types

Use these exact headings, in this order.

### Bug

| Heading | Level | Content |
|---|---|---|
| Summary | Required | What goes wrong and why it is a problem |
| Expected | Recommended | What should happen, and the basis for expecting it |
| Actual | Recommended | What happens instead: a short description and the decisive error line, with the full log folded. For a regression, also how the newest version known to work behaves |
| Frequency | Optional | When known: every time, N of M runs, only under a condition |
| Impact | Recommended | Who is blocked from what, and how badly |
| Workaround | Optional | When a way to get by until the fix exists |
| Environment | Optional | When it happens only on certain hosts, OS, or versions |
| Steps to reproduce | Optional | When actions reproduce it. For a regression, also the result of the same steps on the newest version known to work |
| References | Optional | When the body relies on sources such as specs, documentation, or upstream issues and pull requests: one link per source |

### Request

| Heading | Level | Content |
|---|---|---|
| Summary | Required | Who should do what |
| Why | Recommended | Why it is needed and what waits on it |
| Prerequisites | Optional | When the work needs a specific host, role, account and region, or branch and commit |
| Steps | Recommended | Commands in the order they run, ready to copy |
| Done when | Recommended | How to confirm it is complete |
| Rollback | Optional | When there is a way to undo it if it goes wrong |
| References | Optional | As in Bug |

### Feature request

| Heading | Level | Content |
|---|---|---|
| Summary | Required | What should become possible |
| Why | Recommended | What is hard today, and what gets better |
| Workaround | Optional | When there is a way to get by today, and why it falls short |
| Out of scope | Optional | When the scope could be misread; placed before the solution |
| Proposal | Optional | When the writer or their agent will build it, or the maintainers asked for an implementation idea |
| Alternatives | Optional | When other approaches were considered and set aside |
| References | Optional | As in Bug |

### Fix PR

| Heading | Level | Content |
|---|---|---|
| Summary | Required | What it fixes and why; the platform's closing keyword when there is an issue, such as `Fixes #N` on GitHub and GitLab |
| Expected | Recommended | As in Bug; one line when an issue holds the details |
| Actual | Recommended | As in Bug; one line when an issue holds the details |
| Frequency | Optional | As in Bug |
| Impact | Recommended | As in Bug; one line when an issue holds the details |
| Changes | Recommended | One line per change: what changes and why that fixes it |
| Limitations | Optional | When part of the problem stays unfixed or the approach has a known weakness |
| Tests | Required | New or changed tests, local validation, and live checks with their results |
| Not verified | Optional | What the tests could not check, and what happens if it is wrong |
| After merge | Required | Steps in the order they run, each a command to copy; `Nothing` when the merge completes it |
| References | Optional | As in Bug |

### Other PR

| Heading | Level | Content |
|---|---|---|
| Summary | Required | What it does and why |
| Why | Optional | When the reason does not fit in the Summary, or to record why this approach was chosen |
| Changes | Recommended | As in Fix PR |
| Limitations | Optional | As in Fix PR |
| Tests | Required | As in Fix PR |
| Not verified | Optional | As in Fix PR |
| After merge | Required | As in Fix PR |
| References | Optional | As in Bug |

Limitations follows Changes and Not verified follows Tests, because each is judged while reading the section before it: a limitation is a known weakness the reader accepts or rejects, and an unverified item is something the reader may check.

## Writing rules

- Give enough context that the body still makes sense when its links no longer open.
- Put the links to sources in References, one `- [Title](URL)` line each, with the page's own title as Title. On platforms without Markdown, use their link markup, such as `* [Title|URL]` in Jira. In the other sections, name a source in words where it supports a claim, such as "RFC 8259, section 6".
- Fold logs, command output, and diffs longer than 10 lines, with the fold's label naming what is inside. Use `<details><summary>…</summary>` on GitHub and GitLab, and the platform's own collapsible markup elsewhere, such as `{expand:…}` in Jira. Where the platform has none, attach the full output and quote only the decisive lines in the body. Keep the short description and the decisive lines outside the fold.
- Never fold the commands in Steps or After merge, whatever their length.
- End a Bug issue with this line, after the last section, when the writer or their agent knows how to fix the problem and the project welcomes pull requests from outside contributors, because its contributing guide invites them or its recent issues show reporters offering one and maintainers accepting: `If you'd like, I could also open a PR for a fix, if that helps.` Write it in the body's language. It is the only offer to contribute in the body, so leave such offers out of the Summary and other sections. When either condition is not clearly met, leave the line out.
- When neither the writer nor their agent will build a feature and the maintainers have not asked for an implementation idea, describe the behavior a user sees and leave the implementation to whoever builds it: omit Proposal, and write a decision the writer cares about, such as hiding an item rather than deleting it, in Summary or Out of scope without internal names such as functions, settings keys, or file names. Those names may appear in Why as evidence of the current behavior.
