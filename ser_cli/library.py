"""Local watchlist and release badges."""

import json

from . import catalog, history


def toggle(db, show):
    with db:
        if db.execute("DELETE FROM watchlist WHERE id=?", (show["id"],)).rowcount:
            return False
        db.execute("INSERT INTO watchlist VALUES (?,?)", (show["id"], json.dumps(show)))
        return True


def contains(db, show_id):
    return bool(db.execute("SELECT 1 FROM watchlist WHERE id=?", (show_id,)).fetchone())


def watchlist(db):
    rows = db.execute("SELECT show FROM watchlist ORDER BY rowid DESC")
    return [json.loads(raw) for (raw,) in rows]


def observe(db, show, episodes):
    """Acknowledge the list opened by the user; never mark episodes watched."""
    history.cache_episodes(db, show["id"], episodes, show=show, acknowledge=True)


def refresh(db, show):
    """Recheck just this show, even inside the TTL. Leave NEW until opened."""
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
