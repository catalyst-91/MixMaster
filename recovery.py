"""SQLite database snapshots usable while the station is running."""
from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
import tempfile


def rotate_snapshot(database: Path, directory: Path, retain=7):
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / (date.today().isoformat() + '.db')
    if destination.exists():
        return destination
    with tempfile.NamedTemporaryFile(dir=directory, suffix='.tmp', delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(temporary)) as target:
            source.backup(target)
            if target.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise sqlite3.DatabaseError('Backup integrity check failed')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    for stale in sorted(directory.glob('????-??-??.db'), reverse=True)[retain:]:
        stale.unlink(missing_ok=True)
    return destination


def archive_library(database, media_root, destination, extra_media=()):
    """Create a portable ZIP from a SQLite snapshot and a stopped library."""
    from zipfile import ZIP_STORED, ZipFile

    database, media_root, destination = map(Path, (database, media_root, destination))
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as build:
        build = Path(build)
        snapshot = build / 'library.db'
        package = build / 'backup.zip'
        with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as source:
            with closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
                if target.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise sqlite3.DatabaseError('Backup integrity check failed')
        linked = []
        with closing(sqlite3.connect(snapshot)) as portable, portable:
            table = portable.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tracks'"
            ).fetchone()
            if table and {'id', 'path'} <= {row[1] for row in portable.execute('PRAGMA table_info(tracks)')}:
                for ident, stored in portable.execute('SELECT id, path FROM tracks').fetchall():
                    source = Path(stored)
                    filename = stored.replace(chr(92), '/').rsplit('/', 1)[-1]
                    member = Path('linked') / str(ident) / filename
                    if (len(member.parts) != 3 or member.parts[0] != 'linked'
                            or any(part in ('.', '..') for part in member.parts)):
                        raise ValueError('Invalid linked media path in library database')
                    if source.parts[:2] == ('linked', str(ident)) and len(source.parts) == 3:
                        source = media_root / source
                    elif (media_root / 'music' / filename).is_file():
                        continue
                    if not source.is_file():
                        raise FileNotFoundError(f'Linked track is unavailable: {source}')
                    linked.append((source, member.as_posix()))
                    portable.execute('UPDATE tracks SET path=? WHERE id=?', (member.as_posix(), ident))
        with ZipFile(package, 'w', ZIP_STORED, allowZip64=True) as output:
            output.write(snapshot, 'library.db')
            stored = {'library.db'}
            for folder in ('music', 'stems', 'recordings', 'inbox', 'models', 'arrangements'):
                for path in sorted((media_root / folder).rglob('*')):
                    if path.is_file():
                        name = path.relative_to(media_root).as_posix()
                        output.write(path, name)
                        stored.add(name)
            for source, member in linked:
                output.write(source, member)
            apple = media_root / 'apple-library.json'
            if apple.is_file():
                output.write(apple, apple.name)
            for path in extra_media:
                path = Path(path)
                name = 'music/' + path.name
                if name not in stored:
                    output.write(path, name)
                    stored.add(name)
        with ZipFile(package) as archive:
            damaged = archive.testzip()
            if damaged:
                raise OSError(f'Backup member failed CRC verification: {damaged}')
        # A hard link creates the final name atomically and never overwrites it.
        import os
        os.link(package, destination)
    return destination


if __name__ == '__main__':
    import argparse
    from paths import DATA

    parser = argparse.ArgumentParser(description='Archive a stopped MixMaster library')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(archive_library(DATA / 'library.db', DATA, args.output))
