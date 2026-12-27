import re
from dataclasses import dataclass
from http.client import HTTPException

from ser_cli.movies import is_movie

from .matching import MAX_TITLE, match, movie_match

INDEX_ERRORS = (OSError, ValueError, HTTPException, RecursionError)


class InvalidResponse(ValueError):
    """A provider returned JSON outside its documented response format."""


class PartialResults(ValueError):
    def __init__(self, rows):
        super().__init__("incomplete index results")
        self.rows = rows


@dataclass(frozen=True)
class Release:
    source: str
    title: str
    key: str
    seeds: int
    size: int
    height: int
    kind: str
    uncertain: bool = False


def query_title(show, season):
    if is_movie(show):
        return show["name"]
    return f"{show['name']} S{season:02d}"


def number(value):
    if isinstance(value, str) and re.fullmatch("[0-9]{1,19}", value):
        value = int(value)
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError("invalid index number")
    return value


def parse(rows, source, keys, show, s, e):
    if not isinstance(rows, list):
        raise InvalidResponse("unexpected index response")
    result = []
    valid = False
    for row in rows:
        try:
            title, key, seeds, size = (row[k] for k in keys)
            seeds, size = number(seeds), number(size)
            if (
                not isinstance(title, str)
                or len(title) > MAX_TITLE
                or not title.strip()
            ):
                continue
            if not re.fullmatch("[0-9a-fA-F]{40}", key) or not int(key, 16) or not size:
                continue
            season = number(row.get("season", 0))
            episode = number(row.get("episode", 0))
        except (KeyError, TypeError, ValueError):
            continue
        valid = True
        confidence = None
        if is_movie(show):
            confidence = movie_match(title, show)
            if not confidence or season or episode:
                continue
            kind = "movie"
        else:
            kind = match(title, show, s, e)
            if (
                not kind
                or season not in (0, s)
                or episode not in (0, e if kind == "episode" else 0)
            ):
                continue
        q = re.search(r"(?i)\b(2160|1080|720|480)p\b", title.replace("_", " "))
        result.append(
            Release(
                source,
                title,
                key.lower(),
                seeds,
                size,
                int(q[1]) if q else 0,
                kind,
                confidence == "uncertain",
            )
        )
    if rows and not valid:
        raise ValueError("no valid index rows")
    return result
