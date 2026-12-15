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
