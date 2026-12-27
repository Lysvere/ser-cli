import re

MAX_TITLE = 512


def words(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


# Standalone x264/x265 labels may follow HDR10; embedded 1x265 is still a tag.
_TAG = re.compile(
    r"s\d+e\d+|\d+ *(?!\bx26[45]\b)x *\d+|"
    r"\b(?:s(?:eason)? *\d+|e(?:p(?:isode)?)? *\d+)"
)
_DIMENSIONS = re.compile(r"\b(?:3840x2160|1920x1080|1280x720|720x480)\b")


def has_tag(text):
    return bool(_TAG.search(_DIMENSIONS.sub(" ", text)))


def conflicting_suffix(after):
    return has_tag(after) or re.match(r" +(?:(?:to|through|thru|and) +)?\d+\b", after)


def match(label, show, s, e):
    if len(label) > MAX_TITLE or "sample" in label.casefold():
        return None
    text = words(label)
    name = words(show["name"])
    year = (show.get("premiered") or "")[:4]
    prefixes = {name, f"{name} {year}"} if year else {name}
    hit = re.search(r"\bs(\d+)(?:e(\d+))?\b", text)
    if not hit or text[: hit.start()].strip() not in prefixes or int(hit[1]) != s:
        return None
    if conflicting_suffix(text[hit.end() :]):
        return None
    if hit[2] is None:
        return "pack"
    return "episode" if int(hit[2]) == e else None


_YEAR = re.compile(r"\b(?:18|19|20)\d{2}\b")
# A title may be followed by release metadata, but not another title word.
_MOVIE_TAG = re.compile(
    r"(?:\d{3,4}[pi]|[248]k|uhd|hd|sd|hdr\d*|blu ?ray|bd(?:rip|remux)|br ?rip|"
    r"web(?:rip|dl)?|dvd(?:rip)?|hdtv|[hx] ?26[45]|hevc|av1|remux|imax|"
    r"proper|repack|remastered|extended|unrated|uncut|directors?|theatrical|"
    r"multi|dual|dubbed|criterion|amzn|nf|dsnp|atvp)\b"
)
_NOT_FEATURE = re.compile(
    r"\b(?:samples?\d*|trailers?|extras?|featurettes?|collection|trilogy|duology|soundtrack|bonus)\b"
)


def movie_match(label, movie):
    """Classify title evidence independently of quality and availability."""
    if len(label) > MAX_TITLE:
        return None
    text = words(label)
    titles = {words(t) for t in (movie["name"], *movie.get("aliases", ()))}
    name = next(
        (
            t
            for t in sorted(titles, key=len, reverse=True)
            if t and (text == t or text.startswith(t + " "))
        ),
        None,
    )
    if not name:
        return None
    suffix = text[len(name) :].strip()
    if has_tag(suffix) or _NOT_FEATURE.search(suffix):
        return None
    suffix = _DIMENSIONS.sub(" ", suffix).strip()
    years = set(_YEAR.findall(suffix))
    expected = (movie.get("premiered") or "")[:4]
    if len(years) > 1 or (years and expected and expected not in years):
        return None
    rest = _YEAR.sub(" ", suffix).strip()
    if rest and not _MOVIE_TAG.match(rest):
        return None
    return "verified" if expected in years else "uncertain"
