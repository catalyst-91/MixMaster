"""Stereo sample-peak monitoring and a linked safety limiter for the station."""
import math
import numpy as np


def gain_from_db(db):
    return 10 ** (db / 20)


def stereo_peak(samples):
    return np.max(np.abs(samples), axis=0) if len(samples) else np.zeros(2)


class PeakLimiter:
    def __init__(self, rate, ceiling_db=-1.0, release=.12):
        self.ceiling = gain_from_db(ceiling_db)
        self.release_samples = rate * release
        self.gain = 1.

    def process(self, samples, peak, enabled):
        if not enabled:
            self.gain = 1.
            return samples
        if not len(samples):
            return samples
        allowed = min(1., self.ceiling / max(peak, 1e-12))
        previous = min(self.gain, allowed)
        if previous == allowed:
            self.gain = allowed
            return samples if allowed == 1. else samples * allowed
        ramp = allowed + (previous - allowed) * np.exp(-np.arange(1, len(samples) + 1) / self.release_samples)
        self.gain = float(ramp[-1])
        return samples * ramp[:, None]

    @property
    def reduction_db(self):
        return max(0., -20 * math.log10(max(self.gain, 1e-12)))
