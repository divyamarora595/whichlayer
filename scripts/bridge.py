"""Run a command on a new pty and connect it to stdin and stdout."""

import fcntl
import os
import pty
import select
import struct
import sys
import termios

pid, fd = pty.fork()
if pid == 0:
    os.execvp(sys.argv[1], sys.argv[1:])
fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 34, 92, 0, 0))
while True:
    for ready in select.select([0, fd], [], [])[0]:
        try:
            data = os.read(ready, 4096)
        except OSError:
            data = b""
        if not data:
            raise SystemExit(0)
        os.write(fd if ready == 0 else 1, data)
