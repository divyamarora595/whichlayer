"""The real command on a real pty, with this test playing the terminal."""

import os
import select
import sys
import tempfile
import time
import unittest


@unittest.skipUnless(sys.platform in ("linux", "darwin"), "needs a POSIX pty")
class Command(unittest.TestCase):
    def run_command(self, home, keys, args=()):
        import pty

        pid, fd = pty.fork()
        if pid == 0:
            env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "XDG_CACHE_HOME")}
            env.update(HOME=home, TERM="xterm-256color")
            os.execve(sys.executable, [sys.executable, "-m", "whichlayer", *args], env)
        out = b""
        answered = sent = 0
        end = time.monotonic() + 40
        try:
            while time.monotonic() < end:
                if not select.select([fd], [], [], 0.1)[0]:
                    continue
                try:
                    chunk = os.read(fd, 1024)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
                if not answered and b"\x1b[c" in out:
                    os.write(fd, b"\x1b[?0u\x1b[?62;c")
                    answered = 1
                if sent < len(keys) and f"Step {sent + 1} of 3".encode() in out:
                    if b"q quits." in out.split(f"Step {sent + 1} of 3".encode())[1]:
                        os.write(fd, keys[sent])
                        sent += 1
        finally:
            os.close(fd)
        _, status = os.waitpid(pid, 0)
        return os.waitstatus_to_exitcode(status), out.decode(errors="replace")

    def test_pass_then_fail_then_quit(self):
        with tempfile.TemporaryDirectory() as home:
            code, out = self.run_command(home, [b"\r", b"\x1b[13;2u", b"\r"])
            self.assertEqual(code, 0, out)
            self.assertIn("Kitty protocol query: supported.", out)
            self.assertIn("Result: PASS.", out)
            self.assertIn("\x1b[>1u", out)
            self.assertIn("\x1b[<u", out)
            self.assertIn("\x1b[>4;0m", out)

            code, out = self.run_command(home, [b"\r", b"\r", b"\r"])
            self.assertEqual(code, 1, out)
            self.assertIn("Last run: PASS. This run: FAIL.", out)

            code, out = self.run_command(home, [b"\r", b"\x1b[99;5u"])
            self.assertEqual(code, 130, out)
            self.assertIn("Stopped. Terminal restored.", out)
            self.assertIn("\x1b[<u", out)


if __name__ == "__main__":
    unittest.main()
