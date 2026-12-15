from ser_cli import diagnostics as diag
import re

MAX_TITLE = 512

def words(text):
    return ' '.join(re.findall(r'[^\W_]+', text.casefold()))

# Standalone x264/x265 labels may follow HDR10; embedded 1x265 is still a tag.
_TAG = re.compile(r's\d+e\d+|\d+ *(?!\bx26[45]\b)x *\d+|'
                  r'\b(?:s(?:eason)? *\d+|e(?:p(?:isode)?)? *\d+)')
_DIMENSIONS = re.compile(r'\b(?:3840x2160|1920x1080|1280x720|720x480)\b')

def has_tag(text):
    return bool(_TAG.search(_DIMENSIONS.sub(' ',text)))

def conflicting_suffix(after):
    return has_tag(after) or re.match(r' +(?:(?:to|through|thru|and) +)?\d+\b',after)

def match(label, show, s, e):
    if len(label) > MAX_TITLE or 'sample' in label.casefold():
        return None
    text = words(label)
    name = words(show['name'])
    year = (show.get('premiered') or '')[:4]
    prefixes = {name, f'{name} {year}'} if year else {name}
    hit = re.search(r'\bs(\d+)(?:e(\d+))?\b', text)
    if not hit or text[:hit.start()].strip() not in prefixes or int(hit[1]) != s:
        return None
    if conflicting_suffix(text[hit.end():]):
        return None
    if hit[2] is None:
        return 'pack'
    return 'episode' if int(hit[2]) == e else None

from dataclasses import dataclass
from http.client import HTTPException
from urllib.parse import quote
from ser_cli.catalog import fetch

INDEX_ERRORS = (OSError, ValueError, HTTPException, RecursionError)

class PartialResults(ValueError):
    def __init__(self, rows):
        super().__init__('incomplete index results')
        self.rows = rows

@dataclass(frozen=True)
class Release:
    source: str
    title: str
    key: str
    seeds: int
    size: int
    height: int
    kind: str

def number(value):
    if isinstance(value, str) and re.fullmatch('[0-9]{1,19}', value):
        value = int(value)
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError('invalid index number')
    return value

def parse(rows, source, keys, show, s, e):
    if not isinstance(rows, list):
        raise ValueError('unexpected index response')
    result = []
    valid = False
    for row in rows:
        try:
            title, key, seeds, size = (row[k] for k in keys)
            seeds, size = number(seeds), number(size)
            if not isinstance(title,str) or len(title) > MAX_TITLE or not title.strip():
                continue
            if not re.fullmatch('[0-9a-fA-F]{40}',key) or not int(key,16) or not size:
                continue
            season = number(row.get('season',0))
            episode = number(row.get('episode',0))
        except (KeyError, TypeError, ValueError):
            continue
        valid = True
        kind = match(title,show,s,e)
        if not kind or season not in (0,s) or episode not in (0,e if kind == 'episode' else 0):
            continue
        q = re.search(r'(?i)\b(2160|1080|720|480)p\b', title.replace('_',' '))
        result.append(Release(source,title,key.lower(),seeds,size,int(q[1]) if q else 0,kind))
    if rows and not valid:
        raise ValueError('no valid index rows')
    return result

def eztv(show,s,e,get=fetch):
    external = show.get('externals')
    imdb = external.get('imdb') if isinstance(external,dict) else None
    if not isinstance(imdb,str) or not re.fullmatch(r'tt[0-9]{1,12}',imdb):
        return []
    out = []
    total = None
    try:
        for page in (1,2,3):
            data = get(f'https://eztvx.to/api/get-torrents?imdb_id={int(imdb[2:])}&limit=100&page={page}')
            if not isinstance(data,dict):
                raise ValueError('unexpected EZTV response')
            if 'torrents_count' in data:
                total = number(data['torrents_count'])
            rows = data.get('torrents', [] if total == 0 else None)
            if not isinstance(rows,list) or len(rows) > 100:
                raise ValueError('invalid EZTV page')
            offset = (page - 1) * 100
            if total is not None and total < offset + len(rows):
                raise ValueError('inconsistent EZTV count')
            out.extend(parse(rows,'EZTV',('title','hash','seeds','size_bytes'),show,s,e))
            if len(rows) < 100:
                if total is not None and total > offset + len(rows):
                    raise ValueError('truncated EZTV page')
                break
    except INDEX_ERRORS as exc:
        if out:
            raise PartialResults(out) from exc
        raise
    return out

def bay(show,s,e,get=fetch):
    q = quote(f"{show['name']} S{s:02d}",safe='')
    rows = get(f'https://apibay.org/q.php?q={q}&cat=200')
    match rows:
        case [{'name':'No results returned', 'info_hash':key}] if key == '0'*40:
            return []
    return parse(rows,'Bay',('name','info_hash','seeders','size'),show,s,e)

from ser_cli import settings
from concurrent.futures import ThreadPoolExecutor

def search(show,s,e,providers=None):
    if providers is None:
        enabled = settings.current.providers
        providers = {name:fn for name,fn in [('EZTV',eztv),('Bay',bay)] if name.lower() in enabled}
        if not providers:
            raise ValueError('No providers enabled. Set SER_CLI_PROVIDERS to authorized sources (eztv,bay).')

    def collect(name,fn):
        start = diag.monotonic()
        provider = name if name in ("EZTV","Bay") else "custom"
        rows = []
        try:
            rows.extend(fn(show,s,e))
        except PartialResults as exc:
            diag.event("provider.partial", provider=provider, error=exc.__cause__ or exc, results=len(exc.rows), ms=diag.elapsed(start))
            return exc.rows, True
        except INDEX_ERRORS as exc:
            diag.event("provider.failure", provider=provider, error=exc, ms=diag.elapsed(start))
            return rows, True
        diag.event("provider.loaded", provider=provider, results=len(rows), ms=diag.elapsed(start))
        return rows, False

    found, errors = {}, []
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {name:pool.submit(collect,name,fn) for name,fn in providers.items()}
        for name,job in jobs.items():
            rows, failed = job.result()
            if failed:
                errors.append(name)
            for row in rows:
                if row.key not in found or row.seeds > found[row.key].seeds:
                    found[row.key] = row
    order = (1080,720,2160,480,0)
    return sorted(found.values(),key=lambda r:(not r.seeds,order.index(r.height),
                  -r.seeds,r.kind == 'pack',r.size,r.key)), errors
