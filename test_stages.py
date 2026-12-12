"""Synthetic checks for the features added in the staged development build."""
from contextlib import closing
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest
import wave
from zipfile import ZipFile

import numpy as np

from apple_library import favourite_song_ids, match_local_track
from creative import aligned_wordplay, detect_phrase_starts
from creative_render import MODES, arrange, wave_bytes
from recovery import archive_library


class StageTests(unittest.TestCase):
    def test_all_creative_modes_export_stereo(self):
        beat = 100
        time = np.arange(beat * 32)
        left = np.column_stack([.1 * np.sin(time * .14)] * 2).astype('float32')
        right = np.column_stack([.2 * np.sin(time * .29)] * 2).astype('float32')
        for mode in MODES:
            with self.subTest(mode=mode):
                audio = arrange(mode, left, right, beat, 1000, (left, right, left, right))
                self.assertTrue(np.all(np.isfinite(audio)))
                self.assertLessEqual(np.max(np.abs(audio)), .981)
                with wave.open(io.BytesIO(wave_bytes(audio, 1000))) as result:
                    self.assertEqual(result.getnchannels(), 2)
                    self.assertEqual(result.getnframes(), len(audio))

    def test_phrase_change_and_misaligned_related_onsets(self):
        beats = [index / 2 for index in range(64)]
        self.assertIn(16, detect_phrase_starts(beats, [1] * 32 + [5] * 32, 0))
        hits = [{'out': 2, 'in': 2.3, 'word': 'dance → groove', 'related': True}]
        self.assertEqual(aligned_wordplay(hits, 0, 1, 0, 6, 0, 1), (2, 2.3, 'dance → groove'))
        self.assertIsNone(aligned_wordplay(hits, 0, 1, 0, 6, 0, 1, max_shift=.2))

    def test_favourites_and_unambiguous_local_files(self):
        song = {'id': '1', 'attributes': {'name': 'Midnight', 'artistName': 'Artist'}}
        snapshot = {'songs': [song], 'playlists': [
            {'attributes': {'name': 'Favourite Songs'}, 'tracks': [song]},
        ]}
        self.assertEqual(favourite_song_ids(snapshot), {'1'})
        exact = {'id': 'first', 'name': 'Artist - Midnight.wav'}
        self.assertEqual(match_local_track(song, [exact]), 'first')
        self.assertIsNone(match_local_track(song, [exact, dict(exact, id='second')]))

    def test_backup_contains_database_and_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'music').mkdir()
            (root / 'music' / 'track.wav').write_bytes(b'audio')
            database = root / 'library.db'
            with closing(sqlite3.connect(database)) as connection:
                connection.execute('CREATE TABLE tracks (id TEXT)')
            destination = root / 'saved.zip'
            self.assertEqual(archive_library(database, root, destination), destination.resolve())
            with ZipFile(destination) as backup:
                self.assertIsNone(backup.testzip())
                self.assertEqual(backup.read('music/track.wav'), b'audio')
                self.assertIn('library.db', backup.namelist())
            with self.assertRaises(FileExistsError):
                archive_library(database, root, destination)


class FollowUpTests(unittest.TestCase):
    def test_jobs_are_deduplicated_and_recovered_after_restart(self):
        from durable_jobs import DurableJobs

        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / 'jobs.db'
            jobs = DurableJobs(database)
            first = jobs.enqueue('arrangement', {'mode': 'tone-play', 'outgoing': 'test'})
            self.assertEqual(first, jobs.enqueue('arrangement', {'outgoing': 'test', 'mode': 'tone-play'}))
            self.assertEqual(jobs.claim()[0], first)
            jobs = DurableJobs(database)
            jobs.recover()
            self.assertEqual(jobs.claim()[0], first)
            jobs.finish(first)
            self.assertEqual(jobs.status(first)['status'], 'ready')
            self.assertIsNone(jobs.claim())

    def test_genre_classifier_declines_ambiguous_examples(self):
        from genre import classify

        examples = [('House', '[0.1,0.2]'), ('House', '[0.11,0.21]'),
                    ('Hip Hop', '[0.7,0.8]'), ('Hip Hop', '[0.71,0.81]')]
        self.assertEqual(classify([.09, .22], examples), 'House')
        self.assertIsNone(classify([.4, .5], examples))

    def test_external_backup_is_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            linked = root / 'external.wav'
            linked.write_bytes(b'linked content')
            database = root / 'library.db'
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute('CREATE TABLE tracks(id TEXT, path TEXT)')
                connection.execute('INSERT INTO tracks VALUES (?,?)', ('track', str(linked)))
            destination = archive_library(database, root, root / 'backup.zip')
            with ZipFile(destination) as backup:
                member = 'linked/track/external.wav'
                self.assertEqual(backup.read(member), b'linked content')
                copied = Path(backup.extract('library.db', root / 'restored'))
            with closing(sqlite3.connect(copied)) as connection:
                self.assertEqual(connection.execute('SELECT path FROM tracks').fetchone()[0], member)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute('SELECT path FROM tracks').fetchone()[0], str(linked))

    def test_phrase_matching_uses_context_and_timestamps(self):
        from creative import lyric_phrase_matches

        left = [{'start': 2, 'text': 'Dance tonight'}]
        right = [{'start': 3, 'text': 'Groove at midnight'}]
        self.assertEqual(lyric_phrase_matches(left, right)[0]['in'], 3)
        self.assertEqual(lyric_phrase_matches(left, [{'start': 1, 'text': 'Stop running'}]), [])

    def test_update_staging_checks_signature_and_payload(self):
        import hashlib
        import json
        import platform
        import shutil
        import subprocess
        from unittest.mock import patch
        from updates import stage_release

        if not shutil.which('openssl'):
            self.skipTest('OpenSSL is unavailable')
        data = b'mixmaster fixture'
        target = f'{platform.system().lower()}-{platform.machine().lower()}'
        release = {'version': '1.0.1', 'artifacts': {target: {
            'file': 'MixMaster.zip', 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
        }}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key, public, manifest, signature = (root / name for name in ('key', 'pub', 'release', 'sig'))
            manifest.write_text(json.dumps(release))
            for command in (
                ['genpkey', '-algorithm', 'RSA', '-out', str(key)],
                ['pkey', '-in', str(key), '-pubout', '-out', str(public)],
                ['dgst', '-sha256', '-sign', str(key), '-out', str(signature), str(manifest)],
            ):
                subprocess.run(['openssl', *command], check=True, capture_output=True)

            payload = {'manifest.json': manifest.read_bytes(), 'manifest.json.sig': signature.read_bytes(),
                       'MixMaster.zip': data}

            def fixture(url, out, limit):
                content = payload[url.rsplit('/', 1)[-1]]
                out.write_bytes(content)
                return len(content), hashlib.sha256(content).hexdigest()

            url = 'https://releases.example.org/manifest.json'
            with patch('updates.download', side_effect=fixture):
                self.assertEqual(stage_release(url, public, '1.0.0', root / 'valid').read_bytes(), data)
                self.assertIsNone(stage_release(url, public, '1.0.1', root / 'valid'))
                payload['MixMaster.zip'] = b'changed'
                with self.assertRaisesRegex(ValueError, 'signed manifest'):
                    stage_release(url, public, '1.0.0', root / 'invalid')
                payload['manifest.json'] = b'{}'
                with self.assertRaisesRegex(ValueError, 'signature'):
                    stage_release(url, public, '1.0.0', root / 'invalid')
