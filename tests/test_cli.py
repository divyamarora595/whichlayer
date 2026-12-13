import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import whichlayer
from whichlayer import cli


class Cache(unittest.TestCase):
    def test_round_trip_and_corrupt_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "whichlayer" / "results.json"
            data = {"outside": {"k": {"captures": {"legacy": "0d"}}}, "last": {}}
            cli.save(path, data)
            self.assertEqual(cli.load(path), data)
            for junk in ("not json", "[]", '{"outside": 1}'):
                path.write_text(junk, encoding="utf-8")
                self.assertEqual(cli.load(path), {"outside": {}, "last": {}})

    def test_bad_record(self):
        for record in (None, "x", {}, {"captures": {"legacy": "zz"}}):
            self.assertIsNone(cli.decode(record))


class Run(unittest.TestCase):
    """The whole flow outside tmux, with the key presses replaced."""

    def run_main(self, path, data, argv, tmux=False):
        captures = dict.fromkeys(("legacy", "kitty", "modifyOtherKeys"), data)
        out = io.StringIO()
        with (
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(cli, "cache_file", return_value=path),
            mock.patch.object(cli, "run_probe", return_value=(captures, False)),
            mock.patch.object(cli.os, "environ", {"TERM": "xterm-ghostty", "TMUX": "1" if tmux else ""}),
            mock.patch.object(cli, "open_tty", return_value=-1),
            mock.patch.object(cli.os, "close"),
            contextlib.redirect_stdout(out),
        ):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_fail_then_pass_then_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "results.json"
            code, text = self.run_main(path, b"\r", [])
            self.assertEqual(code, 1)
            self.assertIn("Result: FAIL.", text)
            self.assertIn("keybind = shift+enter=text:\\x1b[13;2u", text)
            self.assertNotIn("\x1b", text)
            code, text = self.run_main(path, b"\x1b[13;2u", [])
            self.assertEqual(code, 0)
            self.assertIn("Last run: FAIL. This run: PASS.", text)
            code, text = self.run_main(path, b"\x1b[13;2u", ["--json"])
            self.assertEqual(json.loads(text)["previous"], "PASS")
            code, _ = self.run_main(path, b"", ["--reset"])
            self.assertEqual(code, 0)
            self.assertFalse(path.exists())


    def test_warns_when_tmux_is_on_another_terminal(self):
        facts = {"client_term": "xterm-kitty", "version": "tmux 3.4"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "results.json"
            self.run_main(path, b"\x1b[13;2u", [])
            fake = mock.Mock(tmux_facts=lambda: facts)
            with mock.patch.dict(sys.modules, {"whichlayer.term": fake}):
                with mock.patch.object(whichlayer, "term", fake, create=True):
                    _, text = self.run_main(path, b"\r", [], tmux=True)
            self.assertIn("Warning: The run outside tmux used a different terminal", text)


class Environment(unittest.TestCase):
    def test_terminal_name(self):
        table = [
            ({"TERM": "xterm-kitty"}, "kitty"),
            ({"TERM_PROGRAM": "ghostty"}, "ghostty"),
            ({"ALACRITTY_WINDOW_ID": "1"}, "alacritty"),
            ({"KONSOLE_VERSION": "230400"}, "konsole"),
            ({"TERM_PROGRAM": "WezTerm"}, "wezterm"),
            ({"TERM_PROGRAM": "vscode"}, "vscode"),
            ({"TERM_PROGRAM": "iTerm.app"}, "iterm2"),
            ({"TERM": "xterm-256color"}, ""),
        ]
        for env, want in table:
            with self.subTest(env=env), mock.patch.object(cli.os, "environ", env):
                self.assertEqual(cli.terminal_name(), want)

    def test_tmux_behind_ssh(self):
        with mock.patch.object(cli.os, "environ", {"TERM": "tmux-256color"}):
            self.assertIn("TMUX is not set", cli.terminal_warning(None, None))
        with mock.patch.object(cli.os, "environ", {"TERM": "xterm-256color"}):
            self.assertEqual(cli.terminal_warning(None, None), "")


class Flags(unittest.TestCase):
    def test_only_the_four_flags(self):
        options = {o for a in cli.parser()._actions for o in a.option_strings}
        self.assertEqual(options, {"-h", "--help", "--key", "--json", "--reset"})

    def test_windows_is_refused(self):
        err = io.StringIO()
        with mock.patch.object(sys, "platform", "win32"), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main([]), 2)
        self.assertIn("Windows is not supported", err.getvalue())


if __name__ == "__main__":
    unittest.main()
