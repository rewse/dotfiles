#!/usr/bin/env python3
"""Kiro CLI PreToolUse hook that blocks shell redirects outside allowed paths.

Kiro strips redirections before matching a shell command against its rules and
never checks the target as an fs_write, so `git log > ~/.zshrc` matches the
allow for `git log`. This hook blocks (exit 2) any `>`, `>>`, `&>`, or `>|`, or
zsh's `>!` forms, whose target is outside the paths Kiro may write without
asking (the session's working directory, /tmp, ~/Desktop, ~/Downloads, and
device files), which sends the model to the write tool, where Kiro asks for
approval. A target that a variable, command substitution, glob, process
substitution, zsh brace expansion, or zsh `=command` expansion builds is
blocked too, since it cannot be resolved here, and so is a relative target in a
command that changes directory first.

Bash and shlex disagree on a few points, which the parsing handles:

- A here-document body is data, so it is left out before tokenizing; an
  apostrophe in prose would otherwise stop the command from tokenizing. When
  the hook cannot find where a body ends, or a body that expands $(...) or
  backticks holds a `>`, a command with `>` is blocked, because quotes in the
  body may hide or shift a redirect.
- `<<` inside $((...)) or ((...)) shifts bits and starts no here-document.
- Bash starts a comment only at a word boundary and ignores quotes inside one,
  while shlex treats `#` as always or never starting a comment. Each check runs
  in both modes (COMMENT_MODES) and combines the results.
- A command that contains `>` but does not tokenize, such as one with an
  unbalanced quote, is blocked, because bash may still run the redirect.
- shlex does not parse ANSI-C quoting ($'...'), nor the nested quotes and
  redirects of $(...), ${...}, or backticks inside double quotes, so it may
  misplace where a string ends (quoting_hazard). A $'...' command with `>` or
  `<<` is blocked, as is a `>` inside a token of a command with such a
  double-quoted expansion.
- "$(cat <<'X' ... X)" with a quoted delimiter prints its body as data, the
  usual way to pass a commit message, so the redirect checks replace it with
  "" first (without_literal_substitutions).
- Bash removes a backslash-newline before splitting words, while shlex keeps
  the newline in a token, so a command with `>` and a backslash-newline outside
  literal here-document bodies is blocked, and so is a redirect target with a
  control character.
- Bash removes quotes and backslashes from a here-document delimiter word, so
  a delimiter with a backslash, or one that runs on past a closing quote, does
  not mark the lines after it as a body.
- A mid-word `#` starts a comment for shlex's comment mode but not for bash,
  so when the two modes disagree on such a command outside its comments
  (without_comments) and a word holds `>`, it is blocked.

The model can set tool_input.cwd, so that value only resolves relative paths
and never widens the allowed paths. A payload that is not JSON of the expected
shape is blocked, and so is a command whose check fails with an error.

This hook guards against mistakes, not against a model that sets out to evade
it. shlex only approximates bash, so a command written to exploit where the two
parse differently (here-documents, arithmetic, comments, quoting, a directory
change through eval, source, or a function) or one that redirects through a
symlink it creates itself can still write outside the allowed paths. That gap
is an accepted risk, because reaching it takes a deliberately obfuscated
command; do not grow the parser to close each such case.
"""

# Kiro's hook environment can resolve python3 to the macOS system Python 3.9,
# which cannot evaluate `str | None` annotations at import time.
from __future__ import annotations

import json
import os
import re
import shlex
import sys

DEVICES = {"/dev/null", "/dev/stderr", "/dev/stdin", "/dev/stdout"}
# `{` starts zsh brace expansion, which can yield several targets that MULTIOS
# all writes.
UNRESOLVABLE = set("$`*?[({")
# zsh EQUALS expansion turns a word that starts with `=` into a command's path.
EQUALS = "="
# shlex's default punctuation_chars; it fuses adjacent ones into one token.
PUNCTUATION = set("();<>|&")
# shlex comment characters for each tokenizing pass. Without comments, an
# apostrophe in each of two comments joins the lines between them into one
# string; with them, `x#y` loses the rest of its line.
COMMENT_MODES = ("", "#")
DIRECTORY_CHANGES = {"cd", "popd", "pushd"}
# A here-document operator and its delimiter, which may be quoted.
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(['\"]?)([^\s'\"();<>|&]+)\2")
# Words of a command that does not tokenize.
ROUGH_WORD = re.compile(r"[^\s;&|()<>'\"]+")
# shlex does not parse bash's ANSI-C quoting: inside $'...' bash reads \' as an
# escaped quote, while shlex ends the string there.
ANSI_C_QUOTE = "$'"
# Expansions that bash parses as nested code with quotes of their own, even
# inside double quotes; shlex reads them as plain characters of the string.
NESTED_EXPANSION = re.compile(r"\$[({]|`")
# The start of "$(cat <<'X'" or "$(cat <<"X"", ending its line.
LITERAL_SUBSTITUTION = re.compile(
    r"\"\$\(cat[ \t]*<<[ \t]*(['\"])([A-Za-z_][A-Za-z0-9_]*)\1[ \t]*\n"
)
# zsh reads `!` right after a redirect operator (`>!`, `>>!`, `&>!`, `>&!`)
# as part of the operator, which overrides noclobber; shlex splits it off.
CLOBBER = "!"
# Control characters, which in a redirect target show a newline that shlex
# kept from a backslash-newline, or a NUL that no path may hold.
CONTROL = re.compile(r"[\x00-\x1f]")
LINE_CONTINUATION = "\\\n"
# Characters that end a here-document delimiter word: bash's metacharacters.
DELIMITER_END = set(" \t;&|()<>")
# A `#` inside a word, which bash keeps and shlex's comment mode reads as the
# start of a comment.
MID_WORD_HASH = re.compile(r"[^\s;&|()<>]#")
# Characters after which a `#` begins a word, and so a comment.
WORD_BREAK = set(" \t\n;&|()<>")
# Text whose quoting without_comments does not model: here-documents,
# ANSI-C quoting, and nested expansions.
UNMODELED_QUOTING = re.compile(r"<<|\$'|\$[({]|`")
# Problems without_heredoc_bodies reports.
BODY_REDIRECT = "body-redirect"
UNKNOWN_END = "unknown-end"


def allowed_roots(cwd: str) -> list[str]:
    home = os.path.expanduser("~")
    roots = [
        cwd,
        "/tmp",
        os.path.join(home, "Desktop"),
        os.path.join(home, "Downloads"),
    ]
    return [os.path.realpath(root) for root in roots]


def resolve(target: str, cwd: str | None) -> str | None:
    """Returns the real path of the target, or None if it cannot be resolved.

    A cwd of None is a base directory the hook cannot resolve, so only
    absolute targets resolve under it.
    """
    if (
        UNRESOLVABLE & set(target)
        or CONTROL.search(target)
        or target.startswith(EQUALS)
    ):
        return None
    # ~user expands to another account's home, which this hook does not look up.
    if target.startswith("~") and target != "~" and not target.startswith("~/"):
        return None
    path = os.path.expanduser(target)
    if cwd is None and not os.path.isabs(path):
        return None
    path = os.path.join(cwd or "", path)
    # Linux links /dev/stdout and /dev/fd/N into /proc, so match devices
    # before following symlinks.
    if is_device(os.path.normpath(path)):
        return os.path.normpath(path)
    return os.path.realpath(path)


def is_device(path: str) -> bool:
    return path in DEVICES or path.startswith("/dev/fd/")


def is_allowed(path: str, root_cwd: str) -> bool:
    if is_device(path):
        return True
    return any(
        path == root or path.startswith(root + os.sep)
        for root in allowed_roots(root_cwd)
    )


def tokenize(command: str, commenters: str) -> list[str]:
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = commenters
    return list(lexer)


def tokenizes(text: str, commenters: str) -> bool:
    try:
        tokenize(text, commenters)
    except ValueError:
        return False
    return True


def is_punctuation(token: str) -> bool:
    return set(token) <= PUNCTUATION


def heredoc_operators(line: str, commenters: str) -> list[str] | None:
    try:
        tokens = tokenize(line, commenters)
    except ValueError:
        return None
    return [t for t in tokens if is_punctuation(t) and t.lstrip(";)|&") == "<<"]


def without_arithmetic(line: str, depth: int) -> tuple[str, int]:
    """Returns (text, depth): the line without $((...)) and ((...)) contents.

    `<<` inside arithmetic shifts bits and starts no here-document. depth is
    the parenthesis depth of arithmetic still open at the start of the line.
    """
    kept, index = [], 0
    while index < len(line):
        if not depth and line.startswith("((", index):
            depth, index = 2, index + 2
            continue
        if depth:
            depth += {"(": 1, ")": -1}.get(line[index], 0)
        else:
            kept.append(line[index])
        index += 1
    return "".join(kept), depth


def may_misplace_quotes(text: str) -> bool:
    """Returns whether shlex may end a string where bash does not.

    A double-quoted string that contains $(...), ${...}, or backticks may hold
    quotes that bash reads as nested and shlex as the end of the string.
    """
    return ANSI_C_QUOTE in text or (
        '"' in text and NESTED_EXPANSION.search(text) is not None
    )


def without_literal_substitutions(command: str) -> str:
    """Returns the command with each "$(cat <<'X' ... X)" replaced by "".

    With a quoted delimiter, bash reads the here-document body as literal data
    and cat prints it, so a `>` or quote in the body (a commit message's `->`
    or Markdown quote) is neither a redirect nor the end of a string. The body
    ends at its first line equal to the delimiter, and only `)"` may follow.
    No earlier body line may start with the delimiter after leading
    whitespace, because bash 5 may end the body there inside $(...).
    A span is replaced only when bash and shlex agree that it starts outside
    any string or comment: the text before it tokenizes the same with and
    without comments, has no here-document of its own, and has nothing
    may_misplace_quotes flags.
    """
    while True:
        match = LITERAL_SUBSTITUTION.search(command)
        if match is None:
            return command
        prefix = command[: match.start()]
        try:
            agree = tokenize(prefix, "") == tokenize(prefix, "#")
        except ValueError:
            agree = False
        if not agree or "<<" in prefix or may_misplace_quotes(prefix):
            return command
        delimiter = match.group(2)
        lines = command[match.end() :].split("\n")
        if delimiter not in lines:
            return command
        end = lines.index(delimiter)
        # Inside $(...), bash 5 also ends the body at a line that starts with
        # the delimiter followed by `)` and runs the rest of that line as code.
        # A body line that starts with the delimiter, such as "EOF)", "EOF ",
        # or "\tEOF", leaves the span to the checks on the whole command.
        if any(line.lstrip().startswith(delimiter) for line in lines[:end]):
            return command
        rest = "\n".join(lines[end + 1 :])
        if not rest.lstrip().startswith(')"'):
            return command
        command = prefix + '""' + rest.lstrip()[2:]


def is_plain_delimiter(line: str, match: re.Match[str]) -> bool:
    """Returns whether bash reads the matched delimiter word as HEREDOC does.

    Bash removes backslashes and quotes from the whole word, so `\\EOF` ends
    at `EOF` and `'EOF'x` at `EOFx`; HEREDOC sees neither.
    """
    end = match.end()
    return "\\" not in match.group(3) and (
        end == len(line) or line[end] in DELIMITER_END
    )


def without_heredoc_bodies(command: str, commenters: str) -> tuple[str, str | None]:
    """Returns (text, problem): the command without here-document bodies.

    problem is UNKNOWN_END when the hook cannot tell where a body ends: a body
    has no closing delimiter, a delimiter word is not plain
    (is_plain_delimiter), or an unquoted body line ends with a backslash,
    which joins the next line to it so that a delimiter line there does not
    end the body. It is BODY_REDIRECT when an unquoted body expands $(...) or
    backticks, which run before the command's redirects, and holds a `>`;
    quotes are literal in such a body, so no lexer can place its redirects.
    Otherwise it is None, and text holds every redirect bash runs.
    A `<<` that the lexer does not see as an operator, such as one inside
    quotes or arithmetic, starts no body. That includes a line that begins
    inside a quote opened on an earlier line, which shows as the kept text so
    far not tokenizing, and a `<<` after text whose quotes shlex may misplace.
    """
    kept, pending, problem, depth = [], [], None, 0
    expands = redirects = False
    for line in command.split("\n"):
        if pending:
            strip_tabs, quoted, delimiter = pending[0]
            if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                pending.pop(0)
                if expands and redirects:
                    problem = problem or BODY_REDIRECT
                expands = redirects = False
            elif not quoted:
                if line.endswith("\\"):
                    problem = UNKNOWN_END
                expands = expands or "$(" in line or "`" in line
                redirects = redirects or ">" in line
            continue
        match = HEREDOC.search(line)
        in_quote = match is not None and (
            not tokenizes("\n".join(kept), commenters)
            or may_misplace_quotes("\n".join([*kept, line[: match.start()]]))
        )
        kept.append(line)
        line, depth = without_arithmetic(line, depth)
        found = [] if in_quote else list(HEREDOC.finditer(line))
        operators = heredoc_operators(line, commenters) if found else []
        if found and operators is not None and len(operators) == len(found):
            if not all(is_plain_delimiter(line, match) for match in found):
                problem = UNKNOWN_END
            pending = [
                (match.group(1) == "-", bool(match.group(2)), match.group(3))
                for match in found
            ]
    if pending:
        problem = UNKNOWN_END
    return "\n".join(kept), problem


def command_tokens(command: str, commenters: str) -> list[str]:
    """Tokenizes the command, leaving out here-document bodies that are data.

    Raises ValueError when the command does not tokenize.
    """
    text, problem = without_heredoc_bodies(command, commenters)
    return tokenize(command if problem else text, commenters)


def command_words(command: str, commenters: str) -> set[str]:
    """Returns the words of the whole command, here-document bodies included.

    A body need not tokenize, as with an apostrophe in prose, so a command that
    does not split falls back to rough words.
    """
    try:
        return set(tokenize(command, commenters))
    except ValueError:
        return set(ROUGH_WORD.findall(command))


def redirect_operator(token: str) -> str | None:
    """Returns the redirect part of a punctuation token, or None if it has none.

    shlex fuses adjacent punctuation, so `;>` or `)>` arrive as one token; the
    operator is whatever follows the last command separator.
    """
    if ">" not in token or not is_punctuation(token):
        return None
    if "(" in token:
        return token
    operator = re.split(r"[;)]", token)[-1]
    return operator if ">" in operator else None


def blocked_targets(command: str, root_cwd: str, cwd: str | None = None) -> list[str]:
    """Returns the redirect targets of the command outside the allowed paths.

    A directory change counts even inside a here-document body, so that a
    misread here-document operator cannot hide it.
    """
    # Kiro expands `~` in the tool cwd but no other shell expansion; a cwd
    # that holds one is not trusted as the base of relative targets.
    base: str | None = root_cwd
    if cwd:
        base = (
            None
            if UNRESOLVABLE & set(cwd)
            else os.path.join(root_cwd, os.path.expanduser(cwd))
        )
    changes_directory = any(
        DIRECTORY_CHANGES & command_words(command, commenters)
        for commenters in COMMENT_MODES
    )

    def is_blocked(target: str) -> bool:
        path = resolve(target, base)
        return (
            path is None
            or not is_allowed(path, root_cwd)
            or (changes_directory and not os.path.isabs(os.path.expanduser(target)))
        )

    blocked = []
    for commenters in COMMENT_MODES:
        try:
            tokens = command_tokens(command, commenters)
        except ValueError:
            if ">" in command:
                blocked.append(command)
            continue
        for index, token in enumerate(tokens):
            operator = redirect_operator(token)
            if operator is None:
                continue
            if "(" in operator:
                blocked.append(token)
                continue
            if index + 1 == len(tokens):
                continue
            target = tokens[index + 1]
            # Bash writes to a file named after the `!` word itself, and zsh
            # to the rest of the word or, for a bare `!`, the next word, so
            # every one of them must be allowed.
            targets = [target]
            if target == CLOBBER and index + 2 < len(tokens):
                targets.append(tokens[index + 2])
            elif target.startswith(CLOBBER) and target != CLOBBER:
                targets.append(target[len(CLOBBER) :])
            if operator.endswith("&") and (target.isdigit() or target == "-"):
                continue
            blocked += [path for path in targets if is_blocked(path)]
    return list(dict.fromkeys(blocked))


def without_comments(command: str) -> str:
    """Returns the command without the comments bash sees, as far as it can.

    A `#` that begins a word outside quotes starts a comment to the end of the
    line. Quoting this scan does not model (UNMODELED_QUOTING), or a quote
    that never closes, returns the command unchanged.
    """
    if UNMODELED_QUOTING.search(command):
        return command
    kept, index, quote = [], 0, ""
    while index < len(command):
        char = command[index]
        if quote == "'":
            quote = "" if char == "'" else quote
        elif char == "\\":
            kept.append(command[index : index + 2])
            index += 2
            continue
        elif quote == '"':
            quote = "" if char == '"' else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and (
            index == 0
            or (
                command[index - 1] in WORD_BREAK
                and command[index - 2 : index] != LINE_CONTINUATION
            )
        ):
            end = command.find("\n", index)
            index = len(command) if end == -1 else end
            continue
        kept.append(char)
        index += 1
    return command if quote else "".join(kept)


def quoting_hazard(command: str) -> str | None:
    """Returns why the command's redirects cannot be checked, or None.

    A command with `>` is blocked when a here-document's end is unknown or an
    expanding body holds a `>` (without_heredoc_bodies). shlex does not parse
    bash's ANSI-C quoting, so with $'...' it may see a
    redirect or here-document boundary inside a string, or a string where bash
    sees a redirect. With $(...), ${...}, or backticks inside double quotes,
    bash parses a nested command whose redirects shlex reads as part of the
    string, so a `>` inside a token counts as a redirect. A backslash-newline
    outside literal here-document bodies, and a mid-word `#` outside comments
    on which the two COMMENT_MODES disagree, are blocked in a command with `>`.
    """
    if ANSI_C_QUOTE in command and (">" in command or "<<" in command):
        return (
            "this command combines ANSI-C quoting ($'...') with a redirect or a"
            " here-document, and bash ends $'...' strings where this hook cannot"
            " tell. Rewrite the command without $'...', for example with printf"
            " and a single-quoted format, or use the write tool for the file."
        )
    tokens = {}
    for commenters in COMMENT_MODES:
        text, problem = without_heredoc_bodies(command, commenters)
        if problem == UNKNOWN_END and ">" in command:
            return (
                "this command has a redirect and a here-document whose end this"
                " hook cannot find, because its delimiter has quotes or"
                " backslashes inside or after the word, a body line ends with a"
                " backslash, or no line closes it. Use a plain delimiter such as"
                " <<'EOF' and a closing line of just EOF, or use the write tool"
                " for the file."
            )
        if problem == BODY_REDIRECT:
            return (
                "this command has a here-document with an unquoted delimiter"
                " whose body holds `>` and $(...) or backticks, which bash runs"
                " with their own redirects. Quote the delimiter, as in"
                " <<'EOF', so the body stays data, or use the write tool for"
                " the file."
            )
        if LINE_CONTINUATION in (command if problem else text) and ">" in command:
            return (
                "this command combines a redirect with a backslash-newline, which"
                " bash removes before reading words and this hook does not. Put"
                " the command on one line, or use the write tool for the file."
            )
        try:
            tokens[commenters] = command_tokens(command, commenters)
        except ValueError:
            continue
    if (
        len(set(map(tuple, tokens.values()))) > 1
        and MID_WORD_HASH.search(without_comments(command))
        and any(
            ">" in token and not is_punctuation(token)
            for mode_tokens in tokens.values()
            for token in mode_tokens
        )
    ):
        return (
            "this command has a `#` inside a word, which bash keeps as part of"
            " the word, and quotes or comments around a `>` that this hook"
            " cannot place. Remove the comments or the `#`, or use the write"
            " tool for the file."
        )
    if not may_misplace_quotes(command):
        return None
    for mode_tokens in tokens.values():
        if any(">" in token and not is_punctuation(token) for token in mode_tokens):
            return (
                "this command has `>` inside a double-quoted string that also"
                " holds $(...), ${...}, or backticks, which bash parses as"
                " nested code with redirects of its own. Run the substitution"
                " or the redirect as a command of its own, or use the write"
                " tool for the file."
            )
    return None


def read_input() -> tuple[str, str, str | None]:
    """Returns (command, root_cwd, tool cwd) from the PreToolUse payload.

    Raises ValueError when stdin is not JSON and TypeError when the payload
    does not have the expected shape.
    """
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise TypeError("the payload is not a JSON object")
    tool_input = data.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        raise TypeError("tool_input is not an object")
    command = tool_input.get("command") or ""
    root_cwd = data.get("cwd") or os.getcwd()
    cwd = tool_input.get("cwd")
    if not isinstance(command, str):
        raise TypeError("tool_input.command is not a string")
    if not isinstance(root_cwd, str) or not isinstance(cwd, (str, type(None))):
        raise TypeError("cwd is not a string")
    return command, root_cwd, cwd


def main() -> int:
    try:
        command, root_cwd, cwd = read_input()
    except (TypeError, ValueError) as error:
        # A payload the hook cannot read may hide a redirect, so it blocks.
        print(f"Blocked: cannot read the hook input: {error}.", file=sys.stderr)
        return 2
    try:
        return check(command, root_cwd, cwd)
    except Exception as error:  # noqa: BLE001 - any failure must block the command.
        print(
            "Blocked: this hook failed to check the command"
            f" ({type(error).__name__}). Use the write tool for the file so Kiro"
            " can ask for approval, or simplify the command.",
            file=sys.stderr,
        )
        return 2


def check(command: str, root_cwd: str, cwd: str | None) -> int:
    """Returns the hook's exit code for the command, printing why it blocks."""
    # Redirects are checked without literal here-document bodies.
    code = without_literal_substitutions(command)
    hazard = quoting_hazard(code)
    if hazard:
        print(f"Blocked: {hazard}", file=sys.stderr)
        return 2
    blocked = blocked_targets(code, root_cwd, cwd)
    if blocked:
        print(
            f"Blocked: this command writes output to {', '.join(blocked)}, which is"
            " outside the paths Kiro may write without asking (the working"
            " directory, /tmp, ~/Desktop, ~/Downloads) or cannot be resolved"
            " before the command runs. Use the write tool for that file so Kiro"
            " can ask for approval, or run the redirect as a command of its own.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
