import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import diagnostics as diag
from . import history, settings


def main():
    parser = argparse.ArgumentParser(
        prog="ser-cli",
        description="Series and movie search with P2P playback · TVmaze and Wikidata",
    )
    version = Path(__file__).with_name("VERSION").read_text().strip()
    parser.add_argument("--version", action="version", version=f"%(prog)s {version}")
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument(
        "--doctor",
        action="store_true",
        help="check local setup and TVmaze connectivity without changing saved data",
    )
    parser.add_argument(
        "--offline", action="store_true", help="skip TVmaze with --doctor"
    )
    checks.add_argument(
        "--check-playback",
        action="store_true",
        help="test libtorrent and mpv with a silent local sample",
    )
    checks.add_argument(
        "--movie",
        action="store_true",
        help="search for a movie by title, or open the movie prompt",
    )
    parser.add_argument(
        "query", nargs="*", help="title to search for (series by default)"
    )
    args = parser.parse_args()
    if args.doctor:
        from .doctor import run

        return run(offline=args.offline)
    if args.offline:
        parser.error("--offline requires --doctor")
    if args.check_playback:
        from .playback import check_player

        try:
            check_player()
        except (RuntimeError, OSError) as exc:
            print(exc, file=sys.stderr)
            return 1
        print("Playback OK")
        return 0
    from . import ui
    from .terminal import fullscreen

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
            ui.home(db, " ".join(args.query).strip(), movie=args.movie)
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
