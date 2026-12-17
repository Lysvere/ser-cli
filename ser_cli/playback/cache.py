import os
from hashlib import sha1
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time

import libtorrent as lt

LIMIT = 32 * 1024 * 1024
DHT = lt.save_state_flags_t.save_dht_state


def root():
    return Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "ser-cli"


def store(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(data)
            f.close()
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def restore():
    try:
        path = root() / "dht.bin"
        if path.stat().st_size <= 1024 * 1024:
            return lt.read_session_params(path.read_bytes(), DHT)
    except (OSError, RuntimeError, ValueError):
        pass


def save_routes(session):
    try:
        state = session.session_state(DHT)
        raw = lt.write_session_params_buf(state, DHT)
        if any(
            lt.bdecode(raw).get(b"dht state", {}).get(k) for k in (b"nodes", b"nodes6")
        ):
            store(root() / "dht.bin", raw)
    except (OSError, RuntimeError, ValueError):
        pass


def metadata(key, data=None):
    directory = root() / "metadata"
    path = directory / (key + ".info")
    try:
        if data is not None:
            if len(data) > LIMIT or sha1(data).hexdigest() != key:
                return
            store(path, data)
        total = 0
        files = [(p.stat().st_mtime, p) for p in directory.glob("*.info")]
        for stamp, p in sorted(files, reverse=True):
            size = p.stat().st_size
            if time() - stamp > 604800 or total + size > LIMIT:
                p.unlink()
            else:
                total += size
        if data is None:
            raw = path.read_bytes()
            if sha1(raw).hexdigest() == key:
                return lt.load_torrent_buffer(b"d4:info" + raw + b"e").ti
    except (OSError, RuntimeError, ValueError):
        pass
