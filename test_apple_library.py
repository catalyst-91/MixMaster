import io
import json
import unittest
from unittest.mock import patch
from apple_library import fetch_pages


class AppleLibraryTests(unittest.TestCase):
    def test_pages_remain_on_apple_origin(self):
        page = '/v1/me/library/songs'
        def respond(request, timeout):
            self.assertEqual(request.get_header('Music-user-token'), 'test-user')
            self.assertEqual(request.host, 'api.music.apple.com')
            offset = '?' in request.full_url
            payload = {'data': [{'id': 'second' if offset else 'first'}]}
            if not offset:
                payload['next'] = page + '?offset=1'
            return io.BytesIO(json.dumps(payload).encode())
        with patch('apple_library.urlopen', side_effect=respond):
            self.assertEqual([x['id'] for x in fetch_pages(page, 'dev', 'test-user')],
                             ['first', 'second'])

    def test_absolute_page_rejected(self):
        with self.assertRaises(ValueError):
            list(fetch_pages('https://example.org/v1/me/library/songs', 'dev', 'user'))
