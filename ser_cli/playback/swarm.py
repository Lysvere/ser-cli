import errno
import os
import re
import select
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep

import libtorrent as lt

from ser_cli import diagnostics as diag
from ser_cli import settings, transport_ui

from . import bridge, cache
from .files import choose, choose_movie


def chunks(offset, width, first, last, read):
    pos, end = offset + first, offset + last + 1
    while pos < end:
        index, skip = divmod(pos, width)
        length = min(width - skip, end - pos)
        data = read(index)[skip : skip + length]
        if len(data) != length:
            raise OSError("short torrent piece")
        yield data
        pos += length


class Window:
    def __init__(self, handle, width, end):
        self.handle = handle
        self.end = end
        self.count = min(16, 16 * 1024 * 1024 // width)
        self.previous = None

    def move(self, index):
        if self.previous is not None and index != self.previous + 1:
            self.handle.clear_piece_deadlines()
            diag.event("swarm.seek", piece=index)
        self.previous = index
        for distance in range(1, min(self.count, self.end - index) + 1):
            self.handle.set_piece_deadline(index + distance, distance * 250)


def piece(session, handle, index, stop, timeout=45, *, wake=None):
    if stop.is_set():
        raise InterruptedError("playback stopped")
    deadline = monotonic() + timeout
    handle.set_piece_deadline(index, 0, lt.torrent_handle.alert_when_available)
    while not stop.is_set():
        if bridge.disconnected():
            handle.clear_piece_deadlines()
            raise bridge.Abandoned()
        if monotonic() >= deadline:
            status = handle.status()
            diag.event(
                "swarm.stall",
                failed=True,
                piece=index,
                peers=status.num_peers,
                bytes_per_sec=status.download_payload_rate,
                timeout=timeout,
            )
            raise TimeoutError(
                f"Piece {index} stalled ({status.num_peers} peers, "
                f"{status.download_payload_rate // 1024} KiB/s)"
            )
        alerts = session.pop_alerts()
        if any(
            isinstance(a, (lt.file_error_alert, lt.torrent_error_alert)) for a in alerts
        ):
            raise OSError("torrent storage error")
        for alert in alerts:
            if isinstance(alert, lt.read_piece_alert) and alert.piece == index:
                # Clearing a previous range can queue a cancellation for the same piece.
                if alert.error.value() == errno.ECANCELED:
                    continue
                if alert.error.value() or not alert.buffer:
                    raise OSError("piece unavailable")
                return bytes(alert.buffer)
        if wake is None:
            stop.wait(0.04)
        elif select.select([wake], [], [], 0.1)[0]:
            os.read(wake, 4096)
    raise InterruptedError("playback stopped")


def params(key, folder):
    if not re.fullmatch("[a-f0-9]{40}", key) or not int(key, 16):
        raise ValueError("invalid torrent hash")
    p = lt.parse_magnet_uri("magnet:?xt=urn:btih:" + key)
    p.trackers = list(settings.current.trackers)
    p.save_path = folder
    p.flags |= (
        lt.torrent_flags.default_dont_download | lt.torrent_flags.sequential_download
    )
    p.flags |= lt.torrent_flags.override_trackers | lt.torrent_flags.override_web_seeds
    p.flags &= ~(lt.torrent_flags.paused | lt.torrent_flags.auto_managed)
    return p


def new_session():
    utp = not settings.current.tcp_only
    options = {
        "enable_dht": True,
        "alert_mask": lt.default_settings()["alert_mask"]
        | lt.alert.category_t.status_notification,
        "enable_lsd": False,
        "enable_upnp": False,
        "enable_natpmp": False,
        "enable_incoming_utp": utp,
        "enable_outgoing_utp": utp,
    }
    state = cache.restore()
    if state is not None:
        state.settings = options
        return lt.session(state)
    return lt.session(options)


_pending = None


def warm():
    global _pending
    if _pending is None:
        _pending = new_session()


def discard():
    global _pending
    _pending = None


def acquire():
    global _pending
    session, _pending = _pending, None
    return session if session is not None else new_session()


@contextmanager
def open_swarm(release, s, e, make=acquire, timeout=None, *, movie=None):
    if timeout is None:
        timeout = settings.current.timeout
    progress = transport_ui.current.get()
    directory = cache.root()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=directory) as folder:
        p = params(release.key, folder)
        cached = cache.metadata(release.key) if make is acquire else None
        if cached is not None:
            p.ti = cached
        stop = Event()
        began = diag.monotonic()
        session = make()
        diag.event("swarm.session", ms=diag.elapsed(began))
        sampler = None
        wake = writer = None
        h = session.add_torrent(p)
        try:
            if progress:
                progress.tick("Waiting for peers")
            start = monotonic()
            end = start + timeout
            # The initial magnet lookup can run before the DHT has any routes.
            # libtorrent's normal reannounce interval exceeds our startup budget.
            retries = iter(start + delay for delay in (4, 16, 36))
            retry_at = next(retries)
            connected = False
            bootstrap = False
            peer_at = None
            while (ti := h.torrent_file()) is None:
                now = monotonic()
                status = h.status()
                if progress:
                    phase = (
                        "Waiting for metadata"
                        if status.num_peers
                        else "Waiting for peers"
                    )
                    progress.tick(phase, status)
                if not connected and status.num_peers:
                    connected = True
                    diag.event("swarm.connected", ms=diag.elapsed(began))
                if make is acquire and not bootstrap:
                    for alert in session.pop_alerts():
                        if isinstance(
                            alert, (lt.file_error_alert, lt.torrent_error_alert)
                        ):
                            raise OSError("torrent startup error")
                        if isinstance(alert, lt.dht_bootstrap_alert):
                            bootstrap = True
                            if not status.num_peers:
                                h.force_dht_announce()
                if peer_at is None and status.list_peers:
                    peer_at = diag.monotonic()
                    diag.event("swarm.peer", ms=diag.elapsed(began))
                if now >= end:
                    status = h.status()
                    diag.event(
                        "swarm.timeout",
                        failed=True,
                        peers=status.num_peers,
                        known=status.list_peers,
                        ms=diag.elapsed(began),
                    )
                    raise TimeoutError(
                        f"No metadata (peers: {status.num_peers} connected, "
                        f"{status.list_peers} known)"
                    )
                if now >= retry_at:
                    if not h.status().num_peers:
                        diag.event("swarm.reannounce", peers=0, ms=diag.elapsed(began))
                        h.force_dht_announce()
                    retry_at = next(retries, end)
                sleep(min(0.05, end - now))
            metadata_at = diag.monotonic()
            if progress:
                progress.mark("Metadata received")
            diag.event(
                "swarm.metadata",
                ms=diag.elapsed(began),
                peers=h.status().num_peers,
                retrieval_ms=diag.elapsed(peer_at)
                if peer_at is not None
                else "unknown",
            )
            if ti.priv():
                raise ValueError("private torrent not allowed")
            fs = ti.layout() if hasattr(ti, "layout") else ti.files()
            ids = range(fs.num_files())
            if any(fs.file_flags(i) & lt.file_storage.flag_symlink for i in ids):
                raise ValueError("symlinks not allowed")
            paths = [fs.file_path(i) for i in ids]
            n = (
                choose_movie(paths, movie)
                if movie is not None
                else choose(paths, s, e, release.kind)
            )
            size, offset, width = fs.file_size(n), fs.file_offset(n), ti.piece_length()
            if (
                size <= 0
                or width <= 0
                or fs.file_flags(n) & lt.file_storage.flag_pad_file
            ):
                raise ValueError("empty video")
            diag.event("swarm.layout", piece_bytes=width, cached=cached is not None)
            if make is acquire and cached is None:
                cache.metadata(release.key, ti.info_section())
            priorities = [4 if i == n else 0 for i in ids]
            h.prioritize_files(priorities)
            # File priorities are applied asynchronously and reset piece priorities.
            while h.get_file_priorities() != priorities:
                if progress:
                    progress.tick("Selecting video", h.status())
                if monotonic() >= end:
                    raise TimeoutError("file priorities stalled")
                sleep(0.04)

            def sample():
                while not stop.wait(1 if diag.elapsed(metadata_at) < 30000 else 10):
                    try:
                        status = h.status()
                    except RuntimeError:
                        return
                    diag.event(
                        "swarm.sample",
                        peers=status.num_peers,
                        bytes_per_sec=status.download_payload_rate,
                    )

            if diag.hint():
                worker = Thread(target=sample, daemon=True)
                try:
                    worker.start()
                    sampler = worker
                except RuntimeError as exc:
                    diag.event("swarm.sampling_failed", error=exc)

            if hasattr(lt.session, "set_alert_fd"):
                wake, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
                session.set_alert_fd(writer)
            window = Window(h, width, (offset + size - 1) // width)
            first_piece = True

            def read(index):
                nonlocal first_piece
                requested = diag.monotonic()
                window.move(index)
                data = piece(session, h, index, stop, wake=wake)
                diag.event("swarm.piece", piece=index, ms=diag.elapsed(requested))
                if first_piece:
                    diag.event(
                        "swarm.first_piece",
                        ms=diag.elapsed(began),
                        buffer_ms=diag.elapsed(metadata_at),
                    )
                    first_piece = False
                return data

            def stream(first, last):
                if not 0 <= first <= last < size:
                    raise ValueError("outside selected file")
                return chunks(offset, width, first, last, read)

            if progress:
                progress.sample = h.status
                progress.wait_for_player()
            yield size, stream, stop
        finally:
            if progress:
                progress.sample = None
            stop.set()
            if sampler is not None:
                sampler.join()
            if wake is not None:
                session.set_alert_fd(-1)
                os.close(writer)
                os.close(wake)
            session.remove_torrent(h)
            if make is acquire:
                cache.save_routes(session)
            # Release captured torrent references before temporary files are removed.
            h = session = None
