<h1 align="center">
  <img src="docs/banner.svg" alt="whichlayer" width="820">
</h1>

<p align="center">
  <b>Shift+Enter sent your unfinished prompt? See whether your terminal or tmux dropped the Shift.</b>
</p>

<p align="center">
  <a href="https://github.com/divyamarora595/whichlayer/actions/workflows/test.yml"><img src="https://github.com/divyamarora595/whichlayer/actions/workflows/test.yml/badge.svg" alt="Test status"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-ffb000" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-ffb000" alt="Linux and macOS">
  <img src="https://img.shields.io/badge/dependencies-none-ffb000" alt="No dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-ffb000" alt="MIT license"></a>
</p>

<p align="center">
  <a href="https://divyamarora595.github.io/whichlayer/">Website</a> &middot;
  <a href="#install-and-run">Install</a> &middot;
  <a href="docs/guide.md">User guide</a> &middot;
  <a href="#features">Features</a> &middot;
  <a href="#verdicts">Verdicts</a> &middot;
  <a href="#compared-with-other-tools">Compare</a> &middot;
  <a href="#known-limits">Limits</a> &middot;
  <a href="#roadmap">Roadmap</a>
</p>

<p align="center">
  <img src="docs/screenshots/3-tmux-drops.png" alt="whichlayer inside tmux: Result FAIL, tmux drops the modifier, followed by the lines to add" width="820">
</p>

## Why it exists

Shift+Enter sends an unfinished prompt in some AI coding agents. The system, the terminal, tmux or the app can drop the Shift. You cannot see which one, so this tool asks you to press the key and reads the bytes.

## Install and run

```sh
pipx install git+https://github.com/divyamarora595/whichlayer
whichlayer     # first, outside tmux
tmux
whichlayer     # then inside
```

With uv: `uvx --from git+https://github.com/divyamarora595/whichlayer whichlayer`

Needs Python 3.10 or newer on Linux or macOS. No other Python packages.

## Flags

* `--key shift+enter` (default), `ctrl+enter` or `alt+enter`
* `--json` prints the result as JSON
* `--reset` deletes saved results
* `--help`

Press q at any prompt to quit. Each wait ends after 10 seconds or less. The terminal mode is restored after Ctrl+C, a timeout or an error. whichlayer never edits your config files.

Exit codes: 0 pass, 1 fail, 2 cannot run, 130 you quit.

## Features

The screenshots are real runs of the tool on a pty. The terminal is xterm.js 6.1.0 beta and a script presses the keys. They are not a desktop terminal.

### Says when it cannot tell

If every mode gives plain Enter outside tmux, the terminal or the system dropped Shift. Bytes alone cannot separate the two, and the tool says so.

![A terminal without the kitty protocol: CR in all three modes, Result FAIL](docs/screenshots/1-terminal-drops.png)

### Names the mode the app must request

It tries legacy mode, the kitty keyboard protocol and xterm modifyOtherKeys.

![Shift+Enter arrives in kitty mode, Result PASS](docs/screenshots/2-outside-pass.png)

### Gives the lines to add

The fix is for you to apply. Here the two printed tmux lines are in `~/.tmux.conf`. The terminal binding it also asked for was set in the screenshot script.

![The tmux config file with the two printed lines](docs/screenshots/4-fix.png)

### Compares with the last run

![After the fix: Result PASS, last run FAIL](docs/screenshots/5-tmux-pass.png)

### Prints JSON

![The JSON result with the captured bytes and tmux settings](docs/screenshots/6-json.png)

## Documentation

| Page | What is in it |
| --- | --- |
| [User guide](docs/guide.md) | A run from start to finish, flags, exit codes and JSON |
| [Verdicts and fixes](docs/verdicts.md) | What each result means and the lines to add |
| [How it works](docs/how-it-works.md) | The layers, the keyboard modes and the tmux rules |
| [Privacy](docs/privacy.md) | What it reads and saves |

## Verdicts

| JSON code | Meaning |
| --- | --- |
| `ok` | The key arrives with its modifier. |
| `dropped` | Plain Enter in every mode outside tmux. Terminal or system. |
| `tmux_drops` | Correct outside tmux, lost inside. |
| `no_bytes` | Nothing arrived. Something took the key first. |
| `remapped` | The key arrives as other bytes, for example `ESC CR` or `LF`. |
| `incomplete` | Some modes gave plain Enter and some nothing. Run again. |
| `need_outside` | Run it outside tmux first. |

## Compared with other tools

**kitty `kitten show_key`** shows what kitty sends for any key you press.
Better than whichlayer: it works with every key and is good for exploring. It does not compare tmux with the outer terminal or print a fix.

**[konsole-claude-fix](https://github.com/llupRisinglll/konsole-claude-fix)** installs a key layout for Konsole.
Better than whichlayer: it applies the change for you and also fixes other keys, such as Ctrl+arrows. It is only for Konsole and does not tell you which layer failed.

**Claude Code [`/terminal-setup`](https://code.claude.com/docs/en/terminal-config)** writes a Shift+Enter binding for some terminals.
Better than whichlayer: one command, and the file is edited for you. Its docs say to run it outside tmux, and that tmux needs its own settings.

## Known limits

* Windows is not supported.
* It cannot separate a terminal that drops Shift from a system that does.
* It does not test your app. It tells you which mode the app has to request.
* The config lines for named terminals follow each project's docs. They have not been run in those terminals.
* One saved outside result per key. Run it outside tmux again after you change terminals. It warns only when `TERM` differs.
* Over SSH from inside a local tmux, run it on the machine where tmux runs.
* GNU screen and nested tmux are not handled.
* Tested in CI with tmux 3.6 on Linux and 3.8 on macOS. Older versions have not been run.
* On a very slow SSH link, a late terminal reply could be read as a key.
* Some terminals send LF for Ctrl+Enter by design. The tool cannot tell that from a remap.

## Roadmap

* Check the config lines in real kitty, Ghostty, WezTerm, Alacritty, iTerm2, VS Code and Konsole.
* GNU screen support.
* Save one outside result per terminal.
* Say which keyboard mode common coding agents request.

## Develop

```sh
pip install .
python -m unittest discover -s tests
```

The tmux tests need tmux. The byte sequences in `tests/test_core.py` each name their source.

To retake the screenshots on Linux: `cd scripts && npm install && npx playwright install chromium`, then `node scripts/screenshots.mjs docs/screenshots` with whichlayer installed.

## Checks on the docs page

Run on 2026-12-13 with Lighthouse 13.8.0, mobile setting, against a local server.

| Category | Score |
| --- | --- |
| Performance | 91 to 100 over four runs |
| Accessibility | 100 |
| Best Practices | 100 |
| SEO | 91 |
| Agentic Browsing | 50 |

axe 4.14.1 found no violations. It could not judge colour contrast over the gradient, so it was calculated separately from the page colours: the lowest ratio is 7.5 to 1.

The full results are in [docs/audit](docs/audit).

## License

MIT
