"""Terminal and tmux input and output. POSIX only."""

from __future__ import annotations

import contextlib
import os
import select
import signal
import subprocess
import termios
import time

from . import core

# mode -> (turn on, turn off)
SEQUENCES = {
    "legacy": (b"", b""),
    "kitty": (b"\x1b[>1u", b"\x1b[<u"),
    "modifyOtherKeys": (b"\x1b[>4;2m", b"\x1b[>4;0m"),
}
_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)


def write(fd: int, data: bytes) -> None:
    while data:
        data = data[os.write(fd, data) :]


def _exit_on_signal(number, _frame):
    raise SystemExit(128 + number)


@contextlib.contextmanager
def _uninterrupted():
    """Ignore signals while the terminal is being put back."""
    old = {s: signal.signal(s, signal.SIG_IGN) for s in _SIGNALS}
    try:
        yield
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)


@contextlib.contextmanager
def raw_terminal(fd: int):
    """No echo, no line buffering, Ctrl+C arrives as a byte. Always restored."""
    saved = termios.tcgetattr(fd)
    old = {s: signal.signal(s, _exit_on_signal) for s in _SIGNALS[1:]}
    try:
        attrs = termios.tcgetattr(fd)
        attrs[0] &= ~(termios.ICRNL | termios.INLCR | termios.IGNCR | termios.IXON | termios.ISTRIP)
        attrs[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG | termios.IEXTEN)
        attrs[6][termios.VMIN] = 1
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        termios.tcflush(fd, termios.TCIFLUSH)
        yield
    finally:
        with _uninterrupted(), contextlib.suppress(OSError, termios.error):
            termios.tcsetattr(fd, termios.TCSANOW, saved)
        for number, handler in old.items():
            signal.signal(number, handler)


@contextlib.contextmanager
def keyboard_mode(fd: int, mode: str):
    on, off = SEQUENCES[mode]
    try:
        write(fd, on)
        yield
    finally:
        with _uninterrupted(), contextlib.suppress(OSError):
            write(fd, off)


def read_key(fd: int, timeout: float, settle: float = 0.05) -> bytes:
    """Bytes of one key press, or b"" if nothing arrives before the timeout."""
    data = b""
    wait = timeout
    while len(data) < 256 and select.select([fd], [], [], wait)[0]:
        chunk = os.read(fd, 64)
        if not chunk:
            break
        data += chunk
        wait = settle
    return data


def query_kitty(fd: int, timeout: float = 1.0) -> bool | None:
    write(fd, b"\x1b[?u\x1b[c")
    reply = b""
    end = time.monotonic() + timeout
    while (left := end - time.monotonic()) > 0:
        reply += read_key(fd, left)
        # The device attributes answer comes last and ends the wait.
        if reply.endswith(b"c"):
            break
    return core.parse_kitty_reply(reply)


def capture(fd: int, mode: str, timeout: float, prompt=lambda: None) -> bytes:
    with keyboard_mode(fd, mode):
        # Drop old input before asking, so a quick key press is not lost.
        termios.tcflush(fd, termios.TCIFLUSH)
        prompt()
        return read_key(fd, timeout)


def _tmux(*args: str) -> str:
    try:
        done = subprocess.run(
            ["tmux", *args], capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def tmux_facts() -> dict:
    return {
        "version": _tmux("-V"),
        "extended_keys": _tmux("show-options", "-sv", "extended-keys"),
        "extended_keys_format": _tmux("show-options", "-sv", "extended-keys-format"),
        "terminal_features": _tmux("show-options", "-sv", "terminal-features"),
        "client_term": _tmux("display-message", "-p", "#{client_termname}"),
        "client_features": _tmux("display-message", "-p", "#{client_termfeatures}"),
    }
