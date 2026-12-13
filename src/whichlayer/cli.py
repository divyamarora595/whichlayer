"""Command line: flags, the saved result, and what gets printed."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

from . import core

TIMEOUT = 10.0
AMBER = "\x1b[38;5;214m"
RESET = "\x1b[0m"


class Quit(Exception):
    pass


def cache_file() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        xdg = os.environ.get("XDG_CACHE_HOME", "")
        base = Path(xdg) if os.path.isabs(xdg) else Path.home() / ".cache"
    return base / "whichlayer" / "results.json"


def load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data.get("outside"), dict) and isinstance(data.get("last"), dict):
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return {"outside": {}, "last": {}}


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temp, path)


def decode(record) -> dict[str, bytes] | None:
    try:
        return {mode: bytes.fromhex(value) for mode, value in record["captures"].items()}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def terminal_name() -> str:
    env = os.environ
    program = env.get("TERM_PROGRAM", "").lower()
    term = env.get("TERM", "")
    if "KITTY_WINDOW_ID" in env or term == "xterm-kitty":
        return "kitty"
    if program == "ghostty" or term == "xterm-ghostty":
        return "ghostty"
    if "ALACRITTY_WINDOW_ID" in env or term.startswith("alacritty"):
        return "alacritty"
    if "KONSOLE_VERSION" in env:
        return "konsole"
    return {"wezterm": "wezterm", "vscode": "vscode", "iterm.app": "iterm2"}.get(program, "")


def parser() -> argparse.ArgumentParser:
    out = argparse.ArgumentParser(
        prog="whichlayer",
        description="Find which layer drops the modifier from a key: terminal or tmux. "
        "Run it outside tmux first, then inside. Press q to quit at any prompt. "
        "Linux and macOS only.",
    )
    out.add_argument(
        "--key", default="shift+enter", type=str.lower, choices=sorted(core.KEYS),
        help="key to trace (default: shift+enter)",
    )
    out.add_argument("--json", action="store_true", help="print the result as JSON")
    out.add_argument("--reset", action="store_true", help="delete saved results and exit")
    return out


def open_tty() -> int | None:
    try:
        return os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return None


def terminal_warning(facts: dict | None, saved: dict | None) -> str:
    """Say so when the comparison may be with the wrong terminal."""
    if facts is None:
        # tmux on the far side of SSH sets TERM but not TMUX.
        if os.environ.get("TERM", "").startswith(("tmux", "screen")):
            return (
                "TERM says tmux or screen is in between, but TMUX is not set, as happens over "
                "SSH. It may be what drops the key. Run whichlayer on the machine where tmux runs."
            )
        return ""
    if saved and saved.get("term") and facts.get("client_term"):
        if saved["term"] != facts["client_term"]:
            return (
                "The run outside tmux used a different terminal type. "
                "Run whichlayer outside tmux in this terminal, then compare again."
            )
    return ""


def report(result: dict, compared: dict | None) -> None:
    """Plain lines that only append. Amber never carries meaning alone."""
    status = "PASS" if result["passed"] else "FAIL"
    head = f"Result: {status}."
    if sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
        head = AMBER + head + RESET
    print(f"\n{head} {result['happened']}")
    if compared:
        print(f"Compared with the run outside tmux on {compared.get('date', 'an unknown date')}.")
    if result["warning"]:
        print(f"Warning: {result['warning']}")
    if result["fix"]:
        print("Fix:")
        for line in result["fix"]:
            print(f"  {line}")
    print(f"Run again: {result['rerun']}")
    if result["previous"]:
        print(f"Last run: {result['previous']}. This run: {status}.")


def run_probe(fd: int, key: str, inside: bool):
    """Ask for the key once per mode. Returns (captures, kitty support)."""
    from . import term

    label = core.KEYS[key][0]

    def say(text: str) -> None:
        term.write(fd, (text + "\n").encode())

    with term.raw_terminal(fd):
        kitty = term.query_kitty(fd)
        answer = {True: "supported", False: "not supported", None: "no answer"}[kitty]
        say(f"whichlayer: {label}, {'inside' if inside else 'outside'} tmux.")
        say(f"Kitty protocol query: {answer}.")
        captures = {}
        for number, mode in enumerate(core.MODES, 1):
            prompt = (
                f"Step {number} of {len(core.MODES)}, {mode} mode. Press {label}. "
                "No response? Wait 10 seconds. q quits."
            )
            data = term.capture(fd, mode, TIMEOUT, lambda: say(prompt))
            if core.is_quit(data):
                raise Quit
            captures[mode] = data
            say(f"Got: {core.show(data)}")
    return captures, kitty


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if sys.platform not in ("linux", "darwin"):
        print("whichlayer supports Linux and macOS only. Windows is not supported.", file=sys.stderr)
        return 2

    path = cache_file()
    if args.reset:
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            print(f"Could not delete {path}: {error.strerror}", file=sys.stderr)
            return 2
        print("Saved results deleted.")
        return 0

    inside = bool(os.environ.get("TMUX"))
    cache = load(path)
    saved = cache["outside"].get(args.key)
    saved = saved if isinstance(saved, dict) else None
    outside = decode(saved) if inside else None
    facts = None
    captures: dict[str, bytes] = {}
    kitty = None
    terminal = terminal_name()

    if inside:
        from . import term

        facts = term.tmux_facts()
        terminal = str((saved or {}).get("terminal", ""))

    if not inside or outside is not None:
        fd = open_tty()
        if fd is None:
            print("whichlayer needs an interactive terminal.", file=sys.stderr)
            return 2
        try:
            captures, kitty = run_probe(fd, args.key, inside)
        except (Quit, KeyboardInterrupt):
            print("Stopped. Terminal restored. Nothing saved.", file=sys.stderr)
            return 130
        finally:
            os.close(fd)

    verdict = core.decide(args.key, captures, terminal=terminal, outside=outside, facts=facts)

    context = "tmux" if inside else "outside"
    slot = f"{context}:{args.key}"
    previous = cache["last"].get(slot)
    if verdict.code != "need_outside":
        if not inside:
            cache["outside"][args.key] = {
                "captures": {mode: data.hex() for mode, data in captures.items()},
                "kitty": kitty,
                "terminal": terminal,
                "term": os.environ.get("TERM", ""),
                "date": datetime.date.today().isoformat(),
            }
        cache["last"][slot] = "PASS" if verdict.passed else "FAIL"
        try:
            save(path, cache)
        except OSError as error:
            print(f"Could not save the result: {error.strerror}", file=sys.stderr)

    warning = terminal_warning(facts, saved)
    result = {
        "key": args.key,
        "context": context,
        "verdict": verdict.code,
        "passed": verdict.passed,
        "previous": previous,
        "happened": verdict.happened,
        "fix": list(verdict.fix),
        "warning": warning,
        "rerun": f"whichlayer --key {args.key}",
        "kitty_protocol": kitty,
        "captures": {mode: data.hex() for mode, data in captures.items()},
        "tmux": facts,
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        report(result, saved if inside else None)
    return 0 if verdict.passed else 1
