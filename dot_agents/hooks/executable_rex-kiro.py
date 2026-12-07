#!/usr/bin/env python3
"""Kiro CLI hook that reports the resume command of a session to Rex.

Usage:
  rex-kiro.py             (run on SessionStart and Stop)
  rex-kiro.py launch PID  (run by the kiro-cli wrapper)

Rex restores a pane's program after a server restart when the program reports
its resume command with the Program Resume Protocol (OSC 7577) and a
`resume.trust.kiro` rule in ~/.config/rex/init.lua trusts it. The hook reports
`kiro-cli chat --resume-id <short id> <launch options>` on every turn, so a
session that Rex resumed reports again and survives the next restart too.

Rex binds a report to the reporting process, and a resumed kiro-cli fires no
hook until its first prompt. The kiro-cli wrapper in ~/.local/libexec/rex-kiro
therefore runs `launch` with its own pid before it execs kiro-cli; `launch`
waits for the exec and reports the session named by --resume-id, so a pane
left idle after a resume still survives the next restart.

Kiro passes hooks neither its tty nor its argv, so the hook reads the pid,
tty, and exact argv of the nearest kiro-cli ancestor from the process table.
The resume command keeps the launch options but not the launch question, so a
resume does not ask it again, and --no-interactive runs are never reported.

Rex matches the session id with `rex.match.id`, which allows no hyphens, and
Kiro's --resume-id accepts a unique prefix, so the report carries the id up to
its first hyphen (`sess_58f8ff53`). Panes outside Rex have no OSC7577_TOKEN,
and the hook does nothing there.
"""

# Kiro's hook environment can resolve python3 to the macOS system Python 3.9,
# which cannot evaluate `str | None` annotations at import time.
from __future__ import annotations

import base64
import collections
import contextlib
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import time

RESUME_FLAGS = {"-r", "--resume", "--resume-picker"}
# Options of `kiro-cli chat` that take a separate value word. Every other bare
# word is the positional first question, which a resume must not ask again.
VALUE_OPTIONS = {
    "--agent",
    "--agent-engine",
    "--delete-session",
    "--effort",
    "--format",
    "--mode",
    "--model",
    "--output-format",
    "--repo",
    "--session-source",
    "--trust-tools",
    "--wrap",
    "-d",
    "-f",
    "-w",
}
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# rex.match.id: 1 to 128 letters, digits, and underscores.
SHORT_ID = re.compile(r"sess_[A-Za-z0-9_]{1,123}")
CTL_KERN = 1
KERN_PROCARGS2 = 49
MAX_ANCESTORS = 32

Process = collections.namedtuple("Process", "pid ppid tty name")


def short_session_id(session_id: str) -> str | None:
    short = session_id.split("-", 1)[0]
    return short if SHORT_ID.fullmatch(short) else None


def resume_argv(args: list[str], session_id: str) -> list[str] | None:
    """Returns the resume command for a chat launched with args."""
    short = short_session_id(session_id)
    if short is None or "--no-interactive" in args:
        return None
    if args and args[0] == "chat":
        args = args[1:]
    kept = []
    i = 0
    while i < len(args):
        word = args[i]
        if word == "--resume-id":
            i += 1
        elif word in VALUE_OPTIONS:
            kept.extend(args[i : i + 2])
            i += 1
        elif (
            word.startswith("-")
            and word not in RESUME_FLAGS
            and not word.startswith("--resume-id=")
        ):
            kept.append(word)
        i += 1
    # A Rex rule matches its command as a prefix and the flags after it, so the
    # id comes right behind `chat`.
    return ["kiro-cli", "chat", "--resume-id", short, *kept]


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


def ps_lookup(pid: int) -> Process | None:
    out = subprocess.run(
        ["ps", "-o", "ppid=,tty=,comm=", "-p", str(pid)],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    fields = out.split(None, 2)
    if len(fields) != 3:
        return None
    ppid, tty, comm = fields
    # ps prints ?? on macOS and ? on Linux for a process without a tty.
    no_tty = tty in ("?", "??")
    return Process(pid, int(ppid), None if no_tty else tty, os.path.basename(comm))


def find_kiro(pid: int, lookup) -> Process | None:
    for _ in range(MAX_ANCESTORS):
        if pid <= 1:
            return None
        proc = lookup(pid)
        if proc is None:
            return None
        if proc.name == "kiro-cli":
            return proc
        pid = proc.ppid
    return None


def process_args(pid: int) -> list[str] | None:
    """Returns the exact argv of a process."""
    if sys.platform == "linux":
        return _linux_process_args(pid)
    if sys.platform == "darwin":
        return _darwin_process_args(pid)
    return None


def _linux_process_args(pid: int) -> list[str] | None:
    """Returns the argv of a process from /proc/PID/cmdline."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            raw = f.read()
    except OSError:
        return None
    if not raw.endswith(b"\0"):
        return None
    try:
        return [word.decode() for word in raw[:-1].split(b"\0")]
    except UnicodeDecodeError:
        return None


def _darwin_process_args(pid: int) -> list[str] | None:
    """Returns the exact argv of a process from sysctl KERN_PROCARGS2."""
    libc = ctypes.CDLL(None, use_errno=True)
    mib = (ctypes.c_int * 3)(CTL_KERN, KERN_PROCARGS2, pid)
    size = ctypes.c_size_t(0)
    if libc.sysctl(mib, 3, None, ctypes.byref(size), None, 0) != 0:
        return None
    buf = ctypes.create_string_buffer(size.value)
    if libc.sysctl(mib, 3, buf, ctypes.byref(size), None, 0) != 0:
        return None
    raw = buf.raw[: size.value]
    # Layout: int argc, exec path, NUL padding, argv strings, environment.
    argc = int.from_bytes(raw[:4], sys.byteorder)
    pos = raw.find(b"\0", 4)
    if pos < 0:
        return None
    while pos < len(raw) and raw[pos] == 0:
        pos += 1
    words = raw[pos:].split(b"\0", argc)[:argc]
    if len(words) != argc:
        return None
    try:
        return [word.decode() for word in words]
    except UnicodeDecodeError:
        return None


def write_tty(path: str, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_NOCTTY)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def resume_id(args: list[str]) -> str | None:
    """Returns the last --resume-id value in args, which exclude argv[0]."""
    found = None
    for i, arg in enumerate(args):
        if arg == "--resume-id":
            found = args[i + 1] if i + 1 < len(args) else None
        elif arg.startswith("--resume-id="):
            found = arg.split("=", 1)[1]
    return found


def wait_for_exec(
    pid: int, timeout: float = 10.0, interval: float = 0.1
) -> list[str] | None:
    """Returns the argv of pid once the wrapper has exec'd kiro-cli."""
    deadline = time.monotonic() + timeout
    while True:
        args = process_args(pid)
        if not args:
            return None
        if os.path.basename(args[0]) == "kiro-cli":
            return args
        if time.monotonic() >= deadline:
            return None
        time.sleep(interval)


def launch(pid: int) -> None:
    """Reports the resume command of a kiro-cli that the wrapper is starting."""
    token = os.environ.get("OSC7577_TOKEN")
    if not token:
        return
    args = wait_for_exec(pid)
    if args is None:
        return
    proc = ps_lookup(pid)
    if proc is None or proc.tty is None:
        return
    argv = resume_argv(args[1:], resume_id(args[1:]) or "")
    if argv is None:
        return
    report = report_sequence(argv, os.getcwd(), pid, int(time.time()), token)
    if report is not None:
        write_tty(f"/dev/{proc.tty}", report)


def main() -> None:
    token = os.environ.get("OSC7577_TOKEN")
    if not token:
        return
    data = json.load(sys.stdin)
    kiro = find_kiro(os.getppid(), ps_lookup)
    if kiro is None or kiro.tty is None:
        return
    args = process_args(kiro.pid)
    if not args:
        return
    argv = resume_argv(args[1:], data.get("session_id") or "")
    if argv is None:
        return
    report = report_sequence(
        argv, data.get("cwd") or "", kiro.pid, int(time.time()), token
    )
    if report is not None:
        write_tty(f"/dev/{kiro.tty}", report)


if __name__ == "__main__":
    # Reporting to Rex must never disturb Kiro, whatever goes wrong.
    with contextlib.suppress(Exception):
        if len(sys.argv) == 3 and sys.argv[1] == "launch":
            launch(int(sys.argv[2]))
        else:
            main()
