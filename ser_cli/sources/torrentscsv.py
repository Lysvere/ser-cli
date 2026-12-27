from urllib.parse import urlencode

from ser_cli.catalog import fetch

from .models import InvalidResponse, number, parse, query_title


def torrentscsv(show, s, e, get=fetch):
    params = {"q": query_title(show, s)}
    seen = set()
    for _ in range(3):
        data = get(f"https://torrents-csv.com/service/search?{urlencode(params)}")
        if not isinstance(data, dict):
            raise InvalidResponse("invalid Torrents.csv page")
        rows = data.get("torrents")
        yield from parse(
            rows,
            "Torrents.csv",
            ("name", "infohash", "seeders", "size_bytes"),
            show,
            s,
            e,
        )
        if not rows or data.get("next") is None:
            break
        cursor = number(data["next"])
        if cursor in seen:
            break
        seen.add(cursor)
        params["after"] = str(cursor)
