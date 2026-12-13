# Privacy

[User guide](guide.md) · [Verdicts](verdicts.md) · [How it works](how-it-works.md) · [README](../README.md)

whichlayer makes no network connections. It never edits your config files.

## What it reads

* The bytes that arrive at the three prompts, up to 256 per prompt. If you type something else there, those bytes are what it records.
* These environment variables: `TMUX`, `TERM`, `TERM_PROGRAM`, `KITTY_WINDOW_ID`, `ALACRITTY_WINDOW_ID`, `KONSOLE_VERSION`, `NO_COLOR`, `XDG_CACHE_HOME`.
* Inside tmux: `tmux -V`, the options `extended-keys`, `extended-keys-format` and `terminal-features`, and the client's terminal name and features.

## What it saves

One file, readable only by you:

* Linux: `~/.cache/whichlayer/results.json`, or under `XDG_CACHE_HOME`
* macOS: `~/Library/Caches/whichlayer/results.json`

It holds, per key, the bytes from the run outside tmux, the kitty query answer, the terminal name, `TERM` and the date. It also holds PASS or FAIL for the last run.

Delete it with `whichlayer --reset`.

## Before you paste output into an issue

`--json` includes your tmux version, terminal name and `terminal-features`. Read it before you share it.
