import unittest,numpy as np
from performance import transition
class Performance(unittest.TestCase):
 def test_bass_swap(self):
  a=np.ones((4410,2),np.float32)*.2;b=-a
  for mode in ('club','background','festival','workout'):
   x=transition(a,b,mode);self.assertEqual(x.shape,a.shape);self.assertTrue(np.isfinite(x).all());self.assertLessEqual(abs(x).max(),.981)
 def test_empty(self):self.assertEqual(len(transition(np.empty((0,2)),np.zeros((4,2)))),0)
