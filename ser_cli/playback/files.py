import re
from pathlib import PurePosixPath

from ser_cli.sources.matching import conflicting_suffix, has_tag, words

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


def choose(paths, s, e, kind):
    exact, plain = [], []
    video_count = 0
    season = re.compile(rf"\b(?:s|season) *0*{s}\b(?! +\d+\b)")
    for i, raw in enumerate(paths):
        path = PurePosixPath(raw)
        if path.is_absolute() or ".." in path.parts or "\\" in raw or "\0" in raw:
            raise ValueError("unsafe torrent path")
        if (
            path.suffix.lower() not in {".mp4", ".mkv", ".webm", ".m4v"}
            or "sample" in raw.casefold()
        ):
            continue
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
