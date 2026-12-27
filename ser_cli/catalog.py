import json
import os
import sqlite3
from contextlib import closing, suppress
from contextvars import ContextVar
from datetime import date, datetime
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from time import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://api.tvmaze.com"
TTL = 900
MAX_AGE = 7 * 86400
MAX_ENTRIES = 128
MAX_BYTES = 16 * 1024 * 1024
_STALE = ContextVar("catalog_stale", default=False)


def stale():
    """Whether the last catalog lookup in this context needed an offline copy."""
    return _STALE.get()


def _cache_path():
    root = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "ser-cli"
    if root.is_symlink() or (root / "catalog.db").is_symlink():
        raise OSError("Refusing to use a linked catalog cache")
    return root / "catalog.db"


def _cache():
    path = _cache_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return closing(sqlite3.connect(path, timeout=0.1))


def clear():
    """Delete catalog responses, including stale copies, but not stream metadata."""
    _cache_path().unlink(missing_ok=True)
    _STALE.set(False)


def refresh():
    """Expire all catalog entries, retaining their offline fallback."""
    _STALE.set(False)
    with suppress(OSError, sqlite3.Error), _cache() as db, db:
        db.execute("UPDATE cache SET valid=0")


def fetch(url, *, user_agent="ser-cli/0.1"):
    req = Request(url, headers={"User-Agent": user_agent, "Accept": "application/json"})
    with urlopen(req, timeout=8) as response:
        data = response.read(4000001)
    if len(data) > 4000000:
        raise ValueError("response too large")
    return json.loads(data)


def _rows(data):
    if isinstance(data, list):
        return data
    raise ValueError("invalid TVmaze response: expected a list")


_DEFAULT = fetch


def _lookup(url, get, force=False, *, refresh_show=None):
    _STALE.set(False)
    if get is not _DEFAULT:
        return _rows(get(url))

    def load():
        if refresh_show is not None:
            payload = fetch(f"{BASE}/shows/{int(refresh_show['id'])}?embed=episodes")
            if isinstance(payload, dict):
                embedded = payload.pop("_embedded", None)
                if (
                    payload.get("id") != refresh_show["id"]
                    or not payload.get("name")
                    or not isinstance(embedded, dict)
                ):
                    raise ValueError("invalid TVmaze show")
                rows = _rows(embedded.get("episodes"))
                refresh_show.update(payload)
            else:
                rows = _rows(payload)
        else:
            rows = _rows(fetch(url))
        return rows

    return cached(url, load, force)


def cached(url, load, force=False):
    """Cache a normalized catalog result, including any batched previews."""
    _STALE.set(False)
    key = sha256(url.encode()).digest()
    cached = None
    with suppress(OSError, sqlite3.Error, ValueError), _cache() as db:
        row = db.execute(
            "SELECT stamp,valid,data FROM cache WHERE key=?", (key,)
        ).fetchone()
        if row:
            stamp, valid, data = row
            age = time() - stamp
            if 0 <= age < MAX_AGE:
                cached = _rows(json.loads(data))
                if valid and not force and age < TTL:
                    return cached
    try:
        rows = load()
    except (OSError, HTTPException, ValueError):
        if cached is None:
            raise
        _STALE.set(True)
        return cached
    data = json.dumps(rows, separators=(",", ":")).encode()
    if len(data) > MAX_BYTES:
        return rows
    with suppress(OSError, sqlite3.Error), _cache() as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS cache "
            "(key BLOB PRIMARY KEY, stamp REAL, valid INTEGER, data BLOB)"
        )
        db.execute(
            "INSERT OR REPLACE INTO cache VALUES (?,?,1,?)",
            (key, time(), data),
        )
        db.execute(
            "DELETE FROM cache WHERE stamp<=? OR rowid IN ("
            "SELECT id FROM (SELECT rowid AS id, "
            "row_number() OVER (ORDER BY rowid DESC) AS n, "
            "sum(length(data)) OVER (ORDER BY rowid DESC) AS total FROM cache) "
            "WHERE n>? OR total>?)",
            (time() - MAX_AGE, MAX_ENTRIES, MAX_BYTES),
        )
    return rows


def shows(query, get=fetch):
    path = (
        "/schedule?country=US"
        if query is None
        else "/search/shows?" + urlencode({"q": query})
    )
    rows = _lookup(BASE + path, get)
    return list(
        {
            r["show"]["id"]: r["show"]
            for r in rows
            if isinstance(r, dict)
            and isinstance(r.get("show"), dict)
            and r["show"].get("id")
            and r["show"].get("name")
        }.values()
    )


class Episodes(list):
    """Released four-tuples with optional TVmaze scheduling metadata."""

    next_air = None


def episodes(show_id, get=fetch, now=None, *, force=False, refresh_show=None):
    cutoff = time() if now is None else now
    result = {}
    upcoming = None
    for row in _lookup(
        f"{BASE}/shows/{int(show_id)}/episodes", get, force, refresh_show=refresh_show
    ):
        try:
            s, e = int(row["season"]), int(row["number"])
            when = datetime.fromisoformat(row["airstamp"])
            if s <= 0 or e <= 0 or not when.tzinfo:
                continue
            if when.timestamp() <= cutoff:
                result[s, e] = (str(row.get("name") or "Untitled"), row.get("summary"))
            elif upcoming is None or when < upcoming[0]:
                try:
                    airdate = date.fromisoformat(row.get("airdate"))
                except (TypeError, ValueError):
                    airdate = when.date()
                upcoming = when, airdate.isoformat()
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    released = Episodes((s, e, *result[s, e]) for s, e in sorted(result))
    if upcoming:
        released.next_air = upcoming[1]
    return released
