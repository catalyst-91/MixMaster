import unittest,json
from creative import estimate_downbeat, phrase_grid, plan
class Tests(unittest.TestCase):
 def test_sync(self):
  a={'bpm':120,'beats':json.dumps([i*.5 for i in range(100)]),'lyrics':'dance tonight'}
  b={'bpm':125,'beats':'[0.25,0.73]','lyrics':'dance forever'}
  p=plan(a,b,9,50);self.assertEqual(p['start'],16);self.assertAlmostEqual(p['rate'],.96);self.assertEqual(p['cue'],.25);self.assertEqual(p['shared_words'],['dance'])
 def test_fallback(self):
  p=plan({'bpm':100},{'bpm':150},5,30);self.assertEqual(p['rate'],1);self.assertEqual(p['technique'],'Smooth crossfade')
 def test_accents_infer_phase_and_ignore_ambiguous_bars(self):
  self.assertEqual(estimate_downbeat([1, 1, 4, 1] * 8), 2)
  self.assertIsNone(estimate_downbeat([1, 1, 1, 1] * 8))

 def test_phrase_phase_survives_cue_offset(self):
  track = {'bpm': 120, 'beats': json.dumps([i / 2 for i in range(80)]), 'downbeat_index': 2}
  self.assertEqual(phrase_grid(track, offset=3)[:2], [6, 14])
  move = plan(track, track, 4, 30, outgoing_cue=3)
  self.assertEqual(move['start'], 6)
  self.assertEqual(move['cue'], 1)

if __name__=='__main__':unittest.main()
