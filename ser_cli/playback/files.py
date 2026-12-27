import re
from pathlib import PurePosixPath

from ser_cli.sources.matching import (
    VIDEO_EXTENSIONS,
    conflicting_suffix,
    has_tag,
    movie_match,
    words,
)

_EPISODE = re.compile(r"\bs(\d+)e(\d+)\b")


def _matches_episode(text, tag, s, e):
    return (
        tag is not None
        and tuple(map(int, tag.groups())) == (s, e)
        and not has_tag(text[: tag.start()])
        and not conflicting_suffix(text[tag.end() :])
    )


def _folder_agrees(folder, season, s, e, exact_match):
    text = season.sub("", words(folder))
    return not has_tag(text) or (
        exact_match and _matches_episode(text, _EPISODE.search(text), s, e)
    )


def _videos(paths):
    for i, raw in enumerate(paths):
        path = PurePosixPath(raw)
        if path.is_absolute() or ".." in path.parts or "\\" in raw or "\0" in raw:
            raise ValueError("unsafe torrent path")
        if path.suffix.lower() not in VIDEO_EXTENSIONS or "sample" in raw.casefold():
            continue
        yield i, path


def choose_movie(paths, movie):
    """Accept one feature, never guess between cuts or trust a conflicting path."""
    candidates = []
    for i, path in _videos(paths):
        folders = path.parts[:-1]
        if any(
            re.search(
                r"\b(?:extras?|trailers?|featurettes?|bonus|behind the scenes)\b",
                words(folder),
            )
            for folder in folders
        ):
            continue
        if re.search(r"\b(?:trailers?|featurettes?|bonus)\b", words(path.stem)):
            continue
        # A generic filename is only useful if its folder identifies the movie.
        matches = [movie_match(folder, movie) for folder in folders]
        if any(
            not hit
            and (
                has_tag(words(folder))
                or re.search(r"\b(?:18|19|20)\d{2}\b", words(folder))
            )
            for folder, hit in zip(folders, matches)
        ):
            continue
        if movie_match(path.stem, movie) or (
            words(path.stem) in {"video", "main", "movie", "feature"} and any(matches)
        ):
            candidates.append(i)
    if not candidates:
        raise ValueError("no supported movie file matches this title and year")
    if len(candidates) > 1:
        raise ValueError("multiple movie files match · choose another source")
    return candidates[0]


def choose(paths, s, e, kind):
    exact, plain = [], []
    video_count = 0
    season = re.compile(rf"\b(?:s|season) *0*{s}\b(?! +\d+\b)")
    for i, path in _videos(paths):
        video_count += 1
        text = words(path.stem)
        tag = _EPISODE.search(text)
        exact_match = _matches_episode(text, tag, s, e)
        # Folder episode tags can corroborate an explicit filename match.
        if not all(
            _folder_agrees(folder, season, s, e, exact_match)
            for folder in path.parts[:-1]
        ):
            continue
        if not tag:
            if text.isdecimal() and int(text) != e:
                continue
            if not has_tag(text):
                plain.append(i)
            continue
        if exact_match:
            exact.append(i)
    if len(exact) == 1:
        return exact[0]
    if video_count == 0:
        raise ValueError("torrent has no supported non-sample video file")
    if kind == "episode" and len(plain) == 1 and video_count == 1:
        return plain[0]
    raise ValueError("no unambiguous episode file")
