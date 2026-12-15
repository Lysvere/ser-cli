import re
from pathlib import PurePosixPath

from ser_cli.sources.matching import conflicting_suffix, has_tag, words

_EPISODE = re.compile(r"\bs(\d+)e(\d+)\b")


def choose(paths, s, e, kind):
    exact, plain = [], []
    for i, raw in enumerate(paths):
        path = PurePosixPath(raw)
        if path.is_absolute() or ".." in path.parts or "\\" in raw or "\0" in raw:
            raise ValueError("unsafe torrent path")
        if (
            path.suffix.lower() not in {".mp4", ".mkv", ".webm", ".m4v"}
            or "sample" in raw.casefold()
        ):
            continue
        # A pack folder may repeat the season, but never override episode identity.
        parent = words(str(path.parent))
        parent = re.sub(rf"\b(?:s|season) *0*{s}\b(?! +\d+\b)", "", parent)
        if has_tag(parent):
            continue
        text = words(path.stem)
        tag = _EPISODE.search(text)
        if not tag:
            if text.isdecimal() and int(text) != e:
                continue
            if not has_tag(text):
                plain.append(i)
            continue
        before, after = text[: tag.start()], text[tag.end() :]
        if has_tag(before) or conflicting_suffix(after):
            continue
        if tuple(map(int, tag.groups())) == (s, e):
            exact.append(i)
    if len(exact) == 1:
        return exact[0]
    if kind == "episode" and not exact and len(plain) == 1 and len(paths) == 1:
        return plain[0]
    raise ValueError("no unambiguous episode file")
