"""The terminal must come back after an interrupt, a timeout or an error."""

import os
import select
import signal
import sys
import time
import unittest

if sys.platform in ("linux", "darwin"):
    import pty
    import termios

    from whichlayer import term


def read_until(fd, wanted, timeout=10.0):
    data = b""
    end = time.monotonic() + timeout
    while wanted not in data:
        left = end - time.monotonic()
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            raise AssertionError(f"never saw {wanted!r}, got {data!r}")
        data += os.read(fd, 1024)
    return data


def settings(fd):
    """Terminal settings, without PENDIN: macOS sets that status bit by itself."""
    attrs = termios.tcgetattr(fd)
    attrs[3] &= ~getattr(termios, "PENDIN", 0)
    return attrs


@unittest.skipUnless(sys.platform in ("linux", "darwin"), "needs a POSIX pty")
class Restore(unittest.TestCase):
    def interrupted(self, mode, number):
        """Run a capture in a child on its own pty, then signal it."""
        pid, fd = pty.fork()
        if pid == 0:
            before = settings(0)
            try:
                with term.raw_terminal(0):
                    with term.keyboard_mode(0, mode):
                        os.write(1, b"ready")
                        term.read_key(0, 10.0)
            except BaseException:
                pass
            after = settings(0)
            os.write(1, b"restored" if after == before else f"broken {before} {after} end".encode())
            # Stay alive until the parent has read everything.
            time.sleep(0.5)
            os._exit(0)
        try:
            read_until(fd, b"ready")
            # Interrupt while it waits for the key, not on the way there.
            time.sleep(0.2)
            os.kill(pid, number)
            return read_until(fd, b"restored")
        finally:
            os.close(fd)
            os.waitpid(pid, 0)

    def test_signals(self):
        for mode in ("kitty", "modifyOtherKeys"):
            for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                with self.subTest(mode=mode, signal=number):
                    out = self.interrupted(mode, number)
                    self.assertIn(term.SEQUENCES[mode][1], out)

    def test_timeout_and_error(self):
        master, slave = pty.openpty()
        try:
            before = settings(slave)
            with term.raw_terminal(slave):
                self.assertEqual(term.capture(slave, "kitty", 0.1), b"")
            read_until(master, b"\x1b[<u")
            with self.assertRaises(RuntimeError):
                with term.raw_terminal(slave), term.keyboard_mode(slave, "modifyOtherKeys"):
                    raise RuntimeError("boom")
            read_until(master, b"\x1b[>4;0m")
            self.assertEqual(settings(slave), before)
        finally:
            os.close(master)
            os.close(slave)


if __name__ == "__main__":
    unittest.main()
