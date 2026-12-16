"""Terminal-independent menu data and display-cell layout."""

from dataclasses import dataclass
from html.parser import HTMLParser
from unicodedata import category, east_asian_width


@dataclass(frozen=True)
class Row:
    text: str
    leading: str = ""
    trailing: str = ""
    status: str = ""
    details: tuple[str, ...] = ()
    filename: str = ""
    compact: str = ""

    def __str__(self):
        return " ".join(filter(None, (self.status, self.leading, self.text, self.trailing)))


def printable(value):
    return "".join(c if c.isprintable() else " " for c in str(value))


def cells(char):
    if category(char) in ("Mn", "Me"):
        return 0
    return 2 if east_asian_width(char) in "WF" else 1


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
        text = text[max(1, len(part)):].lstrip()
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


def preview(show):
    parser = Summary()
    parser.feed(show.get("summary") or "")
    parser.close()
    synopsis = " ".join(printable("".join(parser.parts)).split())
    rating = (show.get("rating") or {}).get("average")
    fields = [
        show.get("name"),
        (show.get("premiered") or "")[:4],
        " · ".join(show.get("genres") or []),
        f"TVmaze {rating}/10" if rating is not None else None,
        synopsis or "No synopsis available.",
    ]
    return [printable(value) for value in fields if value]
