#!/usr/bin/env python3
"""Kiro CLI hook that reports the resume command of a session to Rex.

Usage: rex-kiro.py (run on SessionStart and Stop)

Rex restores a pane's program after a server restart when the program reports
its resume command with the Program Resume Protocol (OSC 7577) and a
`resume.trust.kiro` rule in ~/.config/rex/init.lua trusts it. The hook reports
`kiro-cli chat <launch options> --resume-id <short id>` on every turn, so a
session that Rex resumed reports again and survives the next restart too.

Rex starts a resumed command without running zsh functions, so the kiro-cli
wrapper's KIRO_OTTY_TTY and KIRO_OTTY_ARGS are missing from a resumed
session. The hook therefore reads the pid, tty, and exact argv of the nearest
kiro-cli ancestor from the process table instead of the environment.

Rex matches the session id with `rex.match.id`, which allows no hyphens, and
Kiro's --resume-id accepts a unique prefix, so the report carries the id up to
its first hyphen (`sess_58f8ff53`). Panes outside Rex have no OSC7577_TOKEN,
and the hook does nothing there.
"""

# Kiro's hook environment can resolve python3 to the macOS system Python 3.9,
# which cannot evaluate `str | None` annotations at import time.
from __future__ import annotations

import base64
import hashlib
import importlib.util
import os
import re
import shlex
from pathlib import Path

OTTY_KIRO_PATH = Path(__file__).with_name("otty-kiro.py")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# rex.match.id: 1 to 128 letters, digits, and underscores.
SHORT_ID = re.compile(r"sess_[A-Za-z0-9_]{1,123}")


def load_otty_kiro():
    spec = importlib.util.spec_from_file_location("otty_kiro", OTTY_KIRO_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {OTTY_KIRO_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def short_session_id(session_id: str) -> str | None:
    short = session_id.split("-", 1)[0]
    return short if SHORT_ID.fullmatch(short) else None


def resume_argv(args: list[str], session_id: str) -> list[str] | None:
    short = short_session_id(session_id)
    if short is None:
        return None
    resume = load_otty_kiro().resume_args(shlex.join(args), short)
    if resume is None:
        return None
    return ["kiro-cli", *shlex.split(resume)]


def _b64(value: str) -> str:
    return base64.b64encode(value.encode()).decode()


def report_sequence(
    argv: list[str], cwd: str, pid: int, now: int, token: str
) -> bytes | None:
    if any(CONTROL.search(arg) for arg in [*argv, cwd]):
        return None
    body = f"pid={pid}:time={now}:argv={','.join(_b64(arg) for arg in argv)}"
    if cwd.startswith("/"):
        body += f":cwd={_b64(cwd)}"
    mac = hashlib.sha256(f"{body}:{token}".encode()).hexdigest()
    return f"\x1b]7577;{body}:mac={mac}\x1b\\".encode()
