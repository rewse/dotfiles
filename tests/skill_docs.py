"""Helpers for tests that inspect the agent skill documents."""

from __future__ import annotations

import re


def psql_commands(markdown: str) -> list[str]:
    """Return each shell command in a bash block that runs psql.

    Backslash-continued lines are joined into one command.
    """
    commands = []
    for block in re.findall(r"```bash\n(.*?)```", markdown, re.DOTALL):
        command = ""
        for line in block.splitlines():
            if not command and line.lstrip().startswith("#"):
                continue
            command += line.rstrip("\\").strip() + " "
            if line.endswith("\\"):
                continue
            if re.search(r"(^|\s)psql\s", command):
                commands.append(command.strip())
            command = ""
    return commands


def runs_sql_file(command: str) -> bool:
    """Return whether a psql command executes a SQL file with -f."""
    return re.search(r"(^|\s)-f\s", command) is not None
