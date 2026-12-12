import unittest

import numpy as np

from signal_levels import PeakLimiter, gain_from_db, stereo_peak


class SignalLevelsTest(unittest.TestCase):
    def test_limiter_caps_stereo_peak_without_changing_balance(self):
        limiter = PeakLimiter(48000)
        audio = np.array([[2., .5], [-2., -.5]], dtype=np.float32)
        output = limiter.process(audio, float(max(stereo_peak(audio))), True)
        self.assertAlmostEqual(float(stereo_peak(output)[0]), gain_from_db(-1))
        self.assertAlmostEqual(float(output[0, 1] / output[0, 0]), .25)
        self.assertGreater(limiter.reduction_db, 6)

    def test_release_stays_below_ceiling_and_bypass_resets(self):
        limiter = PeakLimiter(48000)
        limiter.process(np.ones((1000, 2)) * 2, 2, True)
        quiet = np.full((18000, 2), .4)
        output = limiter.process(quiet, .4, True)
        self.assertLess(output[0, 0], output[-1, 0])
        self.assertLessEqual(float(stereo_peak(output)[0]), .4)
        self.assertIs(limiter.process(quiet, .4, False), quiet)
        self.assertEqual(limiter.reduction_db, 0)

    def test_silence_and_unlimited_signal(self):
        limiter = PeakLimiter(48000)
        silence = np.zeros((100, 2))
        self.assertEqual(stereo_peak(silence).tolist(), [0, 0])
        self.assertIs(limiter.process(silence, 0, True), silence)
