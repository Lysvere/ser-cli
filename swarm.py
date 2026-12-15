import re
from pathlib import PurePosixPath
from sources import words

# Standalone x264/x265 labels may follow HDR10; embedded 1x265 is still a tag.
_TAG = re.compile(r's\d+e\d+|\d+ *(?!\bx26[45]\b)x *\d+|'
                  r'\b(?:s(?:eason)? *\d+|e(?:p(?:isode)?)? *\d+)')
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
        if _TAG.search(parent):
            continue
        text = words(path.stem)
        tag = _EPISODE.search(text)
        if not tag:
            if not _TAG.search(text):
                plain.append(i)
            continue
        before, after = text[:tag.start()], text[tag.end():]
        if _TAG.search(before+after) or re.match(r' +(?:(?:to|through|thru|and) +)?\d+\b',after):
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
            raise TimeoutError('piece stalled')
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
from threading import Event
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
    return lt.session({'enable_dht':True,'enable_lsd':False,'enable_upnp':False,'enable_natpmp':False})


@contextmanager
def open_swarm(release,s,e,make=new_session,timeout=60):
    cache = Path(os.getenv('XDG_CACHE_HOME') or Path.home()/'.cache')/'ser-cli'
    cache.mkdir(parents=True,exist_ok=True,mode=0o700)
    with TemporaryDirectory(dir=cache) as folder:
        p = params(release.key,folder)
        stop = Event()
        session = make()
        h = session.add_torrent(p)
        try:
            end = monotonic()+timeout
            while (ti := h.torrent_file()) is None:
                if monotonic() >= end:
                    raise TimeoutError('no metadata; try another release')
                sleep(0.15)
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
            def stream(first,last):
                if not 0 <= first <= last < size:
                    raise ValueError('outside selected file')
                return chunks(offset,width,first,last,lambda i:piece(session,h,i,stop))
            yield size, stream, stop
        finally:
            stop.set()
            session.remove_torrent(h)
            del h, session
