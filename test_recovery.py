from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from contextlib import closing

from recovery import rotate_snapshot


class RecoveryTests(unittest.TestCase):
    def test_snapshot_contains_committed_data_and_is_idempotent(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            live = root / 'library.db'
            with closing(sqlite3.connect(live)) as source, source:
                source.execute('CREATE TABLE tracks (name TEXT)')
                source.execute("INSERT INTO tracks VALUES ('Demo')")
            destination = rotate_snapshot(live, root / 'backups')
            self.assertEqual(destination, rotate_snapshot(live, root / 'backups'))
            with closing(sqlite3.connect(destination)) as snapshot:
                self.assertEqual(snapshot.execute('SELECT name FROM tracks').fetchone()[0], 'Demo')
