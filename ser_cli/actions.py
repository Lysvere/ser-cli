"""Explicit user actions on local data. No background deletion or network work."""

import os
import re
from pathlib import Path

from . import catalog, diagnostics, history, settings, terminal
from .layout import Row, wrap
from .terminal import pick


def confirm(question):
    return pick("Confirm", ["Cancel", "Confirm"], warning=question) == "Confirm"


def logs():
    return sorted(
        (
            p
            for p in diagnostics.state_dir().glob("ser-cli-*.log")
            if diagnostics._NAME.fullmatch(p.name)
            and not p.is_symlink()
            and p.is_file()
        ),
        reverse=True,
    )


def log_lines(path):
    if path not in logs():
        return []
    # Read only the tail, never follow a link substituted after listing.
    with open(
        path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW)
    ) as stream:
        stream.seek(max(0, os.fstat(stream.fileno()).st_size - 65536))
        data = stream.read(65536).decode(errors="replace")
    return [diagnostics.redact(line) for line in data.splitlines()[-200:]]


def info(title, lines):
    width = (
        max(12, min(86, os.get_terminal_size().columns - 6))
        if terminal.interactive()
        else 72
    )
    chunks = [part for line in lines for part in wrap(line, width)]
    pick(
        title,
        chunks or ["No information available"],
        lambda text: Row(text, action="Back"),
    )


def diagnostics_screen():
    files = logs()
    if not files:
        return info("Diagnostics", ["No session logs available"])
    path = pick(
        "Diagnostics / Recent sessions", files, lambda p: Row(p.name, action="View")
    )
    if path:
        info("Diagnostics / Latest events first", reversed(log_lines(path)))


def manage_searches(db):
    clear = "Clear all recent searches"
    while True:
        rows = history.searches(db, settings.current.search_limit)
        if not rows:
            return info("Recent searches", ["No saved searches"])
        index = pick(
            "Recent searches",
            range(len(rows) + 1),
            lambda i, rows=rows: Row(
                rows[i] if i < len(rows) else clear, action="Delete"
            ),
        )
        if index is None:
            return
        if index == len(rows):
            if confirm("Delete all saved searches?"):
                history.trim_searches(db, 0)
                terminal.forget()
                return
        elif confirm("Delete search: " + rows[index] + "?"):
            history.delete_search(db, rows[index])
            terminal.forget()


def clear_stream_cache():
    root = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "ser-cli"
    if root.is_symlink():
        raise OSError("Refusing to clear a linked cache")
    (root / "dht.bin").unlink(missing_ok=True)
    metadata = root / "metadata"
    if not metadata.is_symlink():
        for path in metadata.glob("*.info"):
            if re.fullmatch(r"[0-9a-fA-F]{40}\.info", path.name):
                path.unlink(missing_ok=True)


def manage(db, *, group=None):
    options = [
        "Recent searches",
        "Diagnostic logs",
        "Clear catalog cache",
        "Clear streaming metadata",
        "Clear watch history",
    ]
    title, choices = {
        None: ("Manage data", options),
        "cache": ("Manage cache", options[2:4]),
        "history": ("Manage watch history", options[4:]),
    }[group]
    message = "Watchlist and saved settings are kept."
    while True:
        with terminal.remember(group or "storage"):
            action = pick(title, choices, warning=message)
        if action is None:
            return
        if action == options[0]:
            manage_searches(db)
        elif action == options[1]:
            diagnostics_screen()
        elif confirm(action + "?"):
            if action == options[2]:
                catalog.clear()
            elif action == options[3]:
                clear_stream_cache()
            else:
                history.clear_history(db)
                terminal.forget()
            message = action + " · Done"
