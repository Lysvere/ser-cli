"""Movie metadata from Wikidata, with optional English Wikipedia introductions."""

import re
from http.client import HTTPException
from urllib.parse import quote, urlencode

from . import catalog

DATA = "https://www.wikidata.org/w/api.php"
WIKI = "https://en.wikipedia.org/w/api.php"
AGENT = "ser-cli (https://github.com/Lysvere/ser-cli)"
# Film, feature, animated, anime, documentary, television and short film.
FILMS = ("Q11424", "Q24869", "Q202866", "Q20650540", "Q93204", "Q506240", "Q24862")
LIMIT = 15
BATCH = 5  # Claims for popular films can be hundreds of kilobytes each.


def is_movie(item):
    return item.get("type") == "movie"


def title(movie):
    year = (movie.get("premiered") or "")[:4]
    return f"{movie['name']} ({year})" if year else movie["name"]


def _url(endpoint, **params):
    return endpoint + "?" + urlencode({"format": "json", **params})


def _request(url):
    return catalog.fetch(url, user_agent=AGENT)


def _field(data, *path, default=None):
    for key in path:
        if not isinstance(data, dict) or key not in data:
            return default
        data = data[key]
    return data


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _values(entity, prop):
    claims = _field(entity, "claims", prop)
    if isinstance(claims, list):
        for claim in claims:
            if _field(claim, "rank") != "deprecated":
                yield _field(claim, "mainsnak", "datavalue", "value")


def _movie(entity):
    types = {_text(_field(v, "id")) for v in _values(entity, "P31")}
    if not types.intersection(FILMS) or types.intersection({"Q5398426", "Q21191270"}):
        return None
    title = _text(_field(entity, "labels", "en", "value")) or _text(
        _field(entity, "labels", "mul", "value")
    )
    if not title:
        return None
    years = []
    for date in _values(entity, "P577"):
        match = re.match(r"^\+([12]\d{3})-", _text(_field(date, "time")))
        if match and _field(date, "precision", default=9) in (9, 10, 11):
            years.append(match[1])
    aliases = _field(entity, "aliases", "en")
    names = (
        [_text(_field(entry, "value")) for entry in aliases]
        if isinstance(aliases, list)
        else []
    )
    imdb = next(
        (
            v
            for v in _values(entity, "P345")
            if re.fullmatch(r"tt[0-9]{1,12}", _text(v))
        ),
        None,
    )
    return {
        "type": "movie",
        "id": entity["id"],
        "name": title,
        "premiered": min(years, default=""),
        "aliases": [name for name in names if name and name != title][:10],
        "externals": {"imdb": imdb} if imdb else {},
        "summary": _text(_field(entity, "descriptions", "en", "value")),
    }


def _previews(articles, get):
    url = _url(
        WIKI,
        action="query",
        formatversion=2,
        prop="pageprops|extracts",
        ppprop="wikibase_item",
        exintro=1,
        explaintext=1,
        exchars=700,
        exlimit=len(articles),
        titles="|".join(articles),
    )
    try:
        pages = _field(get(url), "query", "pages")
    except (OSError, HTTPException, ValueError):
        return
    if not isinstance(pages, list):
        return
    for page in pages:
        title = _text(_field(page, "title"))
        movie = articles.get(title)
        extract = _text(_field(page, "extract"))
        if (
            movie
            and extract
            and _field(page, "pageprops", "wikibase_item") == movie["id"]
        ):
            movie["summary"] = extract
            movie["article"] = "https://en.wikipedia.org/wiki/" + quote(
                title.replace(" ", "_"), safe="()"
            )


def _entities(ids, get):
    rows = {}
    articles = {}
    for i in range(0, len(ids), BATCH):
        batch = ids[i : i + BATCH]
        url = _url(
            DATA,
            action="wbgetentities",
            ids="|".join(batch),
            languages="en|mul",
            props="labels|descriptions|aliases|claims|sitelinks",
            sitefilter="enwiki",
        )
        data = _field(get(url), "entities")
        if not isinstance(data, dict) or not data:
            raise ValueError("Invalid Wikidata movie response")
        for key in batch:
            item = data.get(key)
            if _field(item, "id") != key:
                continue
            movie = _movie(item)
            if movie:
                rows[key] = movie
                article = _text(_field(item, "sitelinks", "enwiki", "title"))
                if article and "|" not in article:
                    articles[article] = movie
    if articles:
        _previews(articles, get)
    return list(rows.values())


def search(query, get=None, *, force=False):
    # Only send title words, never interpret input as CirrusSearch operators.
    title = " ".join(re.findall(r"[^\W_]+", query))[:200]
    if not title:
        return []
    kinds = "|".join("P31=" + kind for kind in FILMS)
    url = _url(
        DATA,
        action="query",
        list="search",
        srprop="",
        srlimit=LIMIT,
        srsearch=f"{title} haswbstatement:{kinds}",
    )

    def load():
        request = get or _request
        hits = _field(request(url), "query", "search")
        if not isinstance(hits, list) or len(hits) > LIMIT:
            raise ValueError("Invalid Wikidata search response")
        ids = [_text(_field(hit, "title")) for hit in hits]
        rows = _entities(
            list(dict.fromkeys(key for key in ids if re.fullmatch(r"Q[0-9]+", key))),
            request,
        )

        def rank(row):
            name = " ".join(re.findall(r"[^\W_]+", row["name"])).casefold()
            year = row["premiered"]
            return (
                title.casefold() in (name, name + " " + year),
                year if name == title.casefold() else "",
            )

        return sorted(rows, key=rank, reverse=True)

    return load() if get else catalog.cached(url, load, force)


def details(key, get=None, *, force=False):
    def load():
        rows = _entities([key], get or _request)
        if not rows:
            raise ValueError("Movie no longer listed")
        return rows

    return (load() if get else catalog.cached(DATA + "#" + key, load, force))[0]
