"""Curses rendering and keyboard interaction for a single menu."""

import curses
from contextlib import suppress

from .layout import clip, preview_width, printable, width, wrap


def palette():
    styles = {"focus": curses.A_REVERSE, "brand": curses.A_BOLD, "muted": curses.A_DIM}
    if curses.has_colors():
        with suppress(curses.error):
            curses.use_default_colors()
            colors = (183, 111, 150, 222, 146) if curses.COLORS >= 256 else (5, 6, 2, 3, 7)
            for i, name in enumerate(("brand", "accent", "✓", "◐", "muted"), 1):
                curses.init_pair(i, colors[i - 1], -1)
                styles[name] = curses.color_pair(i)
            if curses.COLORS >= 256:
                curses.init_pair(6, 195, 60)
                styles["focus"] = curses.color_pair(6) | curses.A_BOLD
    return styles


def row_text(row, space):
    prefix = row.compact if row.compact and space < 64 else row.leading
    left = " ".join(filter(None, (row.status, prefix)))
    left = left + " " if left else ""
    right = row.trailing if width(row.trailing) + width(left) + 6 < space else ""
    main = clip(left + row.text, space - width(right) - bool(right))
    return main + " " * (space - width(main) - width(right)) + right


class View:
    def __init__(self, win, title, warning):
        self.win = win
        self.title = title
        self.warning = warning
        self.styles = palette()

    def put(self, y, x, text, style=""):
        if 0 <= y < self.height and x < self.columns - 1:
            value = clip(printable(text), self.columns - x - 1)
            # A resize can invalidate coordinates before KEY_RESIZE arrives.
            with suppress(curses.error):
                self.win.addstr(y, x, value, self.styles.get(style, 0))

    def draw(self, matches, index, query, cursor, page):
        self.height, self.columns = h, w = self.win.getmaxyx()
        self.win.erase()
        search = matches is None
        current = matches[index][1] if matches else None
        source = bool(current and current.filename)
        side = preview_width(w, h) if current and current.details else 0
        self.put(0, 1, "▶ ser-cli", "brand")
        self.put(0, 11, "/ " + self.title)
        self.put(1, 1, "─" * (w - 3), "muted")
        top = 2
        if self.warning:
            self.put(top, 1, self.warning, "◐")
            top += 1
        if search or query:
            prompt = "Search series › " if search else "Filter › "
            before = query[:cursor]
            while before and width(before) > w - len(prompt) - 4:
                before = before[1:]
            self.put(top, 1, prompt + before + "▏" + query[cursor:], "accent")
            top += 2
        bottom = h - 2
        guide = "Enter Search   Esc Back" if search else "↑↓ Move   Enter Select   Esc Back   Type to filter"
        if query and not search:
            guide = "↑↓ Move   Enter Select   Esc Clear filter"
        if source:
            columns = "Video Seeds"
            if w >= 69:
                columns += "    GiB  Source"
            self.put(top, 3, columns + " Release", "muted")
            top += 1
            lines = wrap(current.filename, w - 3)
            count = max(1, min(4, bottom - top - 3))
            page = min(page, max(0, (len(lines) - 1) // count))
            if len(lines) > count:
                guide = "PgUp/PgDn Filename   " + guide
            bottom -= count + 1
            for n, line in enumerate(lines[page * count:][:count]):
                self.put(bottom + n + 1, 1, line, "accent")
        self.put(h - 2, 1, "─" * (w - 3), "muted")
        self.put(h - 1, 1, guide, "accent")
        if matches:
            visible = max(1, bottom - top)
            start = max(0, min(index - visible // 2, len(matches) - visible))
            for i, (_, row) in enumerate(matches[start:start + visible], start):
                selected = i == index
                style = "focus" if selected else row.status
                text = row_text(row, max(0, w - side - 5))
                self.put(top + i - start, 1, ("❯ " if selected else "  ") + text, style)
        elif not search:
            self.put(top, 1, "No matches", "muted")
        if side and current:
            y = top
            for line in range(top, bottom):
                self.put(line, w - side, "│", "muted")
            for i, field in enumerate(current.details):
                for line in wrap(field, side - 4):
                    if y >= bottom:
                        return 0
                    self.put(y, w - side + 2, line, "brand" if not i else "")
                    y += 1
                if i == 0:
                    y += 1
        return page if source else 0


def menu(win, title, labels, initial, warning):
    with suppress(curses.error):
        curses.curs_set(0)
        curses.set_escdelay(40)
    view = View(win, title, warning)
    query = ""
    cursor = page = 0
    index = initial
    search = labels is None
    while True:
        matches = None if search else [
            (i, row) for i, row in enumerate(labels) if query.casefold() in str(row).casefold()
        ]
        index = max(0, min(index, len(matches or []) - 1))
        page = view.draw(matches, index, query, cursor, page)
        key = win.get_wch()
        if key == "\x03":
            raise KeyboardInterrupt
        if key in ("\n", "\r", curses.KEY_ENTER):
            if search:
                return query.strip()
            if matches:
                return matches[index][0]
        elif key == "\x1b":
            if search or not query:
                return "" if search else None
            query, cursor, index = "", 0, initial
        elif key in (curses.KEY_UP, curses.KEY_DOWN):
            index += 1 if key == curses.KEY_DOWN else -1
            page = 0
        elif key in (curses.KEY_NPAGE, curses.KEY_PPAGE):
            step = 1 if key == curses.KEY_NPAGE else -1
            if matches and matches[index][1].filename:
                page = max(0, page + step)
            else:
                index += step * max(1, win.getmaxyx()[0] - 6)
        elif key == curses.KEY_LEFT:
            cursor = max(0, cursor - 1)
        elif key == curses.KEY_RIGHT:
            cursor = min(len(query), cursor + 1)
        elif key in ("\b", "\x7f", curses.KEY_BACKSPACE) and cursor:
            cursor -= 1
            query = query[:cursor] + query[cursor + 1:]
            index = page = 0
        elif key == curses.KEY_DC:
            query = query[:cursor] + query[cursor + 1:]
            index = page = 0
        elif isinstance(key, str) and key.isprintable():
            query = query[:cursor] + key + query[cursor:]
            cursor += 1
            index = page = 0
