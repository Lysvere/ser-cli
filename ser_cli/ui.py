from ser_cli import diagnostics as diag
import os
import subprocess
import sys
import sqlite3
from contextlib import closing, contextmanager
from http.client import HTTPException
from ser_cli import catalog
from ser_cli import sources
from ser_cli import playback, history
from ser_cli import settings

def interactive():
    return sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM') != 'dumb'

def redraw():
    if interactive():
        print('\033[2J\033[Hser-cli',flush=True)

@contextmanager
def fullscreen():
    if not interactive():
        yield
        return
    try:
        print('\033[?1049h',end='',flush=True)
        redraw()
        yield
    finally:
        print('\033[0m\033[?25h\033[?1049l',end='',flush=True)

def clean(value):
    return ''.join(c if c.isprintable() else ' ' for c in str(value))[:240]

def pick(title,rows,label=str,*,initial=0):
    if not rows:
        return None
    data = ''.join(f'{i}\t{clean(label(row))}\n' for i,row in enumerate(rows))
    redraw()
    # Reserve the title row. At 100% fzf switches alternate screens itself.
    cmd = ['fzf','--layout=reverse','--height=-1','--min-height=1','--border=rounded','--no-multi',
           '--delimiter=\t','--with-nth=2..','--prompt=Filter > ',
           '--header='+clean(title)+' | Enter select · Esc back','--bind=ctrl-c:print(__QUIT__)+accept']
    if initial:
        cmd.extend(['--sync',f'--bind=load:pos({initial+1})'])
    env = dict(os.environ,FZF_DEFAULT_OPTS='',FZF_DEFAULT_OPTS_FILE='')
    result = subprocess.run(cmd,input=data,text=True,stdout=subprocess.PIPE,env=env)
    redraw()
    if result.stdout.startswith('__QUIT__'):
        raise KeyboardInterrupt
    if result.returncode in (1,130):
        return None
    if result.returncode:
        raise RuntimeError('fzf failed')
    return rows[int(result.stdout.split('\t',1)[0])]

def release_label(r):
    quality = f'{r.height}p' if r.height else '?'
    pack = ' [pack]' if r.kind=='pack' else ''
    return f'{quality:5} {r.seeds:4} seeds  {r.size/2**30:5.1f} GiB  {r.source:5}{pack} {r.title}'

def tag(s,e):
    return f'S{s:02d}E{e:02d}'

def notice(text):
    redraw()
    hint = diag.hint()
    message = clean(text.removesuffix(hint))+hint if hint and text.endswith(hint) else clean(text)
    input(message+' · Enter to go back ')

def failure(exc, suffix=''):
    diag.event('ui.failure', error=exc)
    return clean(diag.redact(str(exc)))+suffix+diag.hint()


def lookup(fn, arg):
    start = diag.monotonic()
    try:
        rows = fn(arg)
    except Exception as exc:
        diag.event('catalog.failure', error=exc, ms=diag.elapsed(start))
        raise
    diag.event('catalog.loaded', results=len(rows), ms=diag.elapsed(start))
    return rows


def screen(db,show,eps,index):
    while True:
        s,e,episode = eps[index]
        history.save_selection(db,show['id'],s,e)
        title = clean(show['name'])+' / '+tag(s,e)
        print(title+' · searching indexes...',flush=True)
        try:
            rows,errors = sources.search(show,s,e)
        except ValueError as exc:
            return notice(failure(exc))
        warn = ' · unavailable: '+', '.join(errors)+diag.hint() if errors else ''
        if not rows:
            notice('No verified matches'+warn)
            return
        while True:
            r = pick('P2P shares your IP and uploads'+warn+' · '+title,rows,release_label)
            if r is None:
                return
            try:
                done = playback.play(db,show,s,e,r,episode=episode)
                break
            except (OSError,RuntimeError,ValueError) as exc:
                notice(failure(exc,' · try another release'))
        if not done or index+1 == len(eps):
            return
        index += 1
        action = 'Next '+tag(*eps[index][:2])
        if pick(title+' finished',[action,'Back']) != action:
            return

def episode_label(item,progress):
    s,e,name = item
    marker = '*' if progress.get(e) else '~' if e in progress else ' '
    return f'{marker} {tag(s,e)}  {name}'

def browse(db,show,resume=None):
    redraw()
    eps = lookup(catalog.episodes, show['id'])
    if not eps:
        return notice('No released numbered episodes')
    if resume:
        for i,item in enumerate(eps):
            if item[:2] == resume:
                return screen(db,show,eps,i)
        return notice('Episode no longer listed')
    seasons = sorted({x[0] for x in eps})
    while True:
        saved = history.last_selection(db,show['id'])
        start = seasons.index(saved[0]) if saved and saved[0] in seasons else 0
        season = pick(show['name'],seasons,lambda n:f'Season {n}',initial=start)
        if season is None:
            return
        ids = [i for i,item in enumerate(eps) if item[0]==season]
        while True:
            saved = history.last_selection(db,show['id'])
            start = next((n for n,i in enumerate(ids) if eps[i][:2] == saved),0)
            progress = history.season_progress(db,show['id'],season)
            index = pick(f"{show['name']} / Season {season} · * watched · ~ in progress",ids,
                         lambda i:episode_label(eps[i],progress),initial=start)
            if index is None:
                break
            screen(db,show,eps,index)

import argparse

def home(db,initial=''):
    while True:
        try:
            action = 'Search' if initial else pick('ser-cli · TVmaze',['Search','Continue watching','Airing today'])
            if action is None:
                return
            if action=='Continue watching':
                rows = history.recent(db)
                if not rows:
                    notice('No unfinished episodes')
                    continue
                row = pick(action,rows,lambda r:f"{r[0]['name']} {tag(r[1],r[2])} · {r[3]}s")
                if row:
                    browse(db,row[0],row[1:3])
                continue
            query = None
            if action=='Search':
                query = initial or input('Search series: ').strip()
                initial = ''
                if not query:
                    continue
            redraw()
            rows = lookup(catalog.shows, query)
            if not rows:
                notice('No shows found')
                continue
            while True:
                show = pick(query or 'Airing today · US',rows,
                            lambda r:f"{r['name']} ({(r.get('premiered') or '????')[:4]}) · #{r['id']}")
                if show is None:
                    break
                browse(db,show)
        except (OSError,ValueError,HTTPException) as exc:
            notice(f'Could not load data: {failure(exc)}')

def main():
    parser = argparse.ArgumentParser(prog='ser-cli',description='Series search and P2P playback · TVmaze')
    parser.add_argument('query',nargs='*')
    args = parser.parse_args()
    start = diag.monotonic()
    diag.start()
    status = 1
    try:
        try:
            settings.current = settings.load()
        except ValueError as exc:
            print(failure(exc),file=sys.stderr)
            return 1
        diag.event('startup.settings', ms=diag.elapsed(start))
        opened = diag.monotonic()
        with closing(history.history()) as db, fullscreen():
            diag.event('startup.ready', history_ms=diag.elapsed(opened), total_ms=diag.elapsed(start))
            home(db,' '.join(args.query).strip())
    except (KeyboardInterrupt,EOFError):
        status = 130
        return status
    except (RuntimeError,sqlite3.Error,OSError) as exc:
        print(failure(exc),file=sys.stderr)
        return 1
    else:
        status = 0
    finally:
        diag.event('ui.shutdown', status=status, failed=status==1)
        diag.finish()
    return status
