"""Local audio tags, filename inference and conservative request matching."""
from difflib import SequenceMatcher
import json
import re
import subprocess
import unicodedata
from urllib.parse import unquote

VERSION = re.compile(r'\b(remix|edit|bootleg|mashup|rework|mix|version|remaster|flip)\b', re.I)


def split_version(title):
    suffix = re.search(r'\s*[\[(]([^\])]+)[\])]\s*$', title)
    if suffix and VERSION.search(suffix[1]):
        return title[:suffix.start()].strip(), suffix[1].strip()
    return title, ''


def from_filename(filename):
    name = filename.replace(chr(92), '/').split('/')[-1]
    name = re.sub(r'\.(mp3|wav|flac|ogg|m4a)$', '', unquote(name), flags=re.I)
    name = re.sub(r'[_]+', ' ', name)
    name = re.sub(r'^\s*\d{1,3}(?:[.]\s+|\s*-\s+)', '', name)
    title_first = bool(re.search(r'SoundLoadMate\.com$', name, re.I))
    name = re.sub(r'\s*-\s*SoundLoadMate\.com\s*$', '', name, flags=re.I)
    parts = re.split(r'\s+[-–—]\s+', name.strip())
    artist, title = ('', parts[0]) if len(parts) == 1 else (parts[0], parts[1])
    title, version = split_version(title)
    # Some downloads repeat the artist after the track, before the site suffix.
    if len(parts) > 2:
        if normalize(parts[0]) == normalize(parts[-1]):
            artist = parts[-1]
        elif VERSION.search(parts[-1]):
            version = version or parts[-1]
        else:
            title, inferred = split_version(parts[0])
            artist, version = parts[1], inferred or version
    elif len(parts) == 2:
        first, inferred = split_version(parts[0])
        if title_first or inferred:
            title, artist, version = first, parts[1], inferred
    return {'title':title or name, 'artist':artist, 'remix':version}


def read_metadata(path, filename):
    inferred = from_filename(filename)
    try:
        result = subprocess.check_output(
            ['ffprobe','-v','error','-show_entries','format_tags:stream_tags','-of','json',str(path)], timeout=12)
        content = json.loads(result)
    except (OSError, ValueError, subprocess.SubprocessError):
        return inferred
    tags = {}
    for entry in [*content.get('streams', []), content.get('format', {})]:
        tags.update({re.sub(r'[^a-z]', '', key.lower()):str(value).strip()
                     for key,value in entry.get('tags', {}).items() if str(value).strip()})
    title, suffix = split_version(tags.get('title', inferred['title']))
    return {'title':title, 'artist':tags.get('artist') or tags.get('albumartist') or inferred['artist'],
            'remix':tags.get('remix') or tags.get('version') or tags.get('subtitle') or suffix or inferred['remix']}


def normalize(value):
    ascii_text = ''.join(ch for ch in unicodedata.normalize('NFKD', value.casefold())
                         if not unicodedata.combining(ch))
    return ' '.join(re.findall(r'[^\W_]+', ascii_text))


def match_request(query, tracks):
    query = normalize(query)
    if len(query) < 3:
        return []
    ranked = []
    for track in tracks:
        fallback = from_filename(track['name'])
        title, artist, remix = (normalize(track.get(key) or fallback[key]) for key in ('title','artist','remix'))
        forms = {title, f'{artist} {title}'.strip(), f'{title} {artist}'.strip(),
                 f'{artist} {title} {remix}'.strip(), f'{title} {remix}'.strip(),
                 f'{title} {artist} {remix}'.strip()}
        if artist:
            forms.add(artist)
        score = max(SequenceMatcher(None, query, candidate, autojunk=False).ratio() for candidate in forms)
        if score >= (.8 if len(query) >= 6 else 1):
            ranked.append((score, bool(remix), track))
    ranked.sort(key=lambda pair: (-pair[0], pair[1], pair[2]['name'].casefold()))
    return [dict(track, score=round(score, 3)) for score,_,track in ranked[:5]]
