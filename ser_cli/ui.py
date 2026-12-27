import re
from dataclasses import replace
from http.client import HTTPException

from ser_cli import actions, catalog, history, playback, settings, sources, terminal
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
    title = title or release.title
    if release.uncertain:
        title = "? Uncertain · " + title
    return Row(title, filename=release.title, release=release)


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


def recovery(exc):
    message = failure(exc)
    while True:
        action = pick(
            "Playback failed",
            [
                "Try another source",
                "Retry this source",
                "View diagnostics",
                "Back to episodes",
            ],
            warning=message,
        )
        if action != "View diagnostics":
            return action
        actions.diagnostics_screen()


def play_choice(db, show, s, e, episode, rows, title, warning, automatic):
    from . import transport_ui
    from .menu import ordered

    try:
        swarm = playback.require_player()
    except RuntimeError as exc:
        notice(failure(exc))
        return False
    key = ("sources", show["id"], s, e)
    with terminal.remember(key) as state:
        failed = state.failed

    def label(release):
        row = release_label(release)
        return (
            replace(row, text="Failed · " + row.text) if release.key in failed else row
        )

    selected = None
    if automatic:
        mode = ("ranked", "seeds", "size").index(settings.current.sort)
        selected = next(
            (
                rows[i]
                for i, row in ordered(list(map(label, rows)), mode)
                if row.release.key not in failed
            ),
            None,
        )
    try:
        while True:
            swarm.warm()
            if selected is None:
                with terminal.remember(key):
                    selected = pick(title + " / Sources", rows, label, warning=warning)
                if selected is None:
                    return False
            try:
                done = playback.play(db, show, s, e, selected, episode=episode)
                failed.discard(selected.key)
                return done
            except transport_ui.Cancelled as exc:
                if not exc.retry:
                    selected = None
            except (OSError, RuntimeError, ValueError) as exc:
                failed.add(selected.key)
                choice = recovery(exc)
                if choice == "Try another source":
                    selected = None
                elif choice != "Retry this source":
                    return False
    finally:
        swarm.discard()


def screen(db, show, eps, index):
    from . import preferences, transport_ui

    automatic = False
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
        done = play_choice(
            db,
            show,
            s,
            e,
            episode,
            preferences.rank(rows),
            title,
            "P2P shares your IP and uploads" + warn,
            automatic,
        )
        if not done or index + 1 == len(eps):
            return
        index += 1
        action = "Next " + tag(*eps[index][:2])
        if settings.current.autoplay:
            if not transport_ui.natural_end() or not transport_ui.countdown(action):
                return
            automatic = True
        elif pick(title + " finished", [action, "Back"]) != action:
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
        commands=(("R", "Reset progress"), ("I", "Episode information")),
        identity=(s, e),
    )


def browse(db, show, resume=None):
    redraw()
    eps = lookup(catalog.episodes, show["id"])
    if not eps:
        return notice("No released numbered episodes")
    if db is not None:
        from . import library

        library.observe(db, show, eps)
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
    if db is not None:
        details = (*details[:2], library.describe(db, show), *details[2:])
    if catalog.stale():
        details = ("Offline · cached episodes", *details)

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
            commands=(
                ("F", "Watchlist"),
                ("W", "Mark whole season watched"),
                ("U", "Clear whole season progress"),
            ),
            identity=number,
        )

    while True:
        saved = history.last_selection(db, show["id"])
        start = seasons.index(saved[0]) if saved and saved[0] in seasons else 0
        with terminal.remember(("seasons", show["id"])):
            season = pick(show["name"], seasons, season_label, initial=start)
        if season is None:
            return
        if isinstance(season, Shortcut):
            if season.key == "F":
                favorite(db, show)
            else:
                watched = season.key == "W"
                verb = "Mark watched" if watched else "Clear all progress"
                if actions.confirm(f"{verb} · {show['name']} / Season {season.item}?"):
                    history.set_season(
                        db, show, [eps[i] for i in groups[season.item]], watched
                    )
            continue
        ids = groups[season]
        while True:
            saved = history.last_selection(db, show["id"])
            start = next((n for n, i in enumerate(ids) if eps[i][:2] == saved), 0)
            progress = history.season_progress(db, show["id"], season)
            with terminal.remember(("episodes", show["id"], season)) as state:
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
                if index.key == "I":
                    actions.info(
                        tag(s, e),
                        episode_label(
                            db, show["id"], eps[index.item], progress
                        ).details,
                    )
                    continue
                if index.key == "R":
                    if not actions.confirm(
                        f"Reset {show['name']} / {tag(s, e)} to unwatched at 0:00?"
                    ):
                        continue
                    history.reset_episode(db, show["id"], s, e)
                else:
                    history.toggle_watched(db, show, s, e)
                history.save_selection(db, show["id"], s, e)
                continue
            screen(db, show, eps, index)
            # Next-episode playback can advance the selection while away.
            if not state.query:
                state.selected = history.last_selection(db, show["id"])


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
        commands=(
            ("D", "Remove from Continue watching"),
            ("F", "Watchlist"),
            ("F5", "Refresh show"),
        ),
        identity=show["id"],
    )


def favorite(db, show):
    from . import library

    if not library.contains(db, show["id"]) or actions.confirm(
        "Remove from Watchlist: " + show["name"] + "?"
    ):
        library.toggle(db, show)


def update_show(db, show):
    from . import library

    redraw()
    print("Refreshing " + clean(show["name"]) + "…", flush=True)
    library.refresh(db, show)
    if catalog.stale():
        notice("Offline · showing cached data")


def open_recent(db, choice):
    if not isinstance(choice, Shortcut):
        browse(db, choice[0], True)
        return
    show = choice.item[0]
    if choice.key == "D":
        if actions.confirm(
            "Hide " + show["name"] + " until played again? Progress is kept."
        ):
            history.hide(db, show["id"])
    elif choice.key == "F":
        favorite(db, show)
    elif choice.key == "F5":
        update_show(db, show)
    else:
        browse(db, show)


def recent_with_status(db, item):
    row = recent_label(item)
    if db is None:
        return row
    from . import library

    status = library.describe(db, item[0])
    if not status:
        return row
    if item[3] is None:
        return replace(row, trailing=status)
    return replace(row, trailing=f"{row.trailing} · {status}")


HOME = [
    "Search",
    "Continue watching",
    "Watchlist",
    "Airing today",
    "Settings",
    "Manage data",
]


def home_action(db):
    recent = history.recent(db)[:3]

    def label(action):
        if isinstance(action, str):
            return Row("Search series" if action == "Search" else action)
        return recent_with_status(db, action)

    with terminal.remember("home"):
        return pick("Home", [*HOME, *recent], label)


def show_label(show):
    return Row(
        show["name"],
        trailing=(show.get("premiered") or "")[:4],
        details=tuple(preview(show)),
        identity=show["id"],
        commands=(("F", "Watchlist"), ("F5", "Refresh")),
    )


def library_label(db, show):
    from . import library

    row = show_label(show)
    if db is None:
        return row
    saved = library.contains(db, show["id"])
    status = library.describe(db, show)
    return replace(
        row,
        status="★" if saved else "",
        trailing=status or row.trailing,
        commands=(
            ("F", "Remove favorite" if saved else "Add favorite"),
            ("F5", "Refresh"),
        ),
    )


def watchlist(db):
    from . import library

    while True:
        rows = library.watchlist(db)
        if not rows:
            return notice("No favorites · press F on a series to save it")
        with terminal.remember("watchlist"):
            choice = pick(
                "Watchlist",
                rows,
                lambda show: library_label(db, show),
                warning="F5 Refresh selected show · NEW since last opened",
            )
        if choice is None:
            return
        if isinstance(choice, Shortcut):
            if choice.key == "F5":
                update_show(db, choice.item)
            else:
                favorite(db, choice.item)
        else:
            browse(db, choice)


def results(db, query):
    while True:
        redraw()
        rows = lookup(catalog.shows, query)
        if not rows:
            return notice("No shows found")
        warning = "Offline · cached results" if catalog.stale() else ""
        while True:
            with terminal.remember(("results", query)):
                show = pick(
                    f"Search / {query}" if query else "Airing today · US",
                    rows,
                    lambda item: library_label(db, item),
                    warning=warning,
                )
            if show is None:
                return
            if isinstance(show, Shortcut):
                if show.key == "F5":
                    catalog.refresh()
                    break
                favorite(db, show.item)
            else:
                browse(db, show)


def continue_watching(db):
    while True:
        rows = history.recent(db)
        if not rows:
            return notice("No watch history")
        with terminal.remember("continue"):
            row = pick(
                "Continue watching", rows, lambda item: recent_with_status(db, item)
            )
        if not row:
            return
        open_recent(db, row)


@terminal.session()
def home(db, initial=""):
    while True:
        try:
            action = "Search" if initial else home_action(db)
            if action is None:
                return
            if isinstance(action, (tuple, Shortcut)):
                open_recent(db, action)
            elif action == "Continue watching":
                continue_watching(db)
            elif action == "Watchlist":
                watchlist(db)
            elif action == "Settings":
                from . import preferences

                previous = settings.current
                preferences.open_settings(db)
                terminal.preferences_changed(previous, settings.current)
            elif action == "Manage data":
                actions.manage(db)
            elif action == "Airing today":
                results(db, None)
            elif action == "Search":
                limit = settings.current.search_limit
                query = initial or prompt(history.searches(db, limit))
                initial = ""
                if query:
                    if db is not None:
                        history.add_search(db, query, limit)
                    results(db, query)
        except (OSError, ValueError, HTTPException) as exc:
            notice(f"Could not load data: {failure(exc)}")
