"""Read-only Apple Music metadata synchronisation using authorised tokens."""
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


ORIGIN = 'https://api.music.apple.com'


def fetch_pages(endpoint, developer_token, user_token):
    page = endpoint
    seen = set()
    while page:
        parts = urlsplit(page)
        if (parts.scheme or parts.netloc or not parts.path.startswith('/v1/me/library/')
                or page in seen):
            raise ValueError('Invalid Apple Music pagination link')
        seen.add(page)
        request = Request(ORIGIN + page, headers={
            'Authorization': 'Bearer ' + developer_token,
            'Music-User-Token': user_token,
        })
        with urlopen(request, timeout=30) as response:
            document = json.load(response)
        yield from document.get('data', [])
        page = document.get('next')


def sync():
    from paths import DATA
    developer = os.environ['APPLE_MUSIC_DEVELOPER_TOKEN']
    user = os.environ['APPLE_MUSIC_USER_TOKEN']
    songs = list(fetch_pages('/v1/me/library/songs', developer, user))
    playlists = list(fetch_pages('/v1/me/library/playlists', developer, user))
    for playlist in playlists:
        from urllib.parse import quote
        path = '/v1/me/library/playlists/' + quote(playlist['id'], safe='') + '/tracks'
        playlist['tracks'] = list(fetch_pages(path, developer, user))
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=DATA, delete=False) as output:
        temporary = Path(output.name)
        json.dump({'songs': songs, 'playlists': playlists}, output, ensure_ascii=False)
    try:
        temporary.replace(DATA / 'apple-library.json')
    finally:
        temporary.unlink(missing_ok=True)
    return len(songs), len(playlists)


if __name__ == '__main__':
    from urllib.error import HTTPError, URLError
    try:
        songs, playlists = sync()
    except KeyError:
        raise SystemExit('Set both Apple Music tokens before syncing.') from None
    except HTTPError as error:
        raise SystemExit(f'Apple Music returned HTTP {error.code}. Check account permissions.') from None
    except URLError:
        raise SystemExit('Apple Music could not be reached.') from None
    print(f'Synced {songs} songs and {playlists} playlists.')


def favourite_song_ids(snapshot):
    """Read favourite flags and the synced Favourite Songs playlist."""
    favourite_labels = {'favorite songs', 'favourite songs', 'favorites', 'favourites'}
    ids = {str(song['id']) for song in snapshot.get('songs', [])
           if song.get('id') and song.get('attributes', {}).get('isFavorite') is True}
    for playlist in snapshot.get('playlists', []):
        name = playlist.get('attributes', {}).get('name', '').strip().casefold()
        if name in favourite_labels:
            ids.update(str(track['id']) for track in playlist.get('tracks', []) if track.get('id'))
    return ids


def match_local_track(apple_song, local_tracks):
    """Match labelled files conservatively and leave ambiguous matches unresolved."""
    import re
    import unicodedata

    def normalize(name):
        normalized = unicodedata.normalize('NFKD', name.casefold())
        return ' '.join(re.findall(r'[^\W_]+', normalized))

    attributes = apple_song.get('attributes', {})
    title = normalize(attributes.get('name') or '')
    artist = normalize(attributes.get('artistName') or '')
    if not title:
        return None
    title_only, attributed = [], []
    for track in local_tracks:
        name = normalize(Path(track['name']).stem)
        if artist and name in (artist + ' ' + title, title + ' ' + artist):
            attributed.append(track['id'])
        elif name == title:
            title_only.append(track['id'])
    matches = attributed or title_only
    return matches[0] if len(matches) == 1 else None
