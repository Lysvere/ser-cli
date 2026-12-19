import re

from ser_cli.catalog import fetch

from .models import INDEX_ERRORS, InvalidResponse, PartialResults, number, parse


def eztv(show, s, e, get=fetch):
    external = show.get("externals")
    imdb = external.get("imdb") if isinstance(external, dict) else None
    if not isinstance(imdb, str) or not re.fullmatch(r"tt[0-9]{1,12}", imdb):
        return []
    out = []
    total = None
    try:
        for page in (1, 2, 3):
            data = get(
                f"https://eztvx.to/api/get-torrents?imdb_id={int(imdb[2:])}&limit=100&page={page}"
            )
            if not isinstance(data, dict):
                raise InvalidResponse("unexpected EZTV response")
            if "torrents_count" in data:
                total = number(data["torrents_count"])
            rows = data.get("torrents", [] if total == 0 else None)
            if not isinstance(rows, list) or len(rows) > 100:
                raise ValueError("invalid EZTV page")
            offset = (page - 1) * 100
            if total is not None and total < offset + len(rows):
                raise ValueError("inconsistent EZTV count")
            out.extend(
                parse(
                    rows, "EZTV", ("title", "hash", "seeds", "size_bytes"), show, s, e
                )
            )
            if len(rows) < 100:
                if total is not None and total > offset + len(rows):
                    raise ValueError("truncated EZTV page")
                break
    except INDEX_ERRORS as exc:
        if out:
            raise PartialResults(out) from exc
        raise
    return out
