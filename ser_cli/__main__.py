import argparse
import sqlite3
import sys
from contextlib import closing

from . import diagnostics as diag
from . import history, settings, ui
from .terminal import fullscreen


def main():
    parser = argparse.ArgumentParser(
        prog="ser-cli", description="Series search and P2P playback · TVmaze"
    )
    parser.add_argument("query", nargs="*")
    args = parser.parse_args()
    start = diag.monotonic()
    diag.start()
    status = 1
    try:
        try:
            settings.current = settings.load()
        except ValueError as exc:
            print(ui.failure(exc), file=sys.stderr)
            return 1
        diag.event("startup.settings", ms=diag.elapsed(start))
        opened = diag.monotonic()
        with closing(history.open_database()) as db, fullscreen():
            diag.event(
                "startup.ready",
                history_ms=diag.elapsed(opened),
                total_ms=diag.elapsed(start),
            )
            ui.home(db, " ".join(args.query).strip())
    except (KeyboardInterrupt, EOFError):
        status = 130
        return status
    except (RuntimeError, sqlite3.Error, OSError) as exc:
        print(ui.failure(exc), file=sys.stderr)
        return 1
    else:
        status = 0
    finally:
        diag.event("ui.shutdown", status=status, failed=status == 1)
        diag.finish()
    return status


if __name__ == "__main__":
    raise SystemExit(main())
