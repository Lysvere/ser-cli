import re

MAX_TITLE = 512


def words(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


# Standalone x264/x265 labels may follow HDR10; embedded 1x265 is still a tag.
_TAG = re.compile(
    r"s\d+e\d+|\d+ *(?!\bx26[45]\b)x *\d+|"
    r"\b(?:s(?:eason)? *\d+|e(?:p(?:isode)?)? *\d+)"
)
_DIMENSIONS = re.compile(r"\b(?:3840x2160|1920x1080|1280x720|720x480)\b")


def has_tag(text):
    return bool(_TAG.search(_DIMENSIONS.sub(" ", text)))


def conflicting_suffix(after):
    return has_tag(after) or re.match(r" +(?:(?:to|through|thru|and) +)?\d+\b", after)


def match(label, show, s, e):
    if len(label) > MAX_TITLE or "sample" in label.casefold():
        return None
    text = words(label)
    name = words(show["name"])
    year = (show.get("premiered") or "")[:4]
    prefixes = {name, f"{name} {year}"} if year else {name}
    hit = re.search(r"\bs(\d+)(?:e(\d+))?\b", text)
    if not hit or text[: hit.start()].strip() not in prefixes or int(hit[1]) != s:
        return None
    if conflicting_suffix(text[hit.end() :]):
        return None
    if hit[2] is None:
        return "pack"
    return "episode" if int(hit[2]) == e else None
