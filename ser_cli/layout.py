"""Terminal-independent menu data and display-cell layout."""

from ctypes import CDLL, c_int, c_wchar
from dataclasses import dataclass
from html.parser import HTMLParser

from .sources.models import Release

# Match ncurses' locale-specific widths, including symbols whose Unicode
# East Asian Width is ambiguous but which libc treats as double-width.
_wcwidth = CDLL(None).wcwidth
_wcwidth.argtypes = [c_wchar]
_wcwidth.restype = c_int


@dataclass(frozen=True)
class Row:
    text: str
    leading: str = ""
    trailing: str = ""
    status: str = ""
    details: tuple[str, ...] = ()
    filename: str = ""
    release: Release | None = None
    action: str = "Select"
    episode: bool = False
    shortcut: tuple[str, str] | None = None
    commands: tuple[tuple[str, str], ...] = ()
    identity: object = None
    section: str = ""

    def actions(self):
        return ((self.shortcut,) if self.shortcut else ()) + self.commands

    def key(self):
        if self.release:
            return self.release.key
        if self.identity is not None:
            return self.identity
        return self.leading or self.text

    def __str__(self):
        if self.release:
            r = self.release
            return (
                f"{self.filename} {r.source} {r.height}p {r.seeds} {r.kind} {self.text}"
            )
        return " ".join(
            filter(None, (self.status, self.leading, self.text, self.trailing))
        )


def count_label(count, noun):
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def printable(value):
    return "".join(c if c.isprintable() else " " for c in str(value))


def cells(char):
    if char.isascii():
        return 1
    size = _wcwidth(char)
    return size if size >= 0 else 1


def width(text):
    return sum(map(cells, text))


def clip(text, limit):
    for i, char in enumerate(text):
        limit -= cells(char)
        if limit < 0:
            return text[:i]
    return text


def wrap(text, limit):
    lines = []
    text = printable(text).strip()
    while text and limit > 0:
        part = clip(text, limit)
        if len(part) < len(text) and text[len(part)] != " ":
            part = part.rpartition(" ")[0] or part
        lines.append(part)
        text = text[max(1, len(part)) :].lstrip()
    return lines


def preview_width(columns, height):
    return columns * 2 // 5 if columns >= 100 and height >= 16 else 0


class Summary(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p", "div"):
            self.parts.append(" ")


def synopsis(summary):
    parser = Summary()
    parser.feed(summary if isinstance(summary, str) else "")
    parser.close()
    return (
        " ".join(printable("".join(parser.parts)).split()) or "No synopsis available."
    )


def preview(show):
    rating = (show.get("rating") or {}).get("average")
    metadata = [
        (show.get("premiered") or "")[:4],
        " · ".join(show.get("genres") or []),
        f"★ {rating}/10" if rating is not None else None,
    ]
    fields = [
        show.get("name"),
        " · ".join(filter(None, metadata)),
        synopsis(show.get("summary")),
    ]
    return [printable(value) for value in fields if value]


def movie_preview(movie, state, *, full=False):
    year = movie.get("premiered") or "Year unknown"
    fields = [movie["name"], f"Movie · {year} · {state}"]
    article = movie.get("article")
    if article:
        fields.append(
            "Wikipedia · shortened · I for credits"
            if not full
            else "Wikipedia contributors · shortened"
        )
    if movie.get("summary"):
        fields.append(movie["summary"])
    elif not full:
        fields.append("Press I for movie information.")
    if full:
        if article:
            fields.extend(
                (
                    article,
                    "CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/",
                )
            )
        fields.append(f"Wikidata · https://www.wikidata.org/wiki/{movie['id']}")
    return tuple(map(printable, fields))
