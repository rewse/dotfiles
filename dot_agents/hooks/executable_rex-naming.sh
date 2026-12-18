#!/bin/bash
# rex-naming: Tell an agent running in a Rex pane to name its tab after its
# task and its session after the project. Used as a SessionStart hook for
# Claude Code, Codex, and Kiro CLI.
#
# Usage: rex-naming.sh <claude|codex|kiro>
#
# The Rex app shows a tab label large beside the agent's icon and a session
# label as a small group heading, so the tab carries the task and the session
# groups the tabs of one project. Rex's own hook can name only the session,
# so `rex skill setup --session-naming=false` turns that instruction off and
# this hook replaces it. Rex installs no hook into Kiro, so for Kiro this hook
# also prints the terminal context that Rex's hook gives the other agents.
#
# Claude Code, Codex, and Kiro all add the plain stdout of a SessionStart hook
# that exits 0 to the agent's context. Outside Rex, or when the Rex server
# does not answer, the hook prints nothing.

set -uo pipefail

agent="${1:-}"
case "$agent" in
  claude | codex | kiro) ;;
  *)
    echo "usage: $0 <claude|codex|kiro>" >&2
    exit 1
    ;;
esac

[[ -n "${REX_BLOCK:-}" ]] || exit 0
command -v rex >/dev/null 2>&1 || exit 0
command -v jq >/dev/null 2>&1 || exit 0

# `rex window ls` lists the windows of the session that holds $REX_BLOCK.
session=$(rex --timeout 3s window ls --json 2>/dev/null) || exit 0
fields=$(jq -er --arg block "$REX_BLOCK" '
  (first(.windows[] | select(any(.. | objects; .block_id? == $block)))) as $tab
  | [.session_id, .label, $tab.window_id, $tab.label, (.windows | length)]
  | @tsv
' <<<"$session" 2>/dev/null) || exit 0
IFS=$'\t' read -r session_id session_label window_id window_label tab_count <<<"$fields"
[[ -n "$window_id" ]] || exit 0

if [[ "$agent" == kiro ]]; then
  rex --timeout 3s __internal session-start --agent kiro \
    --feature-session-naming=false 2>/dev/null && echo
fi

cat <<EOF
# Rex tab and session names

This pane is in the Rex tab \`$window_id\`, labeled "$window_label", of the session \`$session_id\`, labeled "$session_label", which holds $tab_count tab(s).

When handling the first request that identifies the work, name the tab and the session without waiting for the user to ask, and before loading the rex skill.

- Rename this tab to the task: \`rex window rename $window_id 'Label'\`. Name what the work does in two to five words in sentence case, such as \`Fix login redirect\`. An issue or pull request number may lead the label, as in \`#52 Fix login redirect\`, but never stands alone. Leave out the agent's name, because the tab icon shows it. Rename the tab again when the user moves on to a different task.
- Rename the session to the project or repository: \`rex session rename 'label'\`. Use one to three lowercase words joined by hyphens, such as \`dotfiles\` or \`meetnote\`. Keep the existing label if it already names the project, and leave it alone when the session holds other tabs.
- Do not rename any other tab.
EOF
