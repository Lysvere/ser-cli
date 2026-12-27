import json
import sqlite3

from ser_cli import diagnostics as diag

# Existing rows use 0 for unfinished and 1 for playback completion.
MANUAL = 2

# Preserve legacy row order. Allocate the next rowid across both tables inside
# the INSERT, so an episode and movie never compete for the same list position.
_NEXT_WATCH = """1 + max(
    coalesce((SELECT max(rowid) FROM watch),0),
    coalesce((SELECT max(rowid) FROM movie_progress),0))"""


def open_database(path=None):
    if path is None:
        path = diag.state_dir() / "history.db"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE IF NOT EXISTS watch (id INTEGER,s INTEGER,e INTEGER,show TEXT,pos INTEGER,done INTEGER,UNIQUE(id,s,e))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS last_selection (id INTEGER PRIMARY KEY,s INTEGER,e INTEGER)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS released (id INTEGER PRIMARY KEY, episodes TEXT)"
    )
    db.execute("CREATE TABLE IF NOT EXISTS hidden (id INTEGER PRIMARY KEY)")
    db.execute("CREATE TABLE IF NOT EXISTS searches (term TEXT PRIMARY KEY, text TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS watchlist (id INTEGER UNIQUE, show TEXT)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS release_info "
        "(id INTEGER PRIMARY KEY, status TEXT, next_air TEXT, acknowledged TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS movie_progress "
        "(id TEXT PRIMARY KEY, movie TEXT, pos INTEGER, done INTEGER, hidden INTEGER DEFAULT 0)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS movie_watchlist (id TEXT PRIMARY KEY, show TEXT)"
    )
    return db


def clear_history(db):
    with db:
        db.execute("DELETE FROM watch")
        db.execute("DELETE FROM movie_progress")
        db.execute("DELETE FROM last_selection")
        db.execute("DELETE FROM hidden")
        db.execute("DELETE FROM released WHERE id NOT IN (SELECT id FROM watchlist)")
        db.execute(
            "DELETE FROM release_info WHERE id NOT IN (SELECT id FROM watchlist)"
        )


def search_count(db):
    return db.execute("SELECT COUNT(*) FROM searches").fetchone()[0]


def searches(db, limit):
    rows = db.execute(
        "SELECT text FROM searches ORDER BY rowid DESC LIMIT ?", (max(0, limit),)
    )
    return [text for (text,) in rows]


def _trim(db, limit):
    db.execute(
        "DELETE FROM searches WHERE rowid NOT IN "
        "(SELECT rowid FROM searches ORDER BY rowid DESC LIMIT ?)",
        (max(0, limit),),
    )


def add_search(db, text, limit):
    text = text.strip()
    with db:
        if limit > 0 and text:
            db.execute(
                "INSERT OR REPLACE INTO searches VALUES (?,?)", (text.casefold(), text)
            )
        _trim(db, limit)


def trim_searches(db, limit):
    with db:
        _trim(db, limit)


def delete_search(db, text):
    with db:
        db.execute("DELETE FROM searches WHERE term=?", (text.strip().casefold(),))


def save_selection(db, show_id, s, e):
    with db:
        db.execute(
            "INSERT OR REPLACE INTO last_selection (id,s,e) VALUES (?,?,?)",
            (show_id, s, e),
        )


def last_selection(db, show_id):
    return db.execute(
        "SELECT s,e FROM last_selection WHERE id=?", (show_id,)
    ).fetchone()


def toggle_watched(db, show, s, e):
    # Preserve the partial position only for a manual mark. A completed
    # playback can have a nonzero final position, which is not resumable.
    row = db.execute(
        "SELECT pos,done FROM watch WHERE id=? AND s=? AND e=?",
        (show["id"], s, e),
    ).fetchone()
    pos, state = row or (0, 0)
    record(db, show, s, e, 0 if state == 1 else pos, 0 if state else MANUAL)


def _record(db, show, s, e, pos, done):
    summary = {k: show.get(k) for k in ("id", "name", "premiered", "externals")}
    if show.get("status"):
        summary["status"] = show["status"]
    db.execute(
        f"INSERT OR REPLACE INTO watch(rowid,id,s,e,show,pos,done) VALUES ({_NEXT_WATCH},?,?,?,?,?,?)",
        (show["id"], s, e, json.dumps(summary), int(pos), int(done)),
    )
    if pos or done:
        db.execute("DELETE FROM hidden WHERE id=?", (show["id"],))


def movie_json(movie):
    """Keep identification fields locally, leaving excerpts in the catalog cache."""
    return json.dumps(
        {
            key: value
            for key, value in movie.items()
            if key not in ("article", "summary")
        }
    )


def movie_status(db, key):
    return db.execute(
        "SELECT pos,done FROM movie_progress WHERE id=?", (key,)
    ).fetchone() or (0, 0)


def record_movie(db, movie, pos, done):
    with db:
        db.execute(
            "INSERT OR REPLACE INTO movie_progress(rowid,id,movie,pos,done) "
            f"VALUES ({_NEXT_WATCH},?,?,?,?)",
            (movie["id"], movie_json(movie), int(pos), int(done)),
        )


def toggle_movie(db, movie):
    pos, state = movie_status(db, movie["id"])
    record_movie(db, movie, 0 if state == 1 else pos, 0 if state else MANUAL)


def reset_movie(db, key):
    with db:
        db.execute("DELETE FROM movie_progress WHERE id=?", (key,))


def hide(db, show_id):
    with db:
        if isinstance(show_id, str):
            db.execute("UPDATE movie_progress SET hidden=1 WHERE id=?", (show_id,))
        else:
            db.execute("INSERT OR IGNORE INTO hidden VALUES (?)", (show_id,))


def record(db, show, s, e, pos, done):
    with db:
        _record(db, show, s, e, pos, done)


def reset_episode(db, show_id, s, e):
    with db:
        db.execute("DELETE FROM watch WHERE id=? AND s=? AND e=?", (show_id, s, e))


def set_season(db, show, episodes, watched):
    key = show["id"]
    with db:
        if not watched:
            db.executemany(
                "DELETE FROM watch WHERE id=? AND s=? AND e=?",
                ((key, *item[:2]) for item in episodes),
            )
            return
        for s, e in sorted(item[:2] for item in episodes):
            row = db.execute(
                "SELECT pos,done FROM watch WHERE id=? AND s=? AND e=?", (key, s, e)
            ).fetchone()
            pos, state = row or (0, 0)
            _record(db, show, s, e, pos, state or MANUAL)


def cache_episodes(db, show_id, episodes, *, show=None, acknowledge=False):
    raw = json.dumps([item[:2] for item in episodes])
    with db:
        if show is not None:
            # An older installation may have released numbers but no baseline.
            baseline = raw
            if not acknowledge:
                old = db.execute(
                    "SELECT coalesce(acknowledged,episodes) FROM released "
                    "LEFT JOIN release_info USING(id) WHERE id=?",
                    (show_id,),
                ).fetchone()
                if old:
                    baseline = old[0]
            db.execute(
                "INSERT INTO release_info VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "status=coalesce(excluded.status,status), next_air=excluded.next_air, "
                "acknowledged=excluded.acknowledged",
                (
                    show_id,
                    show.get("status"),
                    getattr(episodes, "next_air", None),
                    baseline,
                ),
            )
        db.execute("INSERT OR REPLACE INTO released VALUES (?,?)", (show_id, raw))


def recent(db, show_id=None):
    """One row per series or unfinished film. Movies have no season or episode."""
    shows = {}
    query = "SELECT id,show,s,e,pos,done,rowid AS activity FROM watch"
    args = ()
    if show_id is not None:
        query += " WHERE id=?"
        args = (show_id,)
    else:
        query += " WHERE id NOT IN (SELECT id FROM hidden)"
        query += (
            " UNION ALL SELECT id,movie,NULL,NULL,pos,done,rowid FROM movie_progress "
            "WHERE hidden=0 AND done=0 AND pos>0"
        )
    for key, raw, s, e, pos, done, _ in db.execute(
        query + " ORDER BY activity DESC", args
    ):
        if key not in shows:
            shows[key] = (json.loads(raw), {})
        shows[key][1][s, e] = (pos, done)

    rows = []
    for key, (show, progress) in shows.items():
        anchor = next(iter(progress))
        pos, done = progress[anchor]
        if done:
            cached = db.execute(
                "SELECT episodes FROM released WHERE id=?", (key,)
            ).fetchone()
            episodes = json.loads(cached[0]) if cached else []
            pos = None
            for item in episodes:
                pair = tuple(item)
                if pair > anchor and not progress.get(pair, (0, False))[1]:
                    anchor = pair
                    pos = progress.get(pair, (0, False))[0]
                    break
            if pos is None:
                for pair, (saved, watched) in progress.items():
                    if saved and not watched:
                        anchor, pos = pair, saved
                        break
        rows.append((show, *anchor, pos))
    return rows


def season_progress(db, show_id, season):
    return dict(
        db.execute(
            "SELECT e,done<>0 FROM watch WHERE id=? AND s=? AND (done<>0 OR pos>0)",
            (show_id, season),
        )
    )


def position(db, show_id, s, e):
    row = db.execute(
        "SELECT pos FROM watch WHERE id=? AND s=? AND e=? AND done=0", (show_id, s, e)
    ).fetchone()
    return row[0] if row else 0
