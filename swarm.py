import re
from pathlib import PurePosixPath
from sources import words

_TAG = re.compile(r'\b(?:s(?:eason)? *\d+|e(?:p(?:isode)?)? *\d+|\d+ *x *\d+)')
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
        if _TAG.search(before+after) or re.match(r' +(?:(?:to|through|and) +)?\d+\b',after):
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
