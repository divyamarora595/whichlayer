"""Pure logic: captured bytes and tmux facts go in, a verdict comes out.

Assumptions:
- A capture is the bytes one key press produced; b"" means nothing arrived in time.
- ESC CR is the normal legacy form of Alt+Enter, so it counts as kept for that key only.
- tmux asks the outer terminal for xterm modifyOtherKeys, never the kitty protocol.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# name -> (label, xterm modifier parameter)
KEYS = {
    "shift+enter": ("Shift+Enter", 2),
    "alt+enter": ("Alt+Enter", 3),
    "ctrl+enter": ("Ctrl+Enter", 5),
}
MODES = ("legacy", "kitty", "modifyOtherKeys")
REQUEST = {
    "legacy": "nothing; plain legacy mode already carries it",
    "kitty": "the kitty keyboard protocol (CSI > 1 u)",
    "modifyOtherKeys": "xterm modifyOtherKeys (CSI > 4;2 m)",
}

_CSI_U = re.compile(rb"\x1b\[13(?:;(\d+)(?::1)?)?u")
_CSI_27 = re.compile(rb"\x1b\[27;(\d+);13~")


@dataclass(frozen=True)
class Verdict:
    code: str
    happened: str
    fix: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return self.code == "ok"


def show(data: bytes) -> str:
    """Printable form of captured bytes. Never returns a control character."""
    if not data:
        return "nothing"
    names = {0x0D: "CR ", 0x0A: "LF ", 0x1B: "ESC ", 0x20: "SP "}
    text = "".join(
        names.get(b, chr(b) if 0x20 < b < 0x7F else f"\\x{b:02x} ") for b in data
    )
    return f"{text.strip()}  (hex {data.hex(' ')})"


def _once(data: bytes) -> bytes:
    """A held key repeats, so keep one copy of a repeated sequence."""
    repeated = re.fullmatch(rb"(.+?)\1+", data, re.DOTALL)
    return repeated.group(1) if repeated else data


def classify(key: str, data: bytes) -> str:
    """One of: kept, plain, remapped, none."""
    want = KEYS[key][1]
    if not data:
        return "none"
    data = _once(data)
    if data == b"\r":
        return "plain"
    if key == "alt+enter" and data == b"\x1b\r":
        return "kept"
    match = _CSI_U.fullmatch(data) or _CSI_27.fullmatch(data)
    if match:
        # Bits 64 and 128 are Caps Lock and Num Lock.
        got = ((int(match.group(1) or 1) - 1) & 0x3F) + 1
        if got == want:
            return "kept"
        if got == 1:
            return "plain"
    return "remapped"


def parse_kitty_reply(reply: bytes) -> bool | None:
    """Answer to CSI ? u CSI c. None means the terminal answered neither."""
    if re.search(rb"\x1b\[\?\d+u", reply):
        return True
    if re.search(rb"\x1b\[\?[\d;]*c", reply):
        return False
    return None


def is_quit(data: bytes) -> bool:
    """q, Esc or Ctrl+C, in any of the three keyboard modes."""
    data = _once(data)
    if data in (b"q", b"Q", b"\x1b", b"\x03", b"\x1b[27u", b"\x1b[27;5;99~"):
        return True
    match = re.fullmatch(rb"\x1b\[99;(\d+)u", data)
    return bool(match) and bool((int(match.group(1)) - 1) & 4)


def bind_line(terminal: str, key: str) -> tuple[str, ...]:
    """How to make the outer terminal send CSI 13;<mod>u for this key."""
    label, mod = KEYS[key]
    name = key.split("+")[0]
    seq = f"13;{mod}u"
    lines = {
        "kitty": (
            "Add to ~/.config/kitty/kitty.conf:",
            f"map {name}+enter send_text all \\x1b[{seq}",
        ),
        "ghostty": (
            "Add to the Ghostty config file:",
            f"keybind = {name}+enter=text:\\x1b[{seq}",
        ),
        "wezterm": (
            "Add to the keys table in ~/.wezterm.lua:",
            f'{{ key = "Enter", mods = "{name.upper()}", '
            f'action = wezterm.action.SendString("\\x1b[{seq}") }},',
        ),
        "alacritty": (
            "Add to the bindings list under [keyboard] in alacritty.toml:",
            f'{{ key = "Return", mods = "{name.title().replace("Ctrl", "Control")}", '
            f'chars = "\\u001b[{seq}" }}',
        ),
        "vscode": (
            "Add to keybindings.json in VS Code:",
            f'{{ "key": "{name}+enter", "command": "workbench.action.terminal.sendSequence", '
            f'"args": {{ "text": "\\u001b[{seq}" }}, "when": "terminalFocus" }}',
        ),
        "iterm2": (
            "In iTerm2 open Settings, Profiles, Keys, Key Mappings, and add:",
            f"{label}, action Send Escape Sequence, value [{seq}",
        ),
        "konsole": (
            "Add to your Konsole keytab file:",
            f'key Return+{name.title()} : "\\E[{seq}"',
        ),
    }
    return lines.get(
        terminal,
        (f"In your terminal settings, bind {label} to send this sequence: ESC [{seq}",),
    )


def tmux_version(text: str) -> tuple[int, int] | None:
    match = re.search(r"(\d+)\.(\d+)", text or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def tmux_fix(key: str, outside: dict[str, bytes], facts: dict, terminal: str) -> tuple[str, ...]:
    version = tmux_version(facts.get("version", ""))
    if version and version < (3, 2):
        return ("Upgrade tmux to 3.2 or newer. Your version has no extended keys.",)

    lines: list[str] = []
    term = facts.get("client_term") or ""
    if not re.fullmatch(r"[A-Za-z0-9._+-]+", term):
        term = "xterm*"
    if facts.get("extended_keys") not in ("on", "always"):
        lines += ["Add to ~/.tmux.conf:", "set -s extended-keys on"]
    if "extkeys" not in (facts.get("client_features") or "").split(","):
        if not lines:
            lines.append("Add to ~/.tmux.conf:")
        lines.append(f"set -as terminal-features '{term}:extkeys'")
    if lines:
        lines.append("Then run: tmux source-file ~/.tmux.conf")
        lines.append("Then detach and attach tmux again.")

    # tmux only asks the terminal for modifyOtherKeys. If that mode did not
    # work outside, the terminal has to send the sequence by itself.
    reaches_tmux = any(
        classify(key, outside.get(mode, b"")) == "kept" for mode in ("legacy", "modifyOtherKeys")
    )
    if not reaches_tmux:
        lines.append("Your terminal does not send this key in the mode tmux asks for.")
        lines += bind_line(terminal, key)

    if not lines:
        lines = [
            "tmux settings look right. Detach and attach tmux, then run again.",
            "Also check for a binding on this key: tmux list-keys -T root",
        ]
    return tuple(lines)


def decide(
    key: str,
    captures: dict[str, bytes],
    *,
    terminal: str = "",
    outside: dict[str, bytes] | None = None,
    facts: dict | None = None,
) -> Verdict:
    """Verdict for one run.

    Outside tmux pass only the captures. Inside tmux also pass facts, and the
    saved outside captures as `outside` (None if there are none).
    """
    label = KEYS[key][0]
    inside = facts is not None
    if inside:
        if outside is None:
            return Verdict(
                "need_outside",
                "No result from outside tmux yet, so there is nothing to compare with.",
                ("Leave tmux (detach) and run whichlayer in the same terminal first.",),
            )
        upstream = decide(key, outside, terminal=terminal)
        if not upstream.passed:
            return Verdict(
                upstream.code,
                "The saved run outside tmux already failed. " + upstream.happened,
                upstream.fix,
            )

    kinds = {mode: classify(key, captures.get(mode, b"")) for mode in MODES}
    kept = [mode for mode in MODES if kinds[mode] == "kept"]
    where = "inside tmux" if inside else "at your terminal"

    if kept:
        mode = kept[0]
        return Verdict(
            "ok",
            f"{label} arrives with its modifier {where}. Nothing is broken at this layer. "
            f"The app must request {REQUEST[mode]}.",
        )

    seen = set(kinds.values())
    if "remapped" in seen:
        data = next(captures[m] for m in MODES if kinds[m] == "remapped")
        happened = f"{label} is already remapped {where}. It arrives as {show(data)}."
        if key == "ctrl+enter" and data == b"\n":
            happened += " Some terminals send LF for Ctrl+Enter by design; we cannot tell which."
        if inside:
            fix = ("Check for a tmux binding on this key: tmux list-keys -T root",)
        else:
            fix = (
                "Find the line in your terminal config that rebinds this key and remove it.",
                "Or replace it:",
                *bind_line(terminal, key),
            )
        return Verdict("remapped", happened, fix)

    if seen == {"none"}:
        if inside:
            return Verdict(
                "no_bytes",
                f"Nothing arrived inside tmux, but the key works outside. tmux took {label}.",
                ("Find the binding: tmux list-keys -T root", "Remove it from ~/.tmux.conf."),
            )
        return Verdict(
            "no_bytes",
            f"No bytes arrived. Something before the terminal program took {label}.",
            (
                "There is no config line for this. Check system and window manager shortcuts,",
                "and your terminal's own shortcuts, for this key.",
            ),
        )

    if seen == {"plain"}:
        if inside:
            return Verdict(
                "tmux_drops",
                f"{label} is correct outside tmux and lost inside. tmux drops the modifier.",
                tmux_fix(key, outside, facts, terminal),
            )
        return Verdict(
            "dropped",
            f"{label} sends the same bytes as plain Enter in every mode. The terminal or the "
            "system drops the modifier. We cannot tell these two apart.",
            bind_line(terminal, key),
        )

    return Verdict(
        "incomplete",
        "Some modes got plain Enter and some got nothing, so there is no clear answer.",
        ("Run again and press the key at each of the three prompts.",),
    )
