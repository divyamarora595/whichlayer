# Verdicts and fixes

[User guide](guide.md) · [How it works](how-it-works.md) · [Privacy](privacy.md) · [README](../README.md)

Each run ends with one verdict. The code is in the `--json` output.

| Code | Result | Layer |
| --- | --- | --- |
| [`ok`](#ok) | PASS | none at this layer |
| [`dropped`](#dropped) | FAIL | terminal or system |
| [`tmux_drops`](#tmux_drops) | FAIL | tmux |
| [`no_bytes`](#no_bytes) | FAIL | something in front of the program |
| [`remapped`](#remapped) | FAIL | a key binding |
| [`incomplete`](#incomplete) | FAIL | unknown |
| [`need_outside`](#need_outside) | FAIL | nothing to compare yet |

## ok

The key arrived with its modifier. The verdict names the mode your app has to request. If the app still sends your prompt, the app is not requesting that mode.

![A passing run](screenshots/2-outside-pass.png)

## dropped

The same bytes as plain Enter in every mode, outside tmux. The terminal or the system drops the modifier. The bytes cannot separate those two.

Bind the key in your terminal, using the lines below. If that changes nothing, look for a system or window manager shortcut.

![A terminal that drops Shift](screenshots/1-terminal-drops.png)

## tmux_drops

Correct outside tmux, lost inside. The usual fix is two lines in `~/.tmux.conf`. Use your own terminal name, which the tool prints.

```conf
set -s extended-keys on
set -as terminal-features 'xterm-256color:extkeys'
```

Then reload, detach and attach. tmux asks your terminal for xterm modifyOtherKeys only. If your terminal does not send the key in that mode, as kitty does not, you also need a terminal binding from below.

![tmux dropping the modifier](screenshots/3-tmux-drops.png)

## no_bytes

Nothing arrived in any mode. Something took the key first: a system shortcut, a terminal shortcut, or, inside tmux, a tmux binding.

```sh
tmux list-keys -T root
```

## remapped

The key arrived as something else. Common cases:

| Bytes | Where it can come from |
| --- | --- |
| `ESC CR` | A terminal binding such as Ghostty's `shift+enter=text:\x1b\r` ([example](https://github.com/anomalyco/opencode/issues/1505)) |
| `ESC OM` | [Konsole's default key layout](https://github.com/KDE/konsole/blob/master/data/keyboard-layouts/default.keytab) |
| `LF` | A binding, or for Ctrl+Enter a [terminal that sends LF by design](https://github.com/anthropics/claude-code/issues/92771) |

Remove the binding, or replace it with the line for your terminal below. Keep it if your app already treats those bytes as a new line.

## incomplete

Some modes got plain Enter and some got nothing. Run again and press the key at all three prompts.

## need_outside

You ran it inside tmux first. Detach and run it once in the same terminal.

## Terminal bindings for Shift+Enter

For Ctrl+Enter use `13;5u`, for Alt+Enter `13;3u`. These lines follow each project's documentation and have not been run in those terminals. A program that does not understand the sequence may print it as text.

### kitty

Add to ~/.config/kitty/kitty.conf:

```conf
map shift+enter send_text all \x1b[13;2u
```

### Ghostty

Add to the Ghostty config file:

```conf
keybind = shift+enter=text:\x1b[13;2u
```

### WezTerm

Add to the keys table in ~/.wezterm.lua:

```lua
{ key = "Enter", mods = "SHIFT", action = wezterm.action.SendString("\x1b[13;2u") },
```

### Alacritty

Add to the bindings list under [keyboard] in alacritty.toml:

```toml
{ key = "Return", mods = "Shift", chars = "\u001b[13;2u" }
```

### VS Code terminal

Add to keybindings.json in VS Code:

```json
{ "key": "shift+enter", "command": "workbench.action.terminal.sendSequence", "args": { "text": "\u001b[13;2u" }, "when": "terminalFocus" }
```

### iTerm2

In iTerm2 open Settings, Profiles, Keys, Key Mappings, and add:

```text
Shift+Enter, action Send Escape Sequence, value [13;2u
```

### Konsole

Add to your Konsole keytab file:

```text
key Return+Shift : "\E[13;2u"
```
