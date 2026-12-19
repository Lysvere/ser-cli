import json
import sqlite3

from ser_cli import diagnostics as diag

# Existing rows use 0 for unfinished and 1 for playback completion.
MANUAL = 2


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
    return db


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


def record(db, show, s, e, pos, done):
    summary = {k: show.get(k) for k in ("id", "name", "premiered", "externals")}
    with db:
        db.execute(
            "INSERT OR REPLACE INTO watch VALUES (?,?,?,?,?,?)",
            (show["id"], s, e, json.dumps(summary), int(pos), int(done)),
        )


def cache_episodes(db, show_id, episodes):
    with db:
        db.execute(
            "INSERT OR REPLACE INTO released VALUES (?,?)",
            (show_id, json.dumps([item[:2] for item in episodes])),
        )


def recent(db, show_id=None):
    """One row per show. Position zero means start, None means no known next episode."""
    shows = {}
    query = "SELECT id,show,s,e,pos,done FROM watch"
    args = ()
    if show_id is not None:
        query += " WHERE id=?"
        args = (show_id,)
    for key, raw, s, e, pos, done in db.execute(query + " ORDER BY rowid DESC", args):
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
