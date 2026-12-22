"""Terminal controls for a single playback attempt and opt-in autoplay."""

import os
import select
import shutil
import sys
import termios
import tty
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from itertools import zip_longest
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
        # Only CSI/SS3 prefixes suppress cancellation. A second Esc still cancels.
        if key == b"\x1b" and select.select([fd], [], [], 0.05)[0]:
            if os.read(fd, 1) not in (b"[", b"O"):
                return key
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


def _size(value):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024


def _clock(ms):
    minutes, seconds = divmod(ms // 1000, 60)
    return f"{minutes // 60:02}:{minutes % 60:02}:{seconds:02}"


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
        self.title = ""
        self.marks = {}
        self.position = self.duration = 0
        self.paused = False
        self.dimensions = None

    def mark(self, label):
        self.marks.setdefault(label, monotonic() - self.began)

    def update(self, position, duration, paused, buffer_ms):
        self.position, self.duration, self.paused = position, duration, paused
        self.buffer_ms = buffer_ms if buffer_ms >= 0 else None
        self.tick(
            "Ⅱ Paused" if paused else "▶ Playing",
            self.sample() if self.sample else None,
        )

    def dashboard(self, phase, status, columns, height):
        from .layout import clip, printable

        elapsed = monotonic() - self.began
        width = max(1, min(columns - 1, 54))
        rule = "─" * width
        title = "▶ ser-cli / " + printable(self.title)
        footer = (
            "Use mpv controls"
            if self.playing
            else "Esc Cancel   R Retry   S Other sources"
        )
        peers = speed = "—"
        if status is not None:
            peers = f"{status.num_peers} peers"
            known = getattr(status, "list_peers", None)
            if isinstance(known, int) and known > 0:
                peers += f" / {known}"
            speed = _size(status.download_payload_rate) + "/s"
        stats = f"  {peers:<21} Speed   {speed}"
        sent = _size(self.sent) + " sent"
        cache = (
            f"{self.buffer_ms / 1000:.2f}s buffered"
            if self.buffer_ms is not None
            else ""
        )
        n = max(4, min(32, width - 10))
        if self.playing and self.duration:
            fraction = min(1, self.position / self.duration)
            filled = int(n * fraction)
            bar = "█" * filled + "░" * (n - filled) + f"  {int(fraction * 100)}%"
        else:
            at = int(elapsed * 6) % (n - 2)
            bar = "░" * at + "███" + "░" * (n - at - 3)
        if self.playing:
            timing = (
                _clock(self.position)
                + " / "
                + (_clock(self.duration) if self.duration else "--:--:--")
            )
        else:
            timing = f"Elapsed {elapsed:.1f}s / {self.timeout}s"
            phase = "◐ " + phase
        if width < 42 or height < 17:
            lines = [title, phase, timing, "  " + bar, footer, stats, cache, sent]
        else:
            steps = ["  ✓ Release selected"] + [
                f"  ✓ {label:<29}{seconds:6.1f}s"
                for label, seconds in self.marks.items()
            ]
            lines = [
                title,
                rule,
                "",
                *steps,
                "  " + phase,
                "",
                "  " + bar,
                "  " + timing,
                "",
                stats,
                f"  {cache:<21} {sent}",
                "",
                rule,
                footer,
            ]
        return [clip(line, width) for line in lines[:height]]

    def draw(self, phase, status):
        dimensions = shutil.get_terminal_size()
        lines = self.dashboard(phase, status, *dimensions)
        previous = self.last or []
        output = []
        if self.dimensions != dimensions:
            output.append("\033[2J")
            previous = []
            self.dimensions = dimensions
        for i, (old, new) in enumerate(zip_longest(previous, lines, fillvalue=""), 1):
            if old != new:
                output.append(f"\033[{i};1H{new}\033[K")
        if output:
            print("".join(output) + "\033[3;1H", end="", flush=True)
        self.last = lines

    def wait_for_player(self):
        phase = "Waiting for first frame" if self.sent else "Waiting for first bytes"
        self.tick(phase, self.sample() if self.sample else None)
        if monotonic() - self.began >= self.timeout:
            raise TimeoutError(f"No playback after {self.timeout}s")

    def ready(self):
        self.mark("Playback started")
        self.playing = True
        self.keyboard.close()
        if self.fd is None:
            self.tick("Playing · use mpv controls")
        else:
            self.update(
                0, 0, False, self.buffer_ms if self.buffer_ms is not None else -1
            )

    def tick(self, phase, status=None):
        if not self.playing and self.fd is not None:
            key = _key(self.fd)
            if key in (b"\x1b", b"s", b"r"):
                raise Cancelled(retry=key == b"r")
        if self.fd is not None:
            if status is not None and status.num_peers:
                self.mark("Connected to peers")
            self.draw(phase, status)
            return
        elapsed = int(monotonic() - self.began)
        line = phase if self.playing else f"{phase} · {elapsed}s / {self.timeout}s"
        if status is not None:
            line += f" · {status.num_peers} peers · {status.download_payload_rate / 1024:.1f} KiB/s"
        if self.sent:
            line += f" · {self.sent:,} B sent"
        if self.buffer_ms is not None:
            line += f" · {self.buffer_ms / 1000:.2f}s buffered"
        if self.last != phase:
            print(line, flush=True)
            self.last = phase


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
