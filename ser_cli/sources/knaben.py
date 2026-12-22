from urllib.parse import urlencode

from ser_cli.catalog import fetch

from .models import InvalidResponse, parse


def knaben(show, s, e, get=fetch):
    for offset in range(0, 450, 150):
        query = urlencode(
            {
                "q": f"{show['name']} S{s:02d}",
                "o": "seeders",
                "d": "desc",
                "s": 150,
                "f": offset,
            }
        )
        data = get(f"https://api.knaben.org/v2/search?{query}")
        rows = data.get("hits") if isinstance(data, dict) else None
        if not isinstance(rows, list) or len(rows) > 150:
            raise InvalidResponse("invalid Knaben page")
        yield from parse(
            rows, "Knaben", ("title", "hash", "seeders", "bytes"), show, s, e
        )
        if len(rows) < 150:
            break
