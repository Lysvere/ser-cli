from ser_cli import diagnostics as diag
import re
from pathlib import PurePosixPath
from ser_cli import settings
from ser_cli.sources import conflicting_suffix, has_tag, words

_EPISODE = re.compile(r'\bs(\d+)e(\d+)\b')


def choose(paths,s,e,kind):
    exact, plain = [], []
    for i,raw in enumerate(paths):
        path = PurePosixPath(raw)
        if path.is_absolute() or '..' in path.parts or '\\' in raw or '\0' in raw:
            raise ValueError('unsafe torrent path')
        if path.suffix.lower() not in {'.mp4','.mkv','.webm','.m4v'} or 'sample' in raw.casefold():
            continue
        # A pack folder may repeat the season, but never override episode identity.
        parent = words(str(path.parent))
        parent = re.sub(rf'\b(?:s|season) *0*{s}\b(?! +\d+\b)', '', parent)
        if has_tag(parent):
            continue
        text = words(path.stem)
        tag = _EPISODE.search(text)
        if not tag:
            if text.isdecimal() and int(text) != e:
                continue
            if not has_tag(text):
                plain.append(i)
            continue
        before, after = text[:tag.start()], text[tag.end():]
        if has_tag(before) or conflicting_suffix(after):
            continue
        if tuple(map(int,tag.groups())) == (s,e):
            exact.append(i)
    if len(exact)==1:
        return exact[0]
    if kind=='episode' and not exact and len(plain)==1 and len(paths)==1:
        return plain[0]
    raise ValueError('no unambiguous episode file')

from time import monotonic, sleep
import libtorrent as lt


def chunks(offset,width,first,last,read):
    pos, end = offset+first, offset+last+1
    while pos < end:
        index, skip = divmod(pos,width)
        length = min(width-skip,end-pos)
        data = read(index)[skip:skip+length]
        if len(data) != length:
            raise OSError('short torrent piece')
        yield data
        pos += length


def piece(session,handle,index,stop,timeout=45):
    if stop.is_set():
        raise InterruptedError('playback stopped')
    deadline = monotonic()+timeout
    handle.set_piece_deadline(index,0,lt.torrent_handle.alert_when_available)
    while not stop.is_set():
        if monotonic() >= deadline:
            status = handle.status()
            diag.event('swarm.stall', failed=True, piece=index, peers=status.num_peers,
                       bytes_per_sec=status.download_payload_rate, timeout=timeout)
            raise TimeoutError(f'Piece {index} stalled ({status.num_peers} peers, '
                               f'{status.download_payload_rate//1024} KiB/s)')
        alerts = session.pop_alerts()
        if any(isinstance(a,(lt.file_error_alert,lt.torrent_error_alert)) for a in alerts):
            raise OSError('torrent storage error')
        for alert in alerts:
            if isinstance(alert,lt.read_piece_alert) and alert.piece == index:
                if alert.error.value() or not alert.buffer:
                    raise OSError('piece unavailable')
                return bytes(alert.buffer)
        stop.wait(0.04)
    raise InterruptedError('playback stopped')

from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Event, Thread
import os


def params(key,folder):
    if not re.fullmatch('[a-f0-9]{40}',key) or not int(key,16):
        raise ValueError('invalid torrent hash')
    p = lt.parse_magnet_uri('magnet:?xt=urn:btih:'+key)
    p.save_path = folder
    p.flags |= lt.torrent_flags.default_dont_download | lt.torrent_flags.sequential_download
    p.flags |= lt.torrent_flags.override_trackers | lt.torrent_flags.override_web_seeds
    p.flags &= ~(lt.torrent_flags.paused | lt.torrent_flags.auto_managed)
    return p


def new_session():
    utp = not settings.current.tcp_only
    return lt.session({'enable_dht':True,'enable_lsd':False,'enable_upnp':False,'enable_natpmp':False,
                       'enable_incoming_utp':utp,'enable_outgoing_utp':utp})


@contextmanager
def open_swarm(release,s,e,make=new_session,timeout=60):
    cache = Path(os.getenv('XDG_CACHE_HOME') or Path.home()/'.cache')/'ser-cli'
    cache.mkdir(parents=True,exist_ok=True,mode=0o700)
    with TemporaryDirectory(dir=cache) as folder:
        p = params(release.key,folder)
        stop = Event()
        began = diag.monotonic()
        session = make()
        diag.event('swarm.session', ms=diag.elapsed(began))
        sampler = None
        h = session.add_torrent(p)
        try:
            start = monotonic()
            end = start + timeout
            # The initial magnet lookup can run before the DHT has any routes.
            # libtorrent's normal reannounce interval exceeds our startup budget.
            retries = iter(start + delay for delay in (4, 16, 36))
            retry_at = next(retries)
            peer_at = None
            while (ti := h.torrent_file()) is None:
                now = monotonic()
                if peer_at is None and h.status().list_peers:
                    peer_at = diag.monotonic()
                    diag.event('swarm.peer', ms=diag.elapsed(began))
                if now >= end:
                    status = h.status()
                    diag.event('swarm.timeout', failed=True, peers=status.num_peers, known=status.list_peers, ms=diag.elapsed(began))
                    raise TimeoutError(f'No metadata (peers: {status.num_peers} connected, '
                                       f'{status.list_peers} known)')
                if now >= retry_at:
                    if not h.status().num_peers:
                        diag.event('swarm.reannounce', peers=0, ms=diag.elapsed(began))
                        h.force_dht_announce()
                    retry_at = next(retries, end)
                sleep(min(0.05, end - now))
            metadata_at = diag.monotonic()
            diag.event('swarm.metadata', ms=diag.elapsed(began), peers=h.status().num_peers,
                       retrieval_ms=diag.elapsed(peer_at) if peer_at is not None else 'unknown')
            if ti.priv():
                raise ValueError('private torrent not allowed')
            fs = ti.layout()
            ids = range(fs.num_files())
            if any(fs.file_flags(i) & lt.file_storage.flag_symlink for i in ids):
                raise ValueError('symlinks not allowed')
            n = choose([fs.file_path(i) for i in ids],s,e,release.kind)
            size, offset, width = fs.file_size(n), fs.file_offset(n), ti.piece_length()
            if size <= 0 or width <= 0 or fs.file_flags(n) & lt.file_storage.flag_pad_file:
                raise ValueError('empty video')
            priorities = [4 if i==n else 0 for i in ids]
            h.prioritize_files(priorities)
            # File priorities are applied asynchronously and reset piece priorities.
            while h.get_file_priorities() != priorities:
                if monotonic() >= end:
                    raise TimeoutError('file priorities stalled')
                sleep(0.04)
            def sample():
                while not stop.wait(10):
                    try:
                        status = h.status()
                    except RuntimeError:
                        return
                    diag.event('swarm.sample', peers=status.num_peers,
                               bytes_per_sec=status.download_payload_rate)

            if diag.hint():
                worker = Thread(target=sample, daemon=True)
                try:
                    worker.start()
                    sampler = worker
                except RuntimeError as exc:
                    diag.event('swarm.sampling_failed', error=exc)

            first_piece = True

            def read(index):
                nonlocal first_piece
                data = piece(session,h,index,stop)
                if first_piece:
                    diag.event('swarm.first_piece', ms=diag.elapsed(began),
                               buffer_ms=diag.elapsed(metadata_at))
                    first_piece = False
                return data

            def stream(first,last):
                if not 0 <= first <= last < size:
                    raise ValueError('outside selected file')
                return chunks(offset,width,first,last,read)
            yield size, stream, stop
        finally:
            stop.set()
            if sampler is not None:
                sampler.join()
            session.remove_torrent(h)
            del h, session
