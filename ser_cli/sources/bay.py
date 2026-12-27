from urllib.parse import quote

from ser_cli.catalog import fetch

from .models import parse, query_title


def bay(show, s, e, get=fetch):
    q = quote(query_title(show, s), safe="")
    rows = get(f"https://apibay.org/q.php?q={q}&cat=200")
    match rows:
        case [{"name": "No results returned", "info_hash": key}] if key == "0" * 40:
            return []
    return parse(rows, "Bay", ("name", "info_hash", "seeders", "size"), show, s, e)
