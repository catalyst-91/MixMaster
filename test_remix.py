import unittest,numpy as np
from remix import wordplay_cut,layer,waveform
class RemixTests(unittest.TestCase):
 def test_cut(self):
  a=np.ones((100,2),np.float32);b=-a
  x=wordplay_cut(a,b,.5,.2,100,.1)
  self.assertEqual(len(x),120);self.assertEqual(x[0,0],1);self.assertEqual(x[-1,0],-1)
 def test_layer(self):
  a=np.ones((100,2),np.float32)*.2
  self.assertTrue(np.allclose(layer(a,a,.5),.3))
 def test_wave(self):
  self.assertEqual(np.asarray(waveform(np.zeros((1000,2)),16)).shape,(3,16))
