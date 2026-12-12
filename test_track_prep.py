import json
import unittest

from creative import plan
from track_prep import suggest_markers, validate_preparation


class TrackPreparationTest(unittest.TestCase):
    def test_planner_uses_prepared_mix_in_and_out(self):
        old = {'bpm':120, 'preparation':json.dumps({'markers':{'mix_out':42}})}
        new = {'bpm':120, 'preparation':json.dumps({'markers':{'mix_in':8}})}
        timing = plan(old, new, 5, 70, rate=1.05, outgoing_cue=10)
        self.assertAlmostEqual(timing['start'], (42 - 10) / 1.05)
        self.assertEqual(timing['cue'], 8)
        self.assertLess(plan(old, new, 5, 70, quick=True)['start'], 42)
        self.assertGreaterEqual(plan(old, new, 50, 70)['start'], 50)

    def test_suggests_a_drop_only_with_an_energy_rise_and_vocal_with_timestamps(self):
        energy = [.2] * 24 + [.8] * 24 + [.4] * 32
        result = suggest_markers(40, list(range(40)), [0,12,24,32], energy, 3.125)
        self.assertEqual(result['drop'], 12)
        self.assertEqual(result['vocal'], 3.125)
        self.assertEqual(result['mix_out'], 32)
        self.assertNotIn('drop', suggest_markers(40, [], [0,12,24], [.5]*80))

    def test_rejects_invalid_cues_and_loops(self):
        validate_preparation({'intro':0,'mix_out':38}, [{'name':' Chorus ', 'start':12., 'end':16.}], 40)
        with self.assertRaises(ValueError):
            validate_preparation({'mix_in':40}, [], 40)
        with self.assertRaises(ValueError):
            validate_preparation({}, [{'name':'Chorus','start':30.,'end':22.}], 40)
