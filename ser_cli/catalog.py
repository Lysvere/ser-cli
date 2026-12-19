import json
from datetime import datetime
from time import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://api.tvmaze.com"


def fetch(url):
    req = Request(
        url, headers={"User-Agent": "ser-cli/0.1", "Accept": "application/json"}
    )
    with urlopen(req, timeout=8) as response:
        data = response.read(4000001)
    if len(data) > 4000000:
        raise ValueError("response too large")
    return json.loads(data)


def _rows(data):
    if isinstance(data, list):
        return data
    raise ValueError("invalid TVmaze response: expected a list")


def shows(query, get=fetch):
    path = (
        "/schedule?country=US"
        if query is None
        else "/search/shows?" + urlencode({"q": query})
    )
    rows = _rows(get(BASE + path))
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


def episodes(show_id, get=fetch, now=None):
    cutoff = time() if now is None else now
    result = {}
    for row in _rows(get(f"{BASE}/shows/{int(show_id)}/episodes")):
        try:
            s, e = int(row["season"]), int(row["number"])
            when = datetime.fromisoformat(row["airstamp"])
            if s > 0 and e > 0 and when.tzinfo and when.timestamp() <= cutoff:
                result[s, e] = (str(row.get("name") or "Untitled"), row.get("summary"))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return [(s, e, *result[s, e]) for s, e in sorted(result)]
