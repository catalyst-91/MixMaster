import unittest
from unittest.mock import patch

from track_metadata import from_filename, match_request, read_metadata


class TrackMetadataTest(unittest.TestCase):
    def test_tag_priority_and_partial_filename_fallback(self):
        with patch('track_metadata.subprocess.check_output', return_value=b'{"format":{"tags":{"TITLE":"One More Time","ARTIST":"Daft Punk"}}}'):
            self.assertEqual(read_metadata('a.mp3','Wrong - Source (Club Edit).mp3'),
                             {'title':'One More Time','artist':'Daft Punk','remix':'Club Edit'})

    def test_artists_and_versions_from_encoded_names(self):
        self.assertEqual(from_filename('Tsunami%20%28Radio%20Edit%29%20-%20DVBBS%20-%20SoundLoadMate.com.mp3'),
                         {'title':'Tsunami','artist':'DVBBS','remix':'Radio Edit'})
        self.assertEqual(from_filename('99 Luftballons.mp3')['title'], '99 Luftballons')

    def test_request_ranks_exact_and_close_but_rejects_unrelated(self):
        tracks = [
            {'id':'a','name':'Daft Punk - One More Time.mp3'},
            {'id':'b','name':'Daft Punk - One More Time (Club Edit).mp3'},
            {'id':'c','name':'Underworld - Born Slippy.mp3'},
        ]
        self.assertEqual(match_request('one more tiem', tracks)[0]['id'], 'a')
        self.assertEqual(match_request('one more time club edit', tracks)[0]['id'], 'b')
        self.assertEqual(match_request('a totally unrelated request', tracks), [])
