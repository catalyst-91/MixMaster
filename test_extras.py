import unittest,numpy as np
from extras import effect,lyric_matches
class Extras(unittest.TestCase):
 def test_effects(self):
  a=np.ones((5000,2),np.float32)*.2
  for k in ['echo','reverb','filter','roll','loop']:self.assertEqual(effect(a,k).shape,a.shape)
 def test_words(self):
  a=[{'words':[{'word':'Dance','start':1}]}];b=[{'words':[{'word':'dance','start':2}]}];self.assertEqual(lyric_matches(a,b),[{'word':'dance','out':1.,'in':2.}])
