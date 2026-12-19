"""Terminal controls for a single playback attempt and opt-in autoplay."""

import os
import select
import sys
import termios
import tty
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from math import ceil
from time import monotonic

from . import settings


@contextmanager
def _keyboard():
    # Headless --doctor and --check-playback can still import the bridge without curses.
    from . import terminal

    if not terminal.interactive():
        yield None
        return
    fd = sys.stdin.fileno()
    original = termios.tcgetattr(fd)
    try:
        # Keep ISIG enabled so Ctrl-C still interrupts the whole CLI.
        tty.setcbreak(fd, termios.TCSANOW)
        yield fd
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, original)


def _key(fd, wait=0):
    if select.select([fd] if fd is not None else [], [], [], wait)[0]:
        key = os.read(fd, 1)
        if not key:
            raise EOFError
        # A lone Esc cancels. Arrow keys and function keys start with the same
        # byte; consume their CSI/SS3 sequence without stealing the next key.
        if key == b"\x1b" and select.select([fd], [], [], 0.05)[0]:
            if os.read(fd, 1) in (b"[", b"O"):
                for _ in range(32):
                    if not select.select([fd], [], [], 0.05)[0]:
                        break
                    if b"@" <= os.read(fd, 1) <= b"~":
                        break
            return None
        return key.lower()


def countdown(action: str, seconds=10) -> bool:
    from . import terminal

    deadline = monotonic() + seconds
    with _keyboard() as fd:
        while (remaining := deadline - monotonic()) > 0:
            terminal.redraw()
            print(
                f"{terminal.clean(action)} in {ceil(remaining)}s · Enter now · Esc cancel",
                flush=True,
            )
            key = _key(fd, min(1, remaining))
            if key == b"\x1b":
                return False
            if key in (b"\r", b"\n"):
                return True
    return True


class Cancelled(Exception):
    def __init__(self, retry: bool = False):
        super().__init__("Restart playback" if retry else "Playback cancelled")
        self.retry = retry


class Startup:
    def __init__(self, keyboard):
        self.began = monotonic()
        self.timeout = settings.current.timeout
        self.keyboard = keyboard
        self.fd = keyboard.enter_context(_keyboard())
        self.last = None
        self.eof = False
        self.playing = False
        self.sent = 0
        self.buffer_ms = None
        self.sample = None

    def wait_for_player(self):
        phase = "Waiting for first frame" if self.sent else "Waiting for first bytes"
        self.tick(phase, self.sample() if self.sample else None)
        if monotonic() - self.began >= self.timeout:
            raise TimeoutError(f"No playback after {self.timeout}s")

    def ready(self):
        self.playing = True
        self.keyboard.close()
        self.tick("Playing · use mpv controls")

    def tick(self, phase, status=None):
        if not self.playing and self.fd is not None:
            key = _key(self.fd)
            if key in (b"\x1b", b"s", b"r"):
                raise Cancelled(retry=key == b"r")
        elapsed = int(monotonic() - self.began)
        line = phase if self.playing else f"{phase} · {elapsed}s / {self.timeout}s"
        if status is not None:
            line += f" · {status.num_peers} peers · {status.download_payload_rate / 1024:.1f} KiB/s"
        if self.sent:
            line += f" · {self.sent:,} B sent"
        if self.buffer_ms is not None:
            line += f" · {self.buffer_ms / 1000:.2f}s buffered"
        if self.fd is None:
            if self.last != phase:
                print(line, flush=True)
                self.last = phase
        elif line != self.last:
            from . import terminal

            terminal.redraw()
            controls = (
                "" if self.playing else "\nEsc/S sources · R restart · Ctrl+C quit"
            )
            print(line + controls, flush=True)
            self.last = line


current: ContextVar[Startup | None] = ContextVar("startup", default=None)
_natural = ContextVar("natural_end", default=False)


@contextmanager
def attempt():
    _natural.set(False)
    with ExitStack() as keyboard:
        progress = Startup(keyboard)
        token = current.set(progress)
        try:
            yield progress
        finally:
            current.reset(token)
    # Commit the end reason only after the bridge, swarm and history succeeded.
    _natural.set(progress.eof)


def natural_end() -> bool:
    return _natural.get()
