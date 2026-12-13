# User guide

[Verdicts](verdicts.md) · [How it works](how-it-works.md) · [Privacy](privacy.md) · [README](../README.md)

## Install

Needs Linux or macOS and Python 3.10 or newer. Windows is not supported.

```sh
pipx install git+https://github.com/divyamarora595/whichlayer
```

Or run it once with uv, without installing:

```sh
uvx --from git+https://github.com/divyamarora595/whichlayer whichlayer
```

## 1. Run it outside tmux

```sh
whichlayer
```

It asks for Shift+Enter three times, once in each keyboard mode. Press it at each prompt. If nothing happens, wait 10 seconds and it moves on. Press q to quit.

![A run outside tmux where the key arrives in kitty mode](screenshots/2-outside-pass.png)

The `Got:` lines are the bytes that arrived. `CR` alone is what plain Enter sends.

## 2. Run it inside tmux

Run the same command in a tmux pane, in the same terminal. It compares the two runs and names the layer.

![Inside tmux the modifier is lost, with the lines to add](screenshots/3-tmux-drops.png)

## 3. Apply the fix yourself

whichlayer prints the lines. It never edits a file.

![The tmux config file with the two printed lines](screenshots/4-fix.png)

Reload tmux, then detach and attach again:

```sh
tmux source-file ~/.tmux.conf
tmux detach
tmux attach
```

## 4. Run it again

The last line compares this run with the one before.

![After the fix the run passes, and the last run had failed](screenshots/5-tmux-pass.png)

## Other keys

```sh
whichlayer --key ctrl+enter
whichlayer --key alt+enter
```

Results are saved per key, so run each key outside tmux first.

## Flags

| Flag | What it does |
| --- | --- |
| `--key` | `shift+enter` (default), `ctrl+enter` or `alt+enter` |
| `--json` | Prints the result as JSON |
| `--reset` | Deletes saved results |
| `--help` | Shows help |

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Pass |
| 1 | Fail |
| 2 | Cannot run, for example no terminal or an unsupported system |
| 130 | You quit |

## JSON output

![The JSON result](screenshots/6-json.png)

| Field | Content |
| --- | --- |
| `key` | The key you traced |
| `context` | `outside` or `tmux` |
| `verdict` | One of the [verdict codes](verdicts.md) |
| `passed` | `true` or `false` |
| `previous` | `PASS`, `FAIL` or `null` |
| `happened` | What happened, in a sentence |
| `fix` | Lines to apply, as a list |
| `warning` | Empty, or why the comparison may be wrong |
| `rerun` | The command to run again |
| `kitty_protocol` | Answer to the kitty query: `true`, `false` or `null` |
| `captures` | Bytes per mode, in hex |
| `tmux` | tmux version and settings, or `null` outside tmux |

Prompts go to the terminal, so `whichlayer --json > result.json` writes only the JSON.

## Over SSH

tmux sets `TMUX` only on the machine where it runs. If you SSH from inside tmux, run whichlayer on your own machine first. It prints a warning when `TERM` shows that tmux is in between.
