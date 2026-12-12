"""Isolated HTTP import, deduplication, playback and metadata smoke test."""
import io
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile
import unittest
import wave
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('scipy') and importlib.util.find_spec('multipart'),
                     'Install SciPy and python-multipart for the HTTP smoke test')
@unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg is required for integration smoke')
class ApiTests(unittest.TestCase):
    def test_import_correct_select_and_play(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'MIXMASTER_DATA_DIR': tmp}):
            from fastapi.testclient import TestClient
            from app import app

            def wav(sample):
                buffer = io.BytesIO()
                with wave.open(buffer, 'wb') as output:
                    output.setparams((1, 2, 22050, 0, 'NONE', ''))
                    output.writeframes(sample.to_bytes(2, 'little', signed=True) * 22050)
                return buffer.getvalue()

            client = TestClient(app)
            with tempfile.TemporaryDirectory() as watched:
                response = client.put('/settings/watched-folders', json={'path': watched})
                self.assertEqual(response.status_code, 200, response.text)
                folder = response.json()['folders'][0]
                self.assertTrue(folder['enabled'])
                response = client.put('/settings/watched-folders',
                                      json={'path': folder['path'], 'enabled': False})
                self.assertFalse(response.json()['folders'][0]['enabled'])
                response = client.delete('/settings/watched-folders', params={'path': folder['path']})
                self.assertEqual(response.json()['folders'], [])
            self.assertEqual(client.get('/station/status').json()['decks'], [None, None])
            self.assertEqual(client.get('/station/listen', params={'quality': 'unknown'}).status_code, 422)
            self.assertTrue(client.get('/health').json()['ffmpeg'])
            ids = []
            for index, sample in enumerate((42, 64)):
                response = client.post('/upload', files={'file': (f'tone{index}.wav', wav(sample))})
                self.assertEqual(response.status_code, 200, response.text)
                ident = response.json()['id']
                ids.append(ident)
                self.assertEqual(client.put(f'/tracks/{ident}/correction', json={
                    'bpm': 124 + index, 'beats': [0, .48], 'musical_key': 'C:maj',
                }).status_code, 200)
                self.assertEqual(client.get(f'/audio/{ident}').content, wav(sample))
            pending = client.get('/station/queue').json()
            added = client.put('/station/queue', json={
                'revision': pending['revision'], 'action': 'append', 'track': ids[0],
            })
            self.assertEqual(added.status_code, 200, added.text)
            queue = added.json()
            moved = client.put('/station/queue', json={
                'revision': queue['revision'], 'action': 'next', 'track': ids[1],
            })
            self.assertEqual(moved.status_code, 200, moved.text)
            self.assertEqual([item['id'] for item in moved.json()['items']], list(reversed(ids)))
            stale = client.put('/station/queue', json={
                'revision': queue['revision'], 'action': 'remove', 'track': ids[0],
            })
            self.assertEqual(stale.status_code, 409)
            duplicate = client.post('/upload', files={'file': ('same.wav', wav(42))}).json()
            self.assertEqual(duplicate, {'id': ids[0], 'duplicate': True})
            self.assertEqual(client.get(f'/next/{ids[0]}').json()['track']['id'], ids[1])
            self.assertEqual(client.put(f'/tracks/{ids[1]}/genre', json={'genre': 'House'}).status_code, 200)
            self.assertEqual(client.get(f'/next/{ids[0]}', params={
                'genre': 'house', 'musical_key': 'C:maj',
            }).json()['track']['id'], ids[1])
            self.assertEqual(client.get(f'/next/{ids[0]}', params={'genre': 'Techno'}).status_code, 404)
            self.assertEqual(client.put('/playlist', json={
                'name': 'House set', 'low': 120, 'high': 130,
                'genre': 'House', 'musical_key': 'C:maj',
            }).status_code, 200)
            house_set = next(rule for rule in client.get('/playlists').json() if rule['name'] == 'House set')
            self.assertEqual(house_set['genre'], 'House')
            preview_url = f'/tracks/{ids[0]}/transition-preview/{ids[1]}'
            preview = client.get(preview_url, params={'position': 0, 'duration': 1})
            self.assertEqual(preview.status_code, 200, preview.text if not preview.is_success else '')
            self.assertEqual(preview.headers['content-type'], 'audio/wav')
            with wave.open(io.BytesIO(preview.content)) as output:
                self.assertEqual(output.getnchannels(), 2)
                self.assertEqual(output.getframerate(), 44100)
                self.assertGreater(output.getnframes(), 0)
            self.assertEqual(client.get(preview_url, params={
                'position': 1, 'duration': 1,
            }).status_code, 422)
            self.assertEqual(client.get('/backup').content[:16], b'SQLite format 3\x00')
            self.assertEqual(len(list((Path(tmp) / 'music').glob('*.wav'))), 2)
