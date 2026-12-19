"""Local diagnostics. Only pass controlled labels and numeric fields to event()."""

import fcntl
import logging
import os
import re
from contextlib import ExitStack, suppress
from datetime import datetime
from pathlib import Path
from time import monotonic

LIMIT = 2 * 1024 * 1024
KEEP = 10
_NAME = re.compile(r"ser-cli-\d{8}-\d{6}-\d{6}-\d+\.log")
_PRIVATE = re.compile(
    r"(?i)(?:https?://|magnet:\?)\S+|[a-z0-9_-]{32,}|"
    r"(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?|"
    r"\[?(?:[a-f0-9]{0,4}:){2,}[a-f0-9:.]*(?:%\w+)?\]?(?::\d+)?"
)


def redact(text):
    return _PRIVATE.sub("<redacted>", text)


def state_dir():
    return Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "ser-cli"


def elapsed(start):
    return round((monotonic() - start) * 1000)


def prune(root):
    # Active writers hold an exclusive lock for the lifetime of each file.
    count = 0
    for path in sorted(root.glob("ser-cli-*.log"), reverse=True):
        if not _NAME.fullmatch(path.name) or path.is_symlink() or not path.is_file():
            continue
        with suppress(OSError), path.open("rb") as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            count += 1
            if count > KEEP:
                path.unlink()


class SessionLog(logging.Handler):
    stream = None

    def rotate(self):
        self.finish()
        root = state_dir()
        root.mkdir(parents=True, mode=0o700, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        path = root / f"ser-cli-{stamp}-{os.getpid()}.log"
        with suppress(OSError):
            prune(root)
        with ExitStack() as cleanup:
            stream = cleanup.enter_context(
                open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600))
            )
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.stream = stream
            cleanup.pop_all()  # The session owns the locked file until finish().

    def finish(self):
        stream, self.stream = self.stream, None
        if stream:
            with suppress(OSError):
                stream.close()

    def emit(self, record):
        if self.stream is None:
            return
        try:
            data = (self.format(record) + "\n").encode()
            if self.stream.tell() + len(data) > LIMIT:
                self.rotate()
            self.stream.write(data)
            self.stream.flush()
        except (OSError, RuntimeError, ValueError):
            self.finish()


_handler = SessionLog()
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
_log = logging.getLogger(__name__)
_log.setLevel(logging.INFO)
_log.propagate = False
_log.addHandler(_handler)


def start():
    try:
        _handler.rotate()
    except (OSError, RuntimeError, ValueError):
        _handler.finish()


def finish():
    _handler.finish()
    with suppress(OSError, RuntimeError, ValueError):
        prune(state_dir())


def hint():
    stream = _handler.stream
    return f" · Log: {stream.name}" if stream else ""


def event(name, *, error=None, **fields):
    if not _handler.stream:
        return
    if error is not None:
        fields["error"] = type(error).__name__
        if isinstance(getattr(error, "code", None), int):
            fields["status"] = error.code
    level = (
        logging.WARNING if error is not None or fields.get("failed") else logging.INFO
    )
    _log.log(level, "%s %s", name, " ".join(f"{k}={v}" for k, v in fields.items()))
