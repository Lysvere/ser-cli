import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = 'https://api.tvmaze.com'

def fetch(url):
    req = Request(url, headers={'User-Agent': 'ser-cli/0.1', 'Accept': 'application/json'})
    with urlopen(req, timeout=8) as response:
        data = response.read(4000001)
    if len(data) > 4000000:
        raise ValueError('response too large')
    return json.loads(data)

def shows(query, get=fetch):
    path = '/schedule?country=US' if query is None else '/search/shows?' + urlencode({'q': query})
    rows = get(BASE + path)
    if not isinstance(rows, list):
        raise ValueError('invalid TVmaze response')
    return list({r['show']['id']: r['show'] for r in rows
                 if isinstance(r, dict) and isinstance(r.get('show'), dict)
                 and r['show'].get('id') and r['show'].get('name')}.values())
