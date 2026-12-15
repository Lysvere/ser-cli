import json
import sqlite3

from ser_cli import diagnostics as diag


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


def record(db, show, s, e, pos, done):
    summary = {k: show.get(k) for k in ("id", "name", "premiered", "externals")}
    with db:
        db.execute(
            "INSERT OR REPLACE INTO watch VALUES (?,?,?,?,?,?)",
            (show["id"], s, e, json.dumps(summary), int(pos), int(done)),
        )


def recent(db):
    return [
        (json.loads(raw), s, e, pos)
        for raw, s, e, pos in db.execute(
            "SELECT show,s,e,pos FROM watch WHERE done=0 AND pos>0 ORDER BY rowid DESC LIMIT 30"
        )
    ]


def season_progress(db, show_id, season):
    return dict(
        db.execute(
            "SELECT e,done FROM watch WHERE id=? AND s=? AND (done=1 OR pos>0)",
            (show_id, season),
        )
    )


def position(db, show_id, s, e):
    row = db.execute(
        "SELECT pos FROM watch WHERE id=? AND s=? AND e=? AND done=0", (show_id, s, e)
    ).fetchone()
    return row[0] if row else 0
