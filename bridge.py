import re


def bounds(header,size):
    if header is None:
        return 0,size-1
    m = re.fullmatch(r'bytes=(\d*)-(\d*)',header)
    if not m or not (m[1] or m[2]):
        raise ValueError('invalid range')
    start = int(m[1]) if m[1] else max(0,size-int(m[2]))
    end = min(size-1,int(m[2])) if m[1] and m[2] else size-1
    if not 0 <= start <= end:
        raise ValueError('unsatisfiable range')
    return start,end
