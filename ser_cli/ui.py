import re
from http.client import HTTPException

from ser_cli import catalog, history, playback, sources
from ser_cli import diagnostics as diag

from .layout import Row, count_label, preview, synopsis
from .terminal import Shortcut, clean, pick, prompt, redraw


def release_label(release):
    # Only strip a show prefix when a recognizable season/episode anchors it.
    title = re.sub(
        r"^.*?\bS\d{1,3}(?:E\d{1,4})?\b", "", release.title, flags=re.IGNORECASE
    )
    title = re.sub(
        r"\b(?:360|480|576|720|1080|2160)p\b", "", title, flags=re.IGNORECASE
    )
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
        s, e, episode = eps[index][:3]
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
            try:
                swarm = playback.require_player()
            except RuntimeError as exc:
                return notice(failure(exc))
            swarm.warm()
            r = pick(
                title + " / Sources",
                rows,
                release_label,
                warning="P2P shares your IP and uploads" + warn,
            )
            if r is None:
                swarm.discard()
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
    s, e, name = item[:3]
    marker = "✓" if progress.get(e) else "◐" if e in progress else "○"
    time = elapsed(history.position(db, show_id, s, e)) if marker == "◐" else ""
    state = (
        f"Resume from {time}" if time else "Watched" if marker == "✓" else "Unwatched"
    )
    summary = synopsis(item[3] if len(item) > 3 else None)
    return Row(
        name,
        leading=f"E{e:02d}",
        status=marker,
        trailing=time,
        details=(f"E{e:02d} · {name}", state, summary),
        action="Sources",
        shortcut=("W", "Unwatched" if marker == "✓" else "Watched"),
    )


def browse(db, show, resume=None):
    redraw()
    eps = lookup(catalog.episodes, show["id"])
    if not eps:
        return notice("No released numbered episodes")
    history.cache_episodes(db, show["id"], eps)
    if resume is True:
        latest = history.recent(db, show["id"])[0]
        resume = latest[1:3] if latest[3] is not None else None
    if resume:
        for i, item in enumerate(eps):
            if item[:2] == resume:
                return screen(db, show, eps, i)
        return notice("Episode no longer listed")
    groups = {}
    for i, item in enumerate(eps):
        groups.setdefault(item[0], []).append(i)
    seasons = sorted(groups)
    details = tuple(preview(show))

    def season_label(number):
        progress = history.season_progress(db, show["id"], number)
        items = groups[number]
        done = sum(bool(progress.get(eps[i][1])) for i in items)
        return Row(
            f"Season {number}",
            trailing=f"{done}/{len(items)} watched",
            details=details
            + (f"Season {number} · {count_label(len(items), 'episode')}",),
            action="Episodes",
        )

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
                lambda i, progress=progress: episode_label(
                    db, show["id"], eps[i], progress
                ),
                initial=start,
            )
            if index is None:
                break
            if isinstance(index, Shortcut):
                s, e = eps[index.item][:2]
                history.toggle_watched(db, show, s, e)
                history.save_selection(db, show["id"], s, e)
                continue
            screen(db, show, eps, index)


def recent_label(item):
    show, s, e, pos = item
    if pos is None:
        text, status, action = "Caught up", "✓", "Check next"
    elif pos:
        text, status, action = f"{tag(s, e)} · {elapsed(pos)}", "◐", "Resume"
    else:
        text, status, action = f"Next {tag(s, e)}", "○", "Continue"
    return Row(
        show["name"],
        trailing=text,
        status=status,
        action=action,
        shortcut=("S", "Seasons"),
    )


def open_recent(db, choice):
    if isinstance(choice, Shortcut):
        browse(db, choice.item[0])
    else:
        browse(db, choice[0], True)


def home_action(db):
    recent = history.recent(db)[:3]

    def label(action):
        if isinstance(action, str):
            return Row("Search series" if action == "Search" else action)
        return recent_label(action)

    return pick(
        "Home",
        ["Search", "Continue watching", "Airing today", *recent],
        label,
    )


def show_label(show):
    return Row(
        show["name"],
        trailing=(show.get("premiered") or "")[:4],
        details=tuple(preview(show)),
    )


def home(db, initial=""):
    searches = []
    while True:
        try:
            action = "Search" if initial else home_action(db)
            if action is None:
                return
            if isinstance(action, (tuple, Shortcut)):
                open_recent(db, action)
                continue
            if action == "Continue watching":
                rows = history.recent(db)
                if not rows:
                    notice("No watch history")
                    continue
                row = pick(action, rows, recent_label)
                if row:
                    open_recent(db, row)
                continue
            query = None
            if action == "Search":
                query = initial or prompt(searches)
                initial = ""
                if not query:
                    continue
                searches = [query] + [term for term in searches if term != query][:2]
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
