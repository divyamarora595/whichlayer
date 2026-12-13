import unittest

from whichlayer import core

# Byte sequences and where each comes from. None were typed from memory.
# kitty spec, "C0 controls" table and "CSI code ; modifiers u" form:
#   https://sw.kovidgoyal.net/kitty/keyboard-protocol/
CR = b"\r"
ALT_LEGACY = b"\x1b\r"
CSI_U_SHIFT = b"\x1b[13;2u"
CSI_U_ALT = b"\x1b[13;3u"
CSI_U_CTRL = b"\x1b[13;5u"
CSI_U_SHIFT_NUMLOCK = b"\x1b[13;130u"
# tmux source, input-keys.c, extended-keys-format xterm:
#   https://github.com/tmux/tmux/blob/master/input-keys.c
CSI_27_SHIFT = b"\x1b[27;2;13~"
# Recording: Windows console path, Ctrl+Enter arrives as 0a.
#   https://github.com/anthropics/claude-code/issues/92771
WINDOWS_CTRL = b"\x0a"
# Recording: Ghostty with `keybind = shift+enter=text:\x1b\r`.
#   https://github.com/anomalyco/opencode/issues/1505
GHOSTTY_REMAP = b"\x1b\r"
# Konsole default keytab, `key Return+Shift : "\EOM"`.
#   https://github.com/KDE/konsole/blob/master/data/keyboard-layouts/default.keytab
KONSOLE_SHIFT = b"\x1bOM"


def modes(legacy, kitty, mok):
    return dict(zip(core.MODES, (legacy, kitty, mok)))


ALL_CR = modes(CR, CR, CR)
KITTY_OK = modes(CR, CSI_U_SHIFT, CR)
MOK_OK = modes(CR, CR, CSI_27_SHIFT)
NOTHING = modes(b"", b"", b"")
FACTS_OFF = {
    "version": "tmux 3.4",
    "extended_keys": "off",
    "client_term": "xterm-256color",
    "client_features": "256,title",
}
FACTS_ON = {**FACTS_OFF, "extended_keys": "on", "client_features": "256,extkeys"}


class Classify(unittest.TestCase):
    def test_table(self):
        table = [
            ("shift+enter", CR, "plain"),
            ("shift+enter", b"", "none"),
            ("shift+enter", CR * 3, "plain"),
            ("shift+enter", CSI_U_SHIFT * 2, "kept"),
            ("alt+enter", ALT_LEGACY * 2, "kept"),
            ("shift+enter", CSI_U_SHIFT, "kept"),
            ("shift+enter", CSI_U_SHIFT_NUMLOCK, "kept"),
            ("shift+enter", CSI_27_SHIFT, "kept"),
            ("shift+enter", GHOSTTY_REMAP, "remapped"),
            ("shift+enter", KONSOLE_SHIFT, "remapped"),
            ("shift+enter", CSI_U_CTRL, "remapped"),
            ("alt+enter", ALT_LEGACY, "kept"),
            ("alt+enter", CSI_U_ALT, "kept"),
            ("ctrl+enter", CSI_U_CTRL, "kept"),
            ("ctrl+enter", WINDOWS_CTRL, "remapped"),
            ("ctrl+enter", CR, "plain"),
        ]
        for key, data, want in table:
            with self.subTest(key=key, data=data):
                self.assertEqual(core.classify(key, data), want)


class Decide(unittest.TestCase):
    def test_outside_tmux(self):
        table = [
            ("shift+enter", KITTY_OK, "ok", "CSI > 1 u"),
            ("shift+enter", MOK_OK, "ok", "CSI > 4;2 m"),
            ("shift+enter", ALL_CR, "dropped", "cannot tell these two apart"),
            ("shift+enter", NOTHING, "no_bytes", "before the terminal"),
            ("shift+enter", modes(*[GHOSTTY_REMAP] * 3), "remapped", "ESC CR"),
            ("shift+enter", modes(*[KONSOLE_SHIFT] * 3), "remapped", "ESC OM"),
            ("ctrl+enter", modes(*[WINDOWS_CTRL] * 3), "remapped", "cannot tell which"),
            ("alt+enter", modes(*[ALT_LEGACY] * 3), "ok", "plain legacy"),
            ("shift+enter", modes(CR, b"", CR), "incomplete", "no clear answer"),
        ]
        for key, captures, code, text in table:
            with self.subTest(code=code, key=key):
                verdict = core.decide(key, captures)
                self.assertEqual(verdict.code, code)
                self.assertIn(text, verdict.happened)
                self.assertEqual(verdict.passed, code == "ok")

    def test_inside_tmux(self):
        table = [
            (MOK_OK, ALL_CR, FACTS_OFF, "tmux_drops"),
            (MOK_OK, MOK_OK, FACTS_ON, "ok"),
            (MOK_OK, NOTHING, FACTS_ON, "no_bytes"),
            (MOK_OK, modes(*[ALT_LEGACY] * 3), FACTS_ON, "remapped"),
            (ALL_CR, ALL_CR, FACTS_OFF, "dropped"),
            (None, ALL_CR, FACTS_OFF, "need_outside"),
        ]
        for outside, inside, facts, code in table:
            with self.subTest(code=code):
                verdict = core.decide("shift+enter", inside, outside=outside, facts=facts)
                self.assertEqual(verdict.code, code)

    def test_every_failure_has_a_fix(self):
        for captures in (ALL_CR, NOTHING, modes(*[GHOSTTY_REMAP] * 3)):
            self.assertTrue(core.decide("shift+enter", captures).fix)


class Fixes(unittest.TestCase):
    def test_tmux_off(self):
        fix = core.tmux_fix("shift+enter", MOK_OK, FACTS_OFF, "")
        self.assertIn("set -s extended-keys on", fix)
        self.assertIn("set -as terminal-features 'xterm-256color:extkeys'", fix)
        self.assertNotIn("does not send this key", " ".join(fix))

    def test_terminal_that_only_speaks_kitty_needs_a_binding(self):
        fix = core.tmux_fix("shift+enter", KITTY_OK, FACTS_OFF, "kitty")
        self.assertIn("map shift+enter send_text all \\x1b[13;2u", fix)

    def test_old_tmux(self):
        fix = core.tmux_fix("shift+enter", MOK_OK, {"version": "tmux 3.1c"}, "")
        self.assertIn("Upgrade tmux", fix[0])

    def test_hostile_terminal_name_is_not_printed(self):
        facts = {**FACTS_OFF, "client_term": "x'; run-shell 'id"}
        fix = core.tmux_fix("shift+enter", MOK_OK, facts, "")
        self.assertIn("set -as terminal-features 'xterm*:extkeys'", fix)

    def test_show_never_returns_control_bytes(self):
        self.assertTrue(core.show(bytes(range(256))).isprintable())


class Replies(unittest.TestCase):
    def test_kitty_query(self):
        self.assertIs(core.parse_kitty_reply(b"\x1b[?0u\x1b[?62;c"), True)
        self.assertIs(core.parse_kitty_reply(b"\x1b[?1;2c"), False)
        self.assertIsNone(core.parse_kitty_reply(b""))

    def test_quit(self):
        for data in (b"q", b"qqq", b"\x03", b"\x1b", b"\x1b[99;5u", b"\x1b[27;5;99~"):
            self.assertTrue(core.is_quit(data), data)
        for data in (CR, ALT_LEGACY, CSI_U_SHIFT, b"\x1b[99;2u", b""):
            self.assertFalse(core.is_quit(data), data)


if __name__ == "__main__":
    unittest.main()
