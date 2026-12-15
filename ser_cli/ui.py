from http.client import HTTPException

from ser_cli import catalog, history, playback, sources
from ser_cli import diagnostics as diag

from .terminal import clean, pick, redraw


def release_label(release):
    quality = f"{release.height}p" if release.height else "?"
    pack = " [pack]" if release.kind == "pack" else ""
    return f"{quality:5} {release.seeds:4} seeds  {release.size / 2**30:5.1f} GiB  {release.source:5}{pack} {release.title}"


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
                "P2P shares your IP and uploads" + warn + " · " + title,
                rows,
                release_label,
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


def episode_label(item, progress):
    s, e, name = item
    marker = "*" if progress.get(e) else "~" if e in progress else " "
    return f"{marker} {tag(s, e)}  {name}"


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
    seasons = sorted({x[0] for x in eps})
    while True:
        saved = history.last_selection(db, show["id"])
        start = seasons.index(saved[0]) if saved and saved[0] in seasons else 0
        season = pick(show["name"], seasons, lambda n: f"Season {n}", initial=start)
        if season is None:
            return
        ids = [i for i, item in enumerate(eps) if item[0] == season]
        while True:
            saved = history.last_selection(db, show["id"])
            start = next((n for n, i in enumerate(ids) if eps[i][:2] == saved), 0)
            progress = history.season_progress(db, show["id"], season)
            index = pick(
                f"{show['name']} / Season {season} · * watched · ~ in progress",
                ids,
                lambda i: episode_label(eps[i], progress),
                initial=start,
            )
            if index is None:
                break
            screen(db, show, eps, index)


def home(db, initial=""):
    while True:
        try:
            action = (
                "Search"
                if initial
                else pick(
                    "ser-cli · TVmaze", ["Search", "Continue watching", "Airing today"]
                )
            )
            if action is None:
                return
            if action == "Continue watching":
                rows = history.recent(db)
                if not rows:
                    notice("No unfinished episodes")
                    continue
                row = pick(
                    action,
                    rows,
                    lambda r: f"{r[0]['name']} {tag(r[1], r[2])} · {r[3]}s",
                )
                if row:
                    browse(db, row[0], row[1:3])
                continue
            query = None
            if action == "Search":
                query = initial or input("Search series: ").strip()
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
                    query or "Airing today · US",
                    rows,
                    lambda r: (
                        f"{r['name']} ({(r.get('premiered') or '????')[:4]}) · #{r['id']}"
                    ),
                )
                if show is None:
                    break
                browse(db, show)
        except (OSError, ValueError, HTTPException) as exc:
            notice(f"Could not load data: {failure(exc)}")
