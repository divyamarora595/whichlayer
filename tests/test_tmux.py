"""Real tmux: a client on a pty receives CSI 13;2 u, the pane records what it gets."""

import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from whichlayer import core

# Runs inside the pane: optionally ask for extended keys, then record one key.
PANE = """
import os, select, sys, tty
tty.setraw(0)
if sys.argv[2] == "request":
    os.write(1, b"\\x1b[>4;2m")
open(sys.argv[1] + ".ready", "w").close()
data = b""
while select.select([0], [], [], 0.5 if data else 10)[0]:
    data += os.read(0, 64)
with open(sys.argv[1] + ".tmp", "wb") as out:
    out.write(data)
os.replace(sys.argv[1] + ".tmp", sys.argv[1])
"""


@unittest.skipUnless(
    sys.platform in ("linux", "darwin") and shutil.which("tmux"), "needs tmux"
)
class RealTmux(unittest.TestCase):
    def pane_receives(self, config, request):
        import pty

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "pane.py").write_text(PANE)
            (root / "tmux.conf").write_text(config)
            out = root / "got"
            env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
            env["TERM"] = "xterm-256color"
            tmux = ["tmux", "-S", str(root / "sock"), "-f", str(root / "tmux.conf")]
            command = f"{sys.executable} {root / 'pane.py'} {out} {request}; sleep 30"
            subprocess.run([*tmux, "new-session", "-d", command], env=env, check=True)
            master, slave = pty.openpty()
            client = subprocess.Popen(
                [*tmux, "attach"],
                stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True,
            )
            try:
                self.drain(master, Path(f"{out}.ready"))
                # Let tmux finish its start-up queries to the "terminal".
                self.drain(master, None, 1.0)
                os.write(master, b"\x1b[13;2u")
                self.drain(master, out)
                return out.read_bytes()
            finally:
                subprocess.run([*tmux, "kill-server"], env=env, check=False)
                client.wait(timeout=10)
                os.close(master)
                os.close(slave)

    def drain(self, master, path, seconds=10.0):
        """Keep the client's output flowing until `path` exists or time is up."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if path and path.exists():
                return
            if select.select([master], [], [], 0.05)[0]:
                os.read(master, 4096)
        if path:
            self.fail(f"{path.name} never appeared")

    def test_extended_keys_off(self):
        got = self.pane_receives("set -s extended-keys off\n", "request")
        self.assertEqual(got, b"\r")

    def test_extended_keys_on(self):
        config = (
            "set -s extended-keys on\n"
            "set -as terminal-features 'xterm*:extkeys'\n"
        )
        got = self.pane_receives(config, "request")
        # tmux 3.5 added extended-keys-format and made the xterm form the default.
        version = subprocess.run(["tmux", "-V"], capture_output=True, text=True).stdout
        xterm = core.tmux_version(version) >= (3, 5)
        self.assertEqual(got, b"\x1b[27;2;13~" if xterm else b"\x1b[13;2u")
        self.assertEqual(core.classify("shift+enter", got), "kept")


if __name__ == "__main__":
    unittest.main()
