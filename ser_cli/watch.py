from ser_cli import diagnostics as diag
import json
import os
import sqlite3
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from ser_cli import settings
from ser_cli.swarm import open_swarm
from ser_cli.bridge import serve


def history(path=None):
    if path is None:
        path = diag.state_dir()/'history.db'
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS watch (id INTEGER,s INTEGER,e INTEGER,show TEXT,pos INTEGER,done INTEGER,UNIQUE(id,s,e))')
    db.execute('CREATE TABLE IF NOT EXISTS last_selection (id INTEGER PRIMARY KEY,s INTEGER,e INTEGER)')
    return db


def save_selection(db,show_id,s,e):
    with db:
        db.execute('INSERT OR REPLACE INTO last_selection (id,s,e) VALUES (?,?,?)',(show_id,s,e))


def last_selection(db,show_id):
    return db.execute('SELECT s,e FROM last_selection WHERE id=?',(show_id,)).fetchone()


def record(db,show,s,e,pos,done):
    summary = {k:show.get(k) for k in ('id','name','premiered','externals')}
    with db:
        db.execute('INSERT OR REPLACE INTO watch VALUES (?,?,?,?,?,?)',
                   (show['id'],s,e,json.dumps(summary),int(pos),int(done)))


def recent(db):
    return [(json.loads(raw),s,e,pos) for raw,s,e,pos in db.execute(
        'SELECT show,s,e,pos FROM watch WHERE done=0 AND pos>0 ORDER BY rowid DESC LIMIT 30')]


def season_progress(db,show_id,season):
    return dict(db.execute(
        'SELECT e,done FROM watch WHERE id=? AND s=? AND (done=1 OR pos>0)',
        (show_id,season)))


def position(db,show_id,s,e):
    row = db.execute('SELECT pos FROM watch WHERE id=? AND s=? AND e=? AND done=0',
                     (show_id,s,e)).fetchone()
    return row[0] if row else 0


def playback_title(show,s,e,episode=None):
    name = (episode or '').strip()
    title = f"{show['name']} — S{s:02d}E{e:02d}"
    if name and name != 'Untitled':
        title += ' — ' + name
    return ''.join(c if c.isprintable() else ' ' for c in title)


def player(url,start,extra=(),*,title=None,selected=None):
    began = diag.monotonic()
    try:
        return _player(url,start,extra,title,began,began if selected is None else selected)
    except BaseException as exc:
        diag.event('mpv.failure', error=exc, ms=diag.elapsed(began))
        raise


def _player(url,start,extra,title,began,selected):
    with TemporaryDirectory() as tmp:
        result = Path(tmp)/'result'
        script = Path(__file__).with_name('progress.lua').resolve()
        display = ['--fullscreen'] if settings.current.mpv_fullscreen else []
        if title:
            display.extend([f'--force-media-title={title}','--title=${media-title}'])
        config = ['--no-config','--load-scripts=no','--cache=yes'] if settings.current.mpv_clean else []
        cmd = ['mpv',*config,'--input-terminal=no','--ytdl=no',
               '--msg-level=all=error','--no-msg-color',
               '--no-resume-playback','--no-save-position-on-quit',
               '--idle=no','--keep-open=no','--loop-file=no','--loop-playlist=no',
               # Never follow a playlist disguised as the selected episode.
               '--access-references=no','--demuxer=lavf',
               '--demuxer-lavf-o=format_whitelist=[mov,matroska,wav]',
               # An explicit seek to zero can fetch the remote MKV index at EOF.
               '--force-window=immediate',f'--script={script}',f'--start={start or "none"}',
               *display,*extra,'--',url]
        env = dict(os.environ,SER_RESULT=str(result),NO_PROXY='localhost,127.0.0.1',no_proxy='localhost,127.0.0.1')
        for key in ('HTTP_PROXY','http_proxy','ALL_PROXY','all_proxy'):
            env.pop(key,None)
        tail = b''
        markers = {b'SER_WINDOW\n':'mpv.window',b'SER_FRAME\n':'mpv.first_frame'}
        with subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0) as proc:
            diag.event("mpv.launch", ms=diag.elapsed(began))
            try:
                assert proc.stdout is not None
                while chunk := proc.stdout.read(4096):
                    tail += chunk
                    for marker in tuple(markers):
                        if marker in tail:
                            diag.event(markers.pop(marker), ms=diag.elapsed(began),
                                       total_ms=diag.elapsed(selected))
                            tail = tail.replace(marker,b'')
                    tail = tail[-4096:]
                status = proc.wait()
            except BaseException:
                proc.kill()
                status = proc.wait()
                raise
            finally:
                diag.event("mpv.exit", status=proc.returncode, ms=diag.elapsed(began), failed=bool(proc.returncode))
            if status or not result.exists():
                lines = tail.decode(errors='replace').replace(url,'<stream>').splitlines()
                detail = ' · '.join(line.strip() for line in lines[-3:] if line.strip())
                detail = ''.join(c for c in detail if c.isprintable())
                detail = diag.redact(detail)[:190]
                diag.event('mpv.error', failed=True, missing_result=not result.exists(),
                           category=next((k for k in ('demux','decoder','audio','video','network','failed to open')
                                          if k in detail.lower()), 'unknown'))
                raise RuntimeError(f'mpv exit {status}: {detail or "no playback result"}')
        pos,reason = result.read_text().split()
        if reason not in ('eof','quit','stop'):
            raise RuntimeError('playback interrupted')
        diag.event('mpv.result', reason=reason, position=int(pos))
        return int(pos),reason=='eof'


def play(db,show,s,e,release,*,episode=None):
    selected = diag.monotonic()
    start = position(db,show['id'],s,e)
    print('Waiting for peers and metadata (60s max); Ctrl-C to stop.',flush=True)
    with open_swarm(release,s,e) as media:
        with serve(*media) as url:
            pos,done = player(url,start,title=playback_title(show,s,e,episode),selected=selected)
    if done or pos > 0:
        record(db,show,s,e,pos,done)
    return done
