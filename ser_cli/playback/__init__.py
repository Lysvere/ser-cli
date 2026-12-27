from ser_cli import diagnostics as diag
from ser_cli import history, movies, transport_ui

from .bridge import serve
from .mpv import ResumeUnavailable as ResumeUnavailable
from .mpv import playback_title, player


def require_player():
    from shutil import which

    if not which("mpv"):
        raise RuntimeError("Install mpv with your package manager for playback.")
    try:
        from . import swarm
    except (ImportError, OSError) as exc:
        raise RuntimeError(
            "Install libtorrent Python bindings for /usr/bin/python3 or reinstall the standalone executable."
        ) from exc
    return swarm


@transport_ui.attempt()
def play(db, show, s, e, release, *, episode=None, restart=False):
    from .swarm import open_swarm

    progress = transport_ui.current.get()
    selected = diag.monotonic()
    movie = movies.is_movie(show)
    if movie:
        title = progress.title = movies.title(show)
        pos, watched = history.movie_status(db, show["id"])
        start = 0 if watched or restart else pos
        stream = open_swarm(release, s, e, movie=show)
    else:
        progress.title = f"{show['name']} / S{s:02d}E{e:02d}"
        title = playback_title(show, s, e, episode)
        start = history.position(db, show["id"], s, e)
        stream = open_swarm(release, s, e)
    diag.event("playback.resume", resumed=bool(start))
    with stream as media, serve(*media) as url:
        options = {"movie": True} if movie else {}
        pos, done = player(url, start, title=title, selected=selected, **options)
    if done or pos > 0:
        if movie:
            history.record_movie(db, show, pos, done)
        else:
            history.record(db, show, s, e, pos, done)
    return done


def check_player():
    import wave
    from pathlib import Path
    from tempfile import TemporaryDirectory

    require_player()
    with TemporaryDirectory() as tmp:
        sample = Path(tmp) / "sample.wav"
        with wave.open(str(sample), "wb") as stream:
            stream.setparams((1, 2, 8000, 0, "NONE", ""))
            stream.writeframes(bytes(16000))
        _, done = player(
            str(sample),
            0,
            [
                "--no-config",
                "--load-scripts=no",
                "--ao=null",
                "--vo=null",
                "--force-window=no",
            ],
        )
        if not done:
            raise RuntimeError("mpv did not report completion")
