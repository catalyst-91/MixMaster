import unittest

from creative import harmonic_cost, selection_cost, timed_wordplay


class HarmonyTests(unittest.TestCase):
    def test_related_keys(self):
        self.assertLess(harmonic_cost('C:maj', 'A:min'), harmonic_cost('C:maj', 'F#:maj'))
        self.assertLess(harmonic_cost('C:maj', 'G:maj'), harmonic_cost('C:maj', 'F#:maj'))
        self.assertGreater(harmonic_cost('', ''), harmonic_cost('C:maj', 'C:maj'))

    def test_selection_uses_harmony(self):
        source = dict(bpm=124, musical_key='C:maj')
        self.assertLess(selection_cost(source, dict(bpm=125, musical_key='A:min')),
                        selection_cost(source, dict(bpm=124, musical_key='F#:maj')))

    def test_word_alignment_after_offsets_and_tempo(self):
        matches = [{'out': 86, 'in': 10.5, 'word': 'dance'},
                   {'out': 85, 'in': 13, 'word': 'tonight'}]
        hit = timed_wordplay(matches, 20, 1.1, 58, 4, 8.5, 1)
        self.assertEqual(hit, (2, 'dance'))
        self.assertIsNone(timed_wordplay(matches, 20, 1.1, 42, 4, 8.5, 1))
