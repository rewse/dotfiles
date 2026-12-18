---
name: browser-automation
description: Personal browser automation preferences and configuration. Use when the user needs web automation or browser interaction, a site they are signed in to, their open tabs, headed mode, or a connection to their Google Chrome via CDP. Also use when agent-browser or cra is about to be used, to choose between them and apply the correct engine and connection settings.
---

# Browser Automation

## Choosing a Tool

| Task | Tool |
|---|---|
| Public pages that need no login, scraping, testing, or any Linux host | `agent-browser` with Lightpanda ([agent-browser](#agent-browser)) |
| A site the user is signed in to, their open tabs, or a page that needs their extensions | `cra` ([Cra](#cra-signed-in-and-the-users-tabs)) |
| The same, when Cra cannot do it | `agent-browser` connected to Google Chrome ([Fallback](#fallback-connect-to-chrome)) |

## Cra: Signed-In and the User's Tabs

Cra is the user's default browser on their Macs, so their current logins and the 1Password extension live in its profile. Activate the `cra` skill before the first `cra` command and follow it.

- Find a tab with `tabs_search`. `tabs_list` fails with `Result exceeds 200,000 UTF-8 bytes` because the user keeps many pinned tabs.
- `page_wait text=` matches body text and `title=` a substring of the title. Read the page with `page_read` when a wait times out, because the page has often loaded with a different title or body than expected.
- `tab_open windowless=true` still brings the page in front of the user while Cra's "Show what agents do" setting is on.

Fall back to Chrome when any of these holds:

- `cra` is not installed, or the host is not macOS.
- `cra` exits with code 3 (Cra is unreachable) after the user was asked to open Cra and enable Settings ▸ AI ▸ Agents ▸ Allow local agents to control Cra.
- The site needs a login or an extension that only the user's Chrome profile has, such as Amazon-internal sites.
- The site does not work in Cra.

## agent-browser

Use `agent-browser` for pages that need no login. Activate the `agent-browser` skill before the first command.

### Engine Selection

Use `--engine lightpanda` by default. It is ~10x faster and uses ~16x less memory than Chrome.

Fall back to the default Chrome engine when Lightpanda fails or crashes on the target site:

```bash
# Default: use Lightpanda
agent-browser --engine lightpanda open <url>

# Fallback: Chrome (omit --engine)
agent-browser open <url>
```

When authentication or headed mode is needed, use Cra. Do not launch a new Chrome engine for it, because that profile has no logins or extensions.

## Fallback: Connect to Chrome

Connect `agent-browser` to the user's Google Chrome over CDP only when Cra cannot do the task (see the fallback conditions under [Cra](#cra-signed-in-and-the-users-tabs)). This attaches to the real default profile (`~/Library/Application Support/Google/Chrome/Default`), so installed extensions such as 1Password and existing login state are available.

One-time setup: open `chrome://inspect/#remote-debugging` in Chrome and enable "Allow remote debugging for this browser instance" (requires Chrome 144+). The setting persists in `Local State` under `devtools.remote_debugging.user-enabled`, and Chrome then listens on port 9222 on every normal launch.

Steps:

1. Make sure Chrome is running. Launch it normally — do not pass `--remote-debugging-port`.
2. Connect to the GUID-less browser endpoint, and open a new tab before the first navigation so the user's existing tabs stay untouched:

   ```bash
   agent-browser --cdp "ws://127.0.0.1:9222/devtools/browser" tab new
   agent-browser --cdp "ws://127.0.0.1:9222/devtools/browser" open <url>
   ```

Start every new task with `tab new`. Never navigate a tab the user already had open, and keep working in the tab you created for the rest of the task. `tab list` shows which tab is active (`→`).

Constraints to respect:

- Chrome 136+ ignores `--remote-debugging-port` and `--remote-debugging-pipe` whenever the data directory is the default one, and prints `DevTools remote debugging requires a non-default data directory.` Passing a path that resolves to the default directory (trailing `/.`, a symlink) does not bypass the check, because Chrome normalizes the path first.
- Pass the WebSocket URL, not `--cdp 9222`. In this mode Chrome serves only the browser WebSocket; every `/json/*` HTTP endpoint returns 404, so port-only discovery times out.
- `--auto-connect` works only while `~/Library/Application Support/Google/Chrome/DevToolsActivePort` exists. That file disappears at times even though Chrome keeps listening on 9222, so prefer the explicit WebSocket URL.
- Never launch Chrome with a `--user-data-dir` that resolves to the default directory. Chrome treats the profile as tampered, resets its protected preferences, and uninstalls every extension in that profile. Recovering needs a backup.
- Do not use `--profile Default` to reach the real profile. agent-browser launches its bundled Chrome for Testing with a temporary user data directory, so extensions and login state are absent.
- Run `agent-browser close --all` only to clear a stale daemon holding `Invalid CDP target` errors. It can also close the connected Chrome window, so relaunch Chrome afterwards.
- While remote debugging is enabled, any local process can drive the browser and read its cookies. Keep it on only on a trusted machine.
