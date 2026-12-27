"""Non-interactive setup checks. Never print paths, URLs or raw errors."""

import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit

from . import diagnostics, settings


def _terminal():
    import curses

    from .terminal import interactive

    if not interactive():
        return "WARN", "use a UTF-8 terminal with TERM set (not a pipe)"
    curses.setupterm()
    return "OK", "interactive, terminfo available"


def _mpv():
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        env["LD_LIBRARY_PATH"] = env.get("LD_LIBRARY_PATH_ORIG", "")
    subprocess.run(
        ["mpv", "--no-config", "--load-scripts=no", "--version"],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=4,
    )
    return "OK", "executable works; try --check-playback for a silent sample"


def _libtorrent():
    import libtorrent as lt

    lt.default_settings()
    return "OK", "bindings loaded (no session started)"


def _settings():
    path = settings.config_path(os.environ)
    if path.exists() and not path.is_file():
        raise ValueError
    saved = settings.load_saved()
    return (
        "OK",
        f"{len(saved.providers)} saved providers, {len(saved.trackers)} trackers",
    )


def _overrides():
    active = []
    for name in (
        "SER_CLI_PROVIDERS",
        "SER_CLI_TCP_ONLY",
        "SER_CLI_MPV_CLEAN",
        "SER_CLI_MPV_FULLSCREEN",
    ):
        if name in os.environ:
            try:
                if settings.overrides({name: os.environ[name]}):
                    active.append(name)
            except ValueError:
                return "FAIL", f"correct or unset {name}"
    return "OK", ", ".join(active) or "none"


def _writable_parent(path):
    # Never create directories or probe files during a diagnosis.
    for directory in (path, *path.parents):
        if directory.exists() or directory.is_symlink():
            if directory.is_dir() and os.access(directory, os.W_OK | os.X_OK):
                return directory
            break
    raise PermissionError


def _database():
    root = diagnostics.state_dir()
    _writable_parent(root)
    path = root / "history.db"
    if not path.exists() and not path.is_symlink():
        return "OK", "first run; state directory accessible"
    if not path.is_file() or not os.access(path, os.R_OK | os.W_OK):
        raise PermissionError
    if any(path.with_name(path.name + ext).exists() for ext in ("-wal", "-journal")):
        return "WARN", "journal present; close ser-cli and retry"
    # Even mode=ro alone can create SQLite WAL sidecars.
    uri = path.absolute().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
            raise sqlite3.DatabaseError
    return "OK", "history.db passed read-only SQLite quick_check"


def _cache():
    root = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "ser-cli"
    free = shutil.disk_usage(_writable_parent(root)).free // (1024 * 1024)
    if not free:
        return "FAIL", "free disk space for temporary media"
    return "OK", f"{free} MiB free · allow room for the selected media file"


def _http():
    from .playback import bridge

    data = b"test"
    with bridge.serve(len(data), lambda a, b: [data[a : b + 1]], Event()) as url:
        target = urlsplit(url)
        with closing(HTTPConnection("127.0.0.1", target.port, timeout=3)) as client:
            client.request("GET", target.path, headers={"Range": "bytes=1-2"})
            with client.getresponse() as response:
                if response.status != 206 or response.read(3) != b"es":
                    raise ValueError
    return "OK", "loopback range request passed"


def _tvmaze():
    import json
    from http.client import HTTPSConnection

    # No redirects, proxy credentials, titles or user-supplied arguments.
    with closing(HTTPSConnection("api.tvmaze.com", timeout=4)) as client:
        client.request("GET", "/shows/1", headers={"User-Agent": "ser-cli/0.1"})
        with client.getresponse() as response:
            if (
                response.status != 200
                or json.loads(response.read(65536)).get("id") != 1
            ):
                raise ValueError
    return "OK", "public API reachable"


def run(*, offline=False):
    failed = False

    def report(status, label, detail):
        nonlocal failed
        print(f"{status} {label}: {detail}")
        failed |= status == "FAIL"

    def check(label, probe, remedy):
        try:
            status, detail = probe()
        except Exception:  # noqa: BLE001 - one failing optional probe must not expose private details
            # Exceptions can contain credentials and private paths. Keep checking.
            status, detail = "FAIL", remedy
        report(status, label, detail)

    if sys.version_info < (3, 11):  # noqa: UP036 - diagnose older source interpreters
        report("FAIL", "Python", "install Python 3.11 or newer")
    else:
        report("OK", "Python", sys.version.split()[0])
    check("terminal", _terminal, "install curses and terminfo; verify TERM")
    check("mpv", _mpv, "install mpv and verify it is on PATH")
    check(
        "libtorrent",
        _libtorrent,
        "install Python libtorrent bindings or reinstall the standalone build",
    )
    check("settings", _settings, "check config.toml permissions, syntax and values")
    check("overrides", _overrides, "unset invalid SER_CLI_ overrides")
    check(
        "database",
        _database,
        "back up history.db; check state permissions and SQLite integrity",
    )
    check("cache", _cache, "check XDG_CACHE_HOME permissions and disk space")
    check("local HTTP", _http, "allow loopback TCP connections and ephemeral ports")
    if offline:
        report("SKIP", "TVmaze", "offline mode")
    else:
        check("TVmaze", _tvmaze, "check DNS, HTTPS and system certificates, then retry")
    return int(failed)
