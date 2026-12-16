import re
from http.client import HTTPException

from ser_cli import catalog, history, playback, sources
from ser_cli import diagnostics as diag

from .layout import Row, preview
from .terminal import clean, pick, prompt, redraw


def release_label(release):
    # Only strip a show prefix when a recognizable season/episode anchors it.
    title = re.sub(r"^.*?\bS\d{1,3}(?:E\d{1,4})?\b", "", release.title, flags=re.I)
    title = re.sub(r"\b(?:360|480|576|720|1080|2160)p\b", "", title, flags=re.I)
    title = re.sub(r"[._ ]+", " ", title).strip(" -")
    return Row(title or release.title, filename=release.title, release=release)


def tag(s, e):
    return f"S{s:02d}E{e:02d}"


def notice(text):
    redraw()
    hint = diag.hint()
    message = (
        clean(text.removesuffix(hint)) + hint
        if hint and text.endswith(hint)
        else clean(text)
    )
    input(message + " · Enter to go back ")


def failure(exc, suffix=""):
    diag.event("ui.failure", error=exc)
    return clean(diag.redact(str(exc))) + suffix + diag.hint()


def lookup(fn, arg):
    start = diag.monotonic()
    try:
        rows = fn(arg)
    except Exception as exc:
        diag.event("catalog.failure", error=exc, ms=diag.elapsed(start))
        raise
    diag.event("catalog.loaded", results=len(rows), ms=diag.elapsed(start))
    return rows


def screen(db, show, eps, index):
    while True:
        s, e, episode = eps[index]
        history.save_selection(db, show["id"], s, e)
        title = clean(show["name"]) + " / " + tag(s, e)
        print(title + " · searching indexes...", flush=True)
        try:
            rows, errors = sources.search(show, s, e)
        except ValueError as exc:
            return notice(failure(exc))
        warn = " · unavailable: " + ", ".join(errors) + diag.hint() if errors else ""
        if not rows:
            notice("No verified matches" + warn)
            return
        while True:
            r = pick(
                title + " / Sources",
                rows,
                release_label,
                warning="P2P shares your IP and uploads" + warn,
            )
            if r is None:
                return
            try:
                done = playback.play(db, show, s, e, r, episode=episode)
                break
            except (OSError, RuntimeError, ValueError) as exc:
                notice(failure(exc, " · try another release"))
        if not done or index + 1 == len(eps):
            return
        index += 1
        action = "Next " + tag(*eps[index][:2])
        if pick(title + " finished", [action, "Back"]) != action:
            return


def elapsed(seconds):
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes}:{seconds:02d}"


def episode_label(db, show_id, item, progress):
    s, e, name = item
    marker = "✓" if progress.get(e) else "◐" if e in progress else "○"
    time = elapsed(history.position(db, show_id, s, e)) if marker == "◐" else ""
    return Row(name, leading=f"E{e:02d}", status=marker, trailing=time)


def browse(db, show, resume=None):
    redraw()
    eps = lookup(catalog.episodes, show["id"])
    if not eps:
        return notice("No released numbered episodes")
    if resume:
        for i, item in enumerate(eps):
            if item[:2] == resume:
                return screen(db, show, eps, i)
        return notice("Episode no longer listed")
    groups = {}
    for i, (s, _, _) in enumerate(eps):
        groups.setdefault(s, []).append(i)
    seasons = sorted(groups)

    def season_label(number):
        progress = history.season_progress(db, show["id"], number)
        items = groups[number]
        done = sum(bool(progress.get(eps[i][1])) for i in items)
        return Row(f"Season {number}", trailing=f"{done}/{len(items)} watched")

    while True:
        saved = history.last_selection(db, show["id"])
        start = seasons.index(saved[0]) if saved and saved[0] in seasons else 0
        season = pick(show["name"], seasons, season_label, initial=start)
        if season is None:
            return
        ids = groups[season]
        while True:
            saved = history.last_selection(db, show["id"])
            start = next((n for n, i in enumerate(ids) if eps[i][:2] == saved), 0)
            progress = history.season_progress(db, show["id"], season)
            index = pick(
                f"{show['name']} / Season {season}",
                ids,
                lambda i: episode_label(db, show["id"], eps[i], progress),
                initial=start,
            )
            if index is None:
                break
            screen(db, show, eps, index)


def recent_label(item):
    show, s, e, pos = item
    return Row(show["name"], trailing=f"{tag(s, e)} · {elapsed(pos)}")


def home_action(db):
    recent = history.recent(db)
    latest = str(recent_label(recent[0])) if recent else ""
    return pick(
        "Home",
        ["Search", "Continue watching", "Airing today"],
        lambda action: Row(action, trailing=latest if action == "Continue watching" else ""),
    )


def show_label(show):
    return Row(
        show["name"],
        trailing=(show.get("premiered") or "")[:4],
        details=tuple(preview(show)),
    )


def home(db, initial=""):
    while True:
        try:
            action = "Search" if initial else home_action(db)
            if action is None:
                return
            if action == "Continue watching":
                rows = history.recent(db)
                if not rows:
                    notice("No unfinished episodes")
                    continue
                row = pick(action, rows, recent_label)
                if row:
                    browse(db, row[0], row[1:3])
                continue
            query = None
            if action == "Search":
                query = initial or prompt()
                initial = ""
                if not query:
                    continue
            redraw()
            rows = lookup(catalog.shows, query)
            if not rows:
                notice("No shows found")
                continue
            while True:
                show = pick(
                    f"Search / {query}" if query else "Airing today · US",
                    rows,
                    show_label,
                )
                if show is None:
                    break
                browse(db, show)
        except (OSError, ValueError, HTTPException) as exc:
            notice(f"Could not load data: {failure(exc)}")
