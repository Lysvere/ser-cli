from ser_cli import diagnostics as diag
from ser_cli.history import position, record

from .bridge import serve
from .mpv import playback_title, player
from .swarm import open_swarm


def play(db, show, s, e, release, *, episode=None):
    selected = diag.monotonic()
    start = position(db, show["id"], s, e)
    diag.event("playback.resume", resumed=bool(start))
    print("Waiting for peers and metadata (60s max); Ctrl-C to stop.", flush=True)
    with open_swarm(release, s, e) as media:
        with serve(*media) as url:
            pos, done = player(
                url, start, title=playback_title(show, s, e, episode), selected=selected
            )
    if done or pos > 0:
        record(db, show, s, e, pos, done)
    return done
