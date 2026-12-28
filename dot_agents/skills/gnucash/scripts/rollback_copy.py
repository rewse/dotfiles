#!/usr/bin/env python3
"""Write a copy of a GnuCash SQL file whose terminal COMMIT is a ROLLBACK.

Usage: python3 -I rollback_copy.py SOURCE DESTINATION

The source must be exactly one BEGIN; ... COMMIT; block. Any other
transaction control at the start of a statement would make a trial run
permanent, so the helper refuses it. It also refuses backslashes, which psql
runs as meta-commands such as \\!, and block comments and dollar quoting,
which would hide statements from the check.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TRANSACTION_CONTROL = frozenset(
    {
        "ABORT",
        "BEGIN",
        "COMMIT",
        "END",
        "PREPARE",
        "RELEASE",
        "ROLLBACK",
        "SAVEPOINT",
        "START",
    }
)

# Literals, quoted identifiers, and line comments are scanned left to right so
# a quote inside a comment, or "--" inside a literal, cannot hide a statement.
# PostgreSQL ends a line comment at CR or LF.
_DATA_OR_COMMENT = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|--[^\n\r]*")


def _statement_keywords(sql: str) -> list[str]:
    """Return the first keyword of each statement in sql, ignoring data and comments."""
    code = _DATA_OR_COMMENT.sub(" ", sql)
    if "'" in code or '"' in code or "$" in code:
        raise ValueError("refusing SQL with an unterminated quote or dollar quoting")
    return [part.split()[0].upper() for part in code.split(";") if part.strip()]


def make_rollback(sql: str) -> str:
    """Return sql with its terminal COMMIT; replaced by ROLLBACK;.

    Raises ValueError when sql is not a single checked transaction block.
    """
    if "\\" in sql or "/*" in sql:
        raise ValueError("refusing SQL that contains a backslash or a block comment")
    statements = _statement_keywords(sql)
    if (
        len(statements) < 2
        or statements[0] != "BEGIN"
        or statements[-1] != "COMMIT"
        or any(keyword in TRANSACTION_CONTROL for keyword in statements[1:-1])
    ):
        raise ValueError(
            "SQL must be one BEGIN; ... COMMIT; block with no other transaction control"
        )
    body = sql.rstrip()
    if not body.endswith("COMMIT;"):
        raise ValueError("SQL does not end with an uppercase COMMIT;")
    rollback = body[: -len("COMMIT;")] + "ROLLBACK;\n"
    # The replaced text must be the real terminal statement, not a COMMIT;
    # inside a trailing comment that leaves the real COMMIT in place.
    if _statement_keywords(rollback) != [*statements[:-1], "ROLLBACK"]:
        raise ValueError("the terminal COMMIT; must not be followed by a comment")
    return rollback


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: rollback_copy.py SOURCE DESTINATION", file=sys.stderr)
        return 2
    source, destination = map(Path, argv)
    try:
        rollback = make_rollback(source.read_text(encoding="utf-8"))
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    destination.write_text(rollback, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
