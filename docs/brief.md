# Brief

## Problem

Shift Enter sends an unfinished prompt in AI coding agents. The system, the terminal, tmux or the app can drop the Shift, and the user cannot see which one.

## What it does

One command, `whichlayer`. It takes a key, Shift Enter by default, also Ctrl Enter and Alt Enter.

1. Outside tmux, ask the user to press the key in 3 modes. Legacy, kitty protocol (`CSI > 1 u`, pop with `CSI < u`), and xterm modifyOtherKeys (`CSI > 4;2 m`, reset with `CSI > 4;0 m`). Query kitty support with `CSI ? u` followed by `CSI c`. Record the raw bytes.
2. Save that result in the user cache folder.
3. Inside tmux, do the same. Also read `tmux -V`, `extended-keys`, `extended-keys-format` and `terminal-features`.
4. Compare and print one verdict.

Verdicts to support

* The key arrives with its modifier. Nothing is broken at this layer, name the mode the app must request.
* Same bytes as plain Enter in every mode outside tmux. The terminal or the system drops it. Say we cannot tell these two apart.
* Correct outside tmux, lost inside. tmux drops it.
* No bytes. Something before the terminal took the key.
* Bytes are already remapped, for example `ESC CR` or `LF`. Say so.

Each verdict prints what happened, the exact config line to fix it, and the command to run again. A rerun shows pass or fail against the last run. Never edit a user config file.
Flags, `--key`, `--json`, `--reset`, `--help`. Nothing else.
