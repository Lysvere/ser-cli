from ser_cli import diagnostics as diag
from ser_cli import transport_ui
from ser_cli.history import position, record

from .bridge import serve
from .mpv import playback_title, player


def require_player():
    from shutil import which

    if not which("mpv"):
        raise RuntimeError("Install mpv with your package manager to play episodes.")
    try:
        from . import swarm
    except (ImportError, OSError) as exc:
        raise RuntimeError(
            "Install libtorrent Python bindings for /usr/bin/python3 or reinstall the standalone executable."
        ) from exc
    return swarm


@transport_ui.attempt()
def play(db, show, s, e, release, *, episode=None):
    progress = transport_ui.current.get()
    progress.title = f"{show['name']} / S{s:02d}E{e:02d}"
    selected = diag.monotonic()
    start = position(db, show["id"], s, e)
    diag.event("playback.resume", resumed=bool(start))
    from .swarm import open_swarm

    with open_swarm(release, s, e) as media, serve(*media) as url:
        pos, done = player(
            url, start, title=playback_title(show, s, e, episode), selected=selected
        )
    if done or pos > 0:
        record(db, show, s, e, pos, done)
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
