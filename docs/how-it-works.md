# How it works

[User guide](guide.md) · [Verdicts](verdicts.md) · [Privacy](privacy.md) · [README](../README.md)

## The four layers

| Layer | What can go wrong | Can whichlayer see it? |
| --- | --- | --- |
| System | A desktop shortcut takes the key | Only as "nothing arrived" |
| Terminal | Sends the same bytes with and without Shift | Yes, but not apart from the system |
| tmux | Drops the modifier while passing it on | Yes, by comparing two runs |
| App | Does not ask for a mode that carries Shift | No. It names the mode to ask for |

## Three keyboard modes

A terminal program can ask for richer key reports. whichlayer tries each way.

| Mode | Turned on with | Turned off with | Shift+Enter when supported |
| --- | --- | --- | --- |
| legacy | nothing | nothing | often `CR`, the same as Enter |
| [kitty protocol](https://sw.kovidgoyal.net/kitty/keyboard-protocol/) | `CSI > 1 u` | `CSI < u` | `CSI 13;2 u` |
| xterm modifyOtherKeys | `CSI > 4;2 m` | `CSI > 4;0 m` | `CSI 27;2;13 ~` or `CSI 13;2 u` |

`CSI` is the two bytes `ESC [`. Before the first prompt it sends `CSI ? u` and then `CSI c`, to ask whether the terminal supports the kitty protocol.

## Reading the bytes

| Kind | Rule |
| --- | --- |
| kept | A sequence for Enter with the right modifier: 2 Shift, 3 Alt, 5 Ctrl. For Alt+Enter, `ESC CR` also counts |
| plain | `CR`, or an Enter sequence with no modifier |
| remapped | Anything else |
| none | Nothing in 10 seconds |

Caps Lock and Num Lock are ignored. A held key that repeats is counted once.

## tmux

* With `extended-keys on`, a program in a pane gets modified keys only after it asks.
* tmux asks your terminal for modifyOtherKeys, and only when the terminal has the `extkeys` feature.
* tmux does not pass the kitty protocol through.
* From tmux 3.5 the default output is `CSI 27;2;13 ~`. `extended-keys-format csi-u` changes it to `CSI 13;2 u`.
* [kitty ignores modifyOtherKeys](https://github.com/kovidgoyal/kitty/blob/master/kitty/screen.c), so tmux settings alone do not help there.

CI runs a real tmux client on a pty, writes `CSI 13;2 u` into it and checks what the pane receives, with extended keys off and on. It has run with tmux 3.6 on Linux and 3.8 on macOS.

## Code

| File | Job |
| --- | --- |
| [`core.py`](../src/whichlayer/core.py) | Pure logic. Bytes and tmux facts go in, a verdict comes out |
| [`term.py`](../src/whichlayer/term.py) | Terminal and tmux input and output |
| [`cli.py`](../src/whichlayer/cli.py) | Flags, saved results, printing |

The terminal mode and keyboard protocol are restored after Ctrl+C, a timeout, an error, `SIGTERM` and `SIGHUP`. `SIGKILL` cannot be caught.

The original problem statement is in [brief.md](brief.md).
