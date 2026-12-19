import curses
import os
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from .layout import Row, printable
from .menu import MenuState, menu

_session = ContextVar("navigation", default=None)
_current = ContextVar("current_menu", default=None)


@contextmanager
def session():
    token = _session.set({})
    try:
        yield
    finally:
        _session.reset(token)


@contextmanager
def remember(key):
    """Remember only explicitly named lists; never reuse a confirmation choice."""
    states = _session.get()
    if states is None:
        states = {}
    if len(states) >= 128 and key not in states:
        states.pop(next(iter(states)))
    state = states.setdefault(key, MenuState())
    token = _current.set(state)
    try:
        yield state
    finally:
        _current.reset(token)


def preferences_changed(previous, current):
    states = _session.get()
    if not states:
        return
    for key, state in list(states.items()):
        if not isinstance(key, tuple):
            continue
        if key[0] == "sources" and previous.sort != current.sort:
            state.sort = None
        if key[0] == "results" and current.search_limit < previous.search_limit:
            del states[key]


def forget():
    states = _session.get()
    if states is not None:
        states.clear()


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
        return curses.wrapper(
            menu, title, labels, initial, warning, searches, _current.get()
        )
    except curses.error as exc:
        raise RuntimeError(f"Terminal unavailable: {exc}") from exc
    finally:
        # endwin leaves the alternate screen; keep playback logs off the shell.
        if interactive():
            print("\033[?1049h", end="", flush=True)
            redraw()


def prompt(searches=(), *, title="Search"):
    return _run(title, None, 0, searches=searches)


@dataclass(frozen=True)
class Shortcut:
    item: object
    key: str = ""


def pick(title, rows, label=str, *, initial=0, warning=""):
    if not rows:
        return None
    labels = [x if isinstance(x, Row) else Row(str(x)) for x in map(label, rows)]
    index = _run(title, labels, initial, warning)
    if isinstance(index, tuple):
        return Shortcut(rows[index[0]], *index[1:])
    return rows[index] if index is not None else None
