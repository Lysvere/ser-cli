"""Local watchlist and release badges."""

import json

from . import catalog, history, movies

_NEXT_FAVORITE = """1 + max(
    coalesce((SELECT max(rowid) FROM watchlist),0),
    coalesce((SELECT max(rowid) FROM movie_watchlist),0))"""


def toggle(db, show):
    movie = movies.is_movie(show)
    table = "movie_watchlist" if movie else "watchlist"
    with db:
        if db.execute(f"DELETE FROM {table} WHERE id=?", (show["id"],)).rowcount:
            return False
        raw = history.movie_json(show) if movie else json.dumps(show)
        db.execute(
            f"INSERT INTO {table}(rowid,id,show) VALUES ({_NEXT_FAVORITE},?,?)",
            (show["id"], raw),
        )
        return True


def contains(db, show_id):
    table = "movie_watchlist" if isinstance(show_id, str) else "watchlist"
    return bool(db.execute(f"SELECT 1 FROM {table} WHERE id=?", (show_id,)).fetchone())


def watchlist(db):
    rows = db.execute(
        "SELECT show,rowid AS saved FROM watchlist "
        "UNION ALL SELECT show,rowid FROM movie_watchlist ORDER BY saved DESC"
    )
    return [json.loads(raw) for raw, _ in rows]


def observe(db, show, episodes):
    """Acknowledge the list opened by the user; never mark episodes watched."""
    history.cache_episodes(db, show["id"], episodes, show=show, acknowledge=True)


def refresh(db, show):
    """Recheck just this show, even inside the TTL. Leave NEW until opened."""
    if movies.is_movie(show):
        updated = movies.details(show["id"], force=True)
        with db:
            args = history.movie_json(updated), show["id"]
            db.execute("UPDATE movie_watchlist SET show=? WHERE id=?", args)
            db.execute("UPDATE movie_progress SET movie=? WHERE id=?", args)
        return
    updated = dict(show)
    episodes = catalog.episodes(show["id"], force=True, refresh_show=updated)
    history.cache_episodes(db, show["id"], episodes, show=updated)
    if updated != show:
        with db:
            db.execute(
                "UPDATE watchlist SET show=? WHERE id=?",
                (json.dumps(updated), show["id"]),
            )


def describe(db, show):
    """Build a badge from saved data only, including gaps before the last play."""
    key = show["id"]
    row = db.execute(
        "SELECT episodes,status,next_air,acknowledged FROM released "
        "LEFT JOIN release_info USING(id) WHERE id=?",
        (key,),
    ).fetchone()
    raw, status, upcoming, baseline = row or ("[]", None, None, None)
    status = status or show.get("status") or ""
    episodes = set(map(tuple, json.loads(raw)))
    watched = set(db.execute("SELECT s,e FROM watch WHERE id=? AND done<>0", (key,)))
    if episodes and episodes <= watched:
        status = "Completed" if status == "Ended" and not upcoming else "Caught up"
    new = baseline and episodes.difference(map(tuple, json.loads(baseline)))
    parts = ["NEW" if new else "", status, f"Next {upcoming}" if upcoming else ""]
    return " · ".join(filter(None, parts))
