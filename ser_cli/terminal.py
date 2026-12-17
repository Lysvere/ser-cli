import curses
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass

from .layout import Row, printable
from .menu import menu


def interactive():
    return sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM") != "dumb"


def redraw():
    if interactive():
        print("\033[2J\033[Hser-cli", flush=True)


@contextmanager
def fullscreen():
    if not interactive():
        yield
        return
    try:
        print("\033[?1049h", end="", flush=True)
        redraw()
        yield
    finally:
        print("\033[0m\033[?25h\033[?1049l", end="", flush=True)


def clean(value):
    return printable(value)[:240]


def _run(title, labels, initial, warning="", searches=()):
    try:
        return curses.wrapper(menu, title, labels, initial, warning, searches)
    except curses.error as exc:
        raise RuntimeError(f"Terminal unavailable: {exc}") from exc
    finally:
        # endwin leaves the alternate screen; keep playback logs off the shell.
        if interactive():
            print("\033[?1049h", end="", flush=True)
            redraw()


def prompt(searches=()):
    return _run("Search", None, 0, searches=searches)


@dataclass(frozen=True)
class Shortcut:
    item: object


def pick(title, rows, label=str, *, initial=0, warning=""):
    if not rows:
        return None
    labels = [x if isinstance(x, Row) else Row(str(x)) for x in map(label, rows)]
    index = _run(title, labels, initial, warning)
    if isinstance(index, tuple):
        return Shortcut(rows[index[0]])
    return rows[index] if index is not None else None
