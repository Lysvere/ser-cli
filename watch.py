import json, os, sqlite3
from pathlib import Path


def history(path=None):
    if path is None:
        root = Path(os.getenv('XDG_STATE_HOME') or Path.home()/'.local/state')
        path = root/'ser-cli'/'history.db'
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS watch (id INTEGER,s INTEGER,e INTEGER,show TEXT,pos INTEGER,done INTEGER,UNIQUE(id,s,e))')
    return db


def record(db,show,s,e,pos,done):
    summary = {k:show.get(k) for k in ('id','name','premiered','externals')}
    with db:
        db.execute('INSERT OR REPLACE INTO watch VALUES (?,?,?,?,?,?)',
                   (show['id'],s,e,json.dumps(summary),int(pos),int(done)))


def recent(db):
    return [(json.loads(raw),s,e,pos) for raw,s,e,pos in db.execute(
        'SELECT show,s,e,pos FROM watch WHERE done=0 AND pos>0 ORDER BY rowid DESC LIMIT 30')]


def position(db,show_id,s,e):
    row = db.execute('SELECT pos FROM watch WHERE id=? AND s=? AND e=? AND done=0',
                     (show_id,s,e)).fetchone()
    return row[0] if row else 0
