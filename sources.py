import re

MAX_TITLE = 512

def words(text):
    return ' '.join(re.findall(r'[^\W_]+', text.casefold()))

def match(label, show, s, e):
    if len(label) > MAX_TITLE:
        return None
    text = words(label)
    if 'sample' in text.split() or re.search(r'(?i)[se]\d+\s*[-–—+]\s*\d+\b', label):
        return None
    name = words(show['name'])
    year = (show.get('premiered') or '')[:4]
    prefixes = {name, f'{name} {year}'} if year else {name}
    hit = re.search(r'\bs(\d+)(?:e(\d+))?\b', text)
    if not hit or text[:hit.start()].strip() not in prefixes or int(hit[1]) != s:
        return None
    if re.search(r'\b(?:[se]\d+|\d+x\d+)', text[hit.end():]):
        return None
    if hit[2] is None:
        return 'pack'
    return 'episode' if int(hit[2]) == e else None
