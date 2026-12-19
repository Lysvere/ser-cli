"""Curses rendering and keyboard interaction for a single menu."""

import curses
from contextlib import suppress

from .layout import cells, clip, count_label, preview_width, printable, width, wrap


def palette():
    styles = {"focus": curses.A_REVERSE, "brand": curses.A_BOLD, "muted": curses.A_DIM}
    if curses.has_colors():
        with suppress(curses.error):
            curses.use_default_colors()
            rich = curses.COLORS >= 256
            colors = (183, 111, 150, 222, 146, 60) if rich else (5, 6, 2, 3, 7, 7)
            names = ("brand", "accent", "✓", "◐", "muted", "rule")
            for i, name in enumerate(names, 1):
                curses.init_pair(i, colors[i - 1], -1)
                styles[name] = curses.color_pair(i)
            if rich and curses.COLOR_PAIRS >= 16:
                curses.init_pair(7, 195, 237)
                styles["focus"] = curses.color_pair(7) | curses.A_BOLD
                for i, name in enumerate(names, 8):
                    curses.init_pair(i, colors[i - 8], 237)
                    styles["focus-" + name] = curses.color_pair(i)
    return styles


def row_text(row, space):
    left = " ".join(filter(None, (row.status, row.leading)))
    left = left + " " if left else ""
    right = row.trailing if width(row.trailing) + width(left) + 6 < space else ""
    main = clip(left + row.text, space - width(right) - bool(right))
    return main + " " * (space - width(main) - width(right)) + right


class View:
    def __init__(self, win, title, warning, searches):
        self.win = win
        self.title = title
        self.warning = warning
        self.styles = palette()
        self.preview = None
        self.sort = 0
        self.filtering = False
        self.searches = searches

    def put(self, y, x, text, style=""):
        if 0 <= y < self.height and x < self.columns - 1:
            value = clip(printable(text), self.columns - x - 1)
            # A resize can invalidate coordinates before KEY_RESIZE arrives.
            with suppress(curses.error):
                fallback = self.styles["focus"] if style.startswith("focus-") else 0
                self.win.addstr(y, x, value, self.styles.get(style, fallback))

    def paint_row(self, y, row, selected, space):
        focus = "focus-" if selected else ""
        pointer = "❯ " if selected else "  "
        r = row.release
        text = " " * space if r else row_text(row, space)
        self.put(y, 1, pointer + text, "focus" if selected else "")
        if not r:
            if row.status:
                self.put(
                    y,
                    3,
                    row.status,
                    focus + ("muted" if row.status == "○" else row.status),
                )
            if row.leading:
                self.put(y, 5 if row.status else 3, row.leading, focus + "accent")
            if row.trailing and text.endswith(row.trailing):
                color = "◐" if row.status == "◐" else "muted"
                self.put(
                    y, 3 + space - width(row.trailing), row.trailing, focus + color
                )
            return
        quality = f"{r.height}p" if r.height else "?"
        self.put(
            y,
            3,
            quality,
            focus + ("brand" if r.height and r.height >= 2160 else "accent"),
        )
        health = "✓" if r.seeds >= 50 else "◐" if r.seeds < 10 else "muted"
        seeds = str(r.seeds) if r.seeds < 100000 else f"{r.seeds / 1000:.0f}k"
        self.put(y, 9, seeds.rjust(5), focus + health)
        x = 16
        if self.columns >= 58:
            gib = r.size / 2**30
            size = f"{gib:5.1f}" if gib < 10000 else f"{gib / 1024:4.0f}T"
            self.put(y, x, size, focus + "muted")
            self.put(y, 23, r.source[:6], focus + "muted")
            x = 31
        self.put(
            y, x, clip(row.text, self.columns - x - 9), "focus" if selected else ""
        )
        if r.kind == "pack":
            self.put(y, max(3, self.columns - 7), "PACK", focus + "brand")

    def footer(self, actions):
        x = 1
        for key, action in actions:
            self.put(self.height - 1, x, key, "accent")
            x += width(key) + 1
            self.put(self.height - 1, x, action, "muted")
            x += width(action) + 3

    def draw(self, matches, index, query, cursor, page):
        self.height, self.columns = h, w = self.win.getmaxyx()
        self.win.erase()
        search = matches is None
        current = matches[index][1] if matches else None
        source = bool(current and current.filename)
        details = bool(current and current.details)
        show = details and (self.preview if self.preview is not None else h >= 16)
        side = preview_width(w, h) if show else 0
        count_text = ""
        if source:
            order = ("Ranked", "Seeds ↓", "Size ↑")[self.sort]
            count_text = f"{order} · {count_label(len(matches), 'source')}"
        elif current and current.action == "Sources":
            watched = sum(row.status == "✓" for _, row in matches)
            count_text = f"{watched}/{len(matches)} watched"
        elif current and current.action == "Episodes":
            count_text = count_label(len(matches), "season")
        elif details:
            count_text = count_label(len(matches), "result")
        self.put(0, 1, "▶ ser-cli", "brand")
        if w < 48:
            count_text = ""
        title = clip("/ " + self.title, w - 14 - width(count_text))
        self.put(0, 11, title, "muted")
        prefix, _, last = title.rpartition("/ ")
        if last and "/ " in title:
            self.put(0, 13 + width(prefix), last, "accent")
        if count_text:
            self.put(0, w - 2 - width(count_text), count_text, "muted")
        self.put(1, 1, "─" * (w - 3), "rule")
        top = 2
        if search or query or self.filtering:
            prompt = "Search series › " if search else "Filter › "
            start = cursor
            space = w - width(prompt) - 4
            while start:
                space -= cells(query[start - 1])
                if space < 0:
                    break
                start -= 1
            after = clip(query[cursor : cursor + w], w)
            self.put(top, 1, prompt + query[start:cursor] + "▏" + after, "accent")
            top += 2
        bottom = h - 2
        action = current.action if current else "Select"
        if search:
            action = "Search"
            if self.searches and h >= 8:
                self.put(top, 2, "RECENT SEARCHES", "muted")
                for i, term in enumerate(self.searches[: h - top - 3], 1):
                    active = index == i
                    self.put(
                        top + i,
                        1,
                        ("❯ " if active else "  ") + term,
                        "focus" if active else "",
                    )
        elif source:
            action = "Play"
        back = "Quit" if self.title == "Home" else "Back"
        if (query or self.filtering) and not search:
            back = "Clear filter"
        guide = (
            []
            if search and not self.searches
            else [("↑↓", "Recall" if search else "Move")]
        )
        guide.extend([("Enter", action), ("Esc", back)])
        if current and current.shortcut and not query and not self.filtering:
            guide.extend([current.shortcut, ("/", "Filter")])
        if details:
            guide.append(("Tab", "Preview"))
        if self.warning:
            bottom -= 1
            self.put(bottom, 1, self.warning, "◐")
        if source:
            if not self.filtering and not query:
                guide.extend([("S", "Sort"), ("/", "Filter")])
            columns = "Video Seeds  " + ("  GiB  From    " if w >= 58 else "")
            self.put(top, 3, columns + "Release", "muted")
            top += 1
            lines = wrap(current.filename, w - 3)
            count = max(1, min(4, len(lines), bottom - top - 3))
            page = min(page, max(0, (len(lines) - 1) // count))
            if len(lines) > count:
                guide.append(("PgUp/Dn", "Filename"))
            chunk = lines[page * count :][:count]
            bottom -= len(chunk) + 1
            self.put(bottom, 1, "─" * (w - 3), "rule")
            for n, line in enumerate(chunk):
                self.put(bottom + n + 1, 1, line, "accent")
        self.put(h - 2, 1, "─" * (w - 3), "rule")
        self.footer(guide)
        end = bottom
        if show and not side:
            bottom = max(top + 1, min(top + len(matches), bottom - min(10, h // 2)))
        if matches:
            visible = max(1, bottom - top)
            start = max(0, min(index - visible // 2, len(matches) - visible))
            section = self.title == "Home" and visible >= len(matches) + 3 and not query
            for i, (_, row) in enumerate(matches[start : start + visible], start):
                if section and i == 3:
                    self.put(top + i + 1, 2, "CONTINUE WATCHING", "accent")
                    self.put(top + i + 2, 1, "─" * (w - 3), "rule")
                    top += 3
                self.paint_row(top + i - start, row, i == index, max(0, w - side - 5))
        elif not search:
            self.put(top, 1, "No matches", "muted")
        if show and current:
            x = w - side + 2 if side else 2
            y = top if side else bottom + 2
            if side:
                for line in range(top, end):
                    self.put(line, w - side, "│", "rule")
            elif y < end:
                self.put(y - 1, 1, "─" * (w - 3), "rule")
            for i, field in enumerate(current.details):
                for line in wrap(field, w - x - 2):
                    if y >= end:
                        return 0
                    style = "brand" if not i else "muted"
                    if line.startswith("Resume from "):
                        style = "◐"
                    self.put(y, x, line, style)
                    if "★ " in line:
                        prefix, _, rating = line.partition("★ ")
                        self.put(y, x + width(prefix), "★ " + rating, "◐")
                    y += 1
                if i == 1:
                    y += 1
        return page if source else 0


def menu(win, title, labels, initial, warning, searches):
    with suppress(curses.error):
        curses.curs_set(0)
        curses.set_escdelay(40)
    view = View(win, title, warning, searches)
    query = ""
    cursor = page = 0
    index = initial
    search = labels is None
    sources = bool(labels and labels[0].release)
    order = list(enumerate(labels or []))
    shortcuts = any(row.shortcut for _, row in order)
    pending = None
    while True:
        matches = (
            None
            if search
            else [
                (i, row)
                for i, row in order
                if not query or query.casefold() in str(row).casefold()
            ]
        )
        limit = len(searches) if search else len(matches or []) - 1
        index = max(0, min(index, limit))
        page = view.draw(matches, index, query, cursor, page)
        key, pending = win.get_wch() if pending is None else pending, None
        shortcut = matches[index][1].shortcut if matches else None
        if key == "\x03":
            raise KeyboardInterrupt
        if key == "\t" and matches and matches[index][1].details:
            visible = view.preview if view.preview is not None else view.height >= 16
            view.preview = not visible
        elif (
            shortcut
            and not query
            and not view.filtering
            and key in (shortcut[0], shortcut[0].lower())
        ):
            return (matches[index][0],)
        elif (
            sources
            and matches
            and not query
            and not view.filtering
            and key in ("s", "S")
        ):
            original = matches[index][0]
            view.sort = (view.sort + 1) % 3
            order = list(enumerate(labels))
            if view.sort == 1:
                order.sort(key=lambda pair: -pair[1].release.seeds)
            elif view.sort == 2:
                order.sort(key=lambda pair: pair[1].release.size)
            index = next(i for i, pair in enumerate(order) if pair[0] == original)
        elif (sources or shortcuts) and key == "/" and not query and not view.filtering:
            view.filtering = True
        elif key in ("\n", "\r", curses.KEY_ENTER):
            if search:
                return query.strip()
            if matches:
                return matches[index][0]
        elif key == "\x1b":
            if search or not (query or view.filtering):
                return "" if search else None
            view.filtering = False
            query, cursor, index = "", 0, initial
        elif key in (curses.KEY_UP, curses.KEY_DOWN):
            index += 1 if key == curses.KEY_DOWN else -1
            if search:
                index = max(0, min(index, len(searches)))
                query = searches[index - 1] if index else ""
                cursor = len(query)
            page = 0
        elif not search and key in (curses.KEY_NPAGE, curses.KEY_PPAGE):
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
            query = query[:cursor] + query[cursor + 1 :]
            index = page = 0
        elif key == curses.KEY_DC:
            query = query[:cursor] + query[cursor + 1 :]
            index = page = 0
        elif isinstance(key, str) and key.isprintable():
            if search:
                # Drain queued text in bounded batches. Keep the next command
                # for the normal input loop, including Enter, edits and Escape.
                win.nodelay(True)
                try:
                    with suppress(curses.error):
                        while len(key) < 256:
                            char = win.get_wch()
                            if not isinstance(char, str) or not char.isprintable():
                                pending = char
                                break
                            key += char
                finally:
                    win.nodelay(False)
            query = query[:cursor] + key + query[cursor:]
            cursor += len(key)
            index = page = 0
