import os, subprocess, sys, sqlite3
from contextlib import closing
from http.client import HTTPException
import catalog, sources, watch

def clean(value):
    return ''.join(c if c.isprintable() else ' ' for c in str(value))[:240]

def pick(title,rows,label=str):
    if not rows:
        return None
    data = ''.join(f'{i}\t{clean(label(row))}\n' for i,row in enumerate(rows))
    cmd = ['fzf','--layout=reverse','--height=85%','--border=rounded','--no-multi',
           '--delimiter=\t','--with-nth=2..','--prompt=Filter > ',
           '--header='+clean(title)+' | Enter select · Esc back','--bind=ctrl-c:print(__QUIT__)+accept']
    env = dict(os.environ,FZF_DEFAULT_OPTS='',FZF_DEFAULT_OPTS_FILE='')
    result = subprocess.run(cmd,input=data,text=True,stdout=subprocess.PIPE,env=env)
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
    input(clean(text)+' · Enter to go back ')

def screen(db,show,eps,index):
    while True:
        s,e,_ = eps[index]
        title = clean(show['name'])+' / '+tag(s,e)
        print(title+' · searching indexes...',flush=True)
        try:
            rows,errors = sources.search(show,s,e)
        except ValueError as exc:
            return notice(str(exc))
        warn = ' · unavailable: '+', '.join(errors) if errors else ''
        if not rows:
            notice('No verified matches'+warn)
            return
        while True:
            r = pick('P2P shares your IP and uploads'+warn+' · '+title,rows,release_label)
            if r is None:
                return
            try:
                done = watch.play(db,show,s,e,r)
                break
            except (OSError,RuntimeError,ValueError) as exc:
                notice(str(exc)+' · try another release')
        if not done or index+1 == len(eps):
            return
        index += 1
        action = 'Next '+tag(*eps[index][:2])
        if pick(title+' finished',[action,'Back']) != action:
            return

def browse(db,show,resume=None):
    eps = catalog.episodes(show['id'])
    if not eps:
        return notice('No released numbered episodes')
    if resume:
        for i,item in enumerate(eps):
            if item[:2] == resume:
                return screen(db,show,eps,i)
        return notice('Episode no longer listed')
    while True:
        season = pick(show['name'],sorted({x[0] for x in eps}),lambda n:f'Season {n}')
        if season is None:
            return
        ids = [i for i,item in enumerate(eps) if item[0]==season]
        while True:
            index = pick(f"{show['name']} / Season {season}",ids,
                         lambda i:tag(*eps[i][:2])+'  '+eps[i][2])
            if index is None:
                break
            screen(db,show,eps,index)
