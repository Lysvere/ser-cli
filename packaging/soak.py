#!/usr/bin/python3 -B
"""Linux-only, offline soak of real torrent reads, HTTP, mpv and history."""

import argparse
import os
import signal
import subprocess
import sys
import tempfile
from contextlib import closing, redirect_stdout
from hashlib import sha1
from io import StringIO
from pathlib import Path
from time import monotonic

import libtorrent as lt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ser_cli import history, transport_ui
from ser_cli.playback import bridge, cache, mpv, swarm
from ser_cli.sources import Release

HEADLESS = [
    "--no-config",
    "--load-scripts=no",
    "--vo=null",
    "--ao=null",
    "--force-window=no",
]
SHOW = {"id": 1, "name": "Soak"}


def fixture(home):
    clip = home / "Soak.S01E01.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=size=320x180:rate=24",
            "-t",
            "1",
            "-c:v",
            "mpeg4",
            "-threads",
            "1",
            str(clip),
        ],
        check=True,
        timeout=10,
    )
    media = clip.read_bytes()
    width = 16384
    hashes = b"".join(
        sha1(media[i : i + width]).digest() for i in range(0, len(media), width)
    )
    info = lt.bencode(
        {
            b"name": clip.name.encode(),
            b"piece length": width,
            b"pieces": hashes,
            b"length": len(media),
        }
    )
    key = sha1(info).hexdigest()
    cache.metadata(key, info)
    return Release("local", clip.name, key, 0, len(media), 180, "episode"), media


class LocalSession:
    """Supply only our generated data, never a magnet lookup or public session."""

    def __init__(self, release, media):
        self.release = release
        self.media = media
        self.session = lt.session(
            {
                "listen_interfaces": "127.0.0.1:0",
                "dht_bootstrap_nodes": "",
                "enable_dht": False,
                "enable_lsd": False,
                "enable_upnp": False,
                "enable_natpmp": False,
                "enable_outgoing_tcp": False,
                "enable_outgoing_utp": False,
            }
        )

    def __getattr__(self, key):
        return getattr(self.session, key)

    def add_torrent(self, params):
        info = cache.metadata(self.release.key)
        if info is None or params.trackers:
            raise RuntimeError("expected cached local metadata and no trackers")
        params.ti = info
        (Path(params.save_path) / self.release.title).write_bytes(self.media)
        params.flags |= lt.torrent_flags.seed_mode
        return self.session.add_torrent(params)


def play(release, media, cancel):
    session = LocalSession(release, media)
    reader, writer = os.pipe()
    try:
        # A pipe supplies Esc only after mpv has requested media. Don't read stdin.
        with (
            redirect_stdout(StringIO()),
            transport_ui.attempt() as progress,
            swarm.open_swarm(release, 1, 1, make=lambda: session, timeout=5) as source,
        ):
            size, stream, stop = source

            def stalled(first, last):
                os.write(writer, b"\x1b")
                stop.wait(5)
                return ()

            if cancel:
                progress.fd = reader
            with bridge.serve(size, stalled if cancel else stream, stop) as url:
                position, done = mpv.player(url, 0, HEADLESS)
            if cancel or not done:
                raise RuntimeError("unexpected playback result")
    except transport_ui.Cancelled as exc:
        if not cancel or exc.retry:
            raise
    finally:
        os.close(reader)
        os.close(writer)
    if not stop.is_set() or session.get_torrents():
        raise RuntimeError("stream or torrent still active")
    if not cancel:
        if not transport_ui.natural_end():
            raise RuntimeError("expected natural EOF")
        with closing(history.open_database()) as db:
            history.record(db, SHOW, 1, 1, position, done)


def sample():
    with closing(history.open_database()) as db:
        if db.execute("PRAGMA quick_check").fetchone() != (
            "ok",
        ) or history.season_progress(db, 1, 1) != {1: 1}:
            raise RuntimeError("history did not survive reopening")
    root = cache.root()
    if {p.name for p in root.iterdir()} != {"metadata"}:
        raise RuntimeError("temporary media not cleaned up")
    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    # ru_maxrss can include a large inherited pre-exec peak, masking growth.
    resident_pages = int(Path("/proc/self/statm").read_text().split()[1])
    rss = resident_pages * os.sysconf("SC_PAGE_SIZE") // 1024
    fds = len(list(Path("/proc/self/fd").iterdir()))
    children = len(Path(f"/proc/self/task/{os.getpid()}/children").read_text().split())
    return rss, fds, children, size


def timeout(*_):
    raise TimeoutError("cycle exceeded 30 seconds")


def run(home, seconds):
    # Isolate XDG, mpv, libtorrent and temporary files from the user's session.
    path = os.environ.get("PATH", os.defpath)
    os.environ.clear()
    os.environ.update(PATH=path, HOME=str(home), LANG="C.UTF-8", TMPDIR=str(home))
    tempfile.tempdir = str(home)
    os.chdir(home)
    release, media = fixture(home)
    signal.signal(signal.SIGALRM, timeout)
    start = report = monotonic()
    count = 0
    while monotonic() - start < seconds:
        signal.alarm(30)
        try:
            play(release, media, cancel=True)
            play(release, media, cancel=False)
            rss, fds, children, size = sample()
        finally:
            signal.alarm(0)
        if count == 0:
            initial_rss, initial_fds = rss, fds
        count += 1
        now = monotonic()
        stats = (
            f"elapsed={now - start:.1f}s completed={count} cancelled={count} "
            f"sqlite=ok rss_kib={rss} fds={fds} children={children} cache_bytes={size}"
        )
        if (
            children
            or rss > initial_rss + 65536
            or fds > initial_fds + 4
            or size > cache.LIMIT
        ):
            raise RuntimeError("resource bound exceeded: " + stats)
        if now >= report:
            print(stats, flush=True)
            report = now + 60
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 86400:
        parser.error("--seconds must be between 1 and 86400")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    with tempfile.TemporaryDirectory(prefix="ser-soak-") as tmp:
        stats = run(Path(tmp).resolve(), args.seconds)
    print("PASS", stats)


if __name__ == "__main__":
    main()
