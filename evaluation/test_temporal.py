"""Known masks, repeated displays and unseen events for temporal accounting."""

import unittest

import numpy as np

from temporal_metrics import measure, pool, sequence
from temporal_scenes import FLASH, LENGTH, SCENES, scene


def release(leak, seconds, inspected=False):
    pixels = np.array([[0, 1, 2, 2]], np.uint8)
    mask = np.array([[True, False, True, not leak]])
    return dict(measure(pixels, mask), hold=seconds, inspected=inspected, tracked=0)


class TemporalTest(unittest.TestCase):
    def test_holds_and_repeated_releases(self):
        rows = [release(True, .4), release(True, .2), release(False, .1, True),
                release(True, .05)]
        stats = pool([sequence(rows, 2)])
        self.assertAlmostEqual(stats["longest_s"], .6)
        self.assertAlmostEqual(stats["mean_s"], .325)
        self.assertAlmostEqual(stats["time_rate"], .65 / .75)
        self.assertEqual(stats["flicker"], 2)
        self.assertEqual(stats["tracking_losses"], 3)
        self.assertEqual(stats["coverage"], 5 / 8)
        self.assertEqual(stats["excess_rate"], 4 / 9)
        self.assertEqual(stats["sensitive_rate"], .75)
        self.assertEqual(stats["event_rate"], 1)
        self.assertEqual(stats["never"], 1)

    def test_empty_and_clean(self):
        row = dict(measure(np.array([[1]]), np.array([[True]])),
                   hold=1, inspected=True, tracked=0)
        stats = pool([sequence([row], 0), sequence([], 1)])
        self.assertIsNone(stats["event_rate"])
        self.assertIsNone(stats["coverage"])
        self.assertEqual(stats["never"], 1)
        self.assertEqual(stats["wrong_rate"], 1)
        self.assertEqual(stats["output_rate"], 0)

    def test_separate_events_and_trials(self):
        row = dict(measure(np.array([[2, 3]]), np.array([[True, False]])),
                   hold=.25, inspected=True, tracked=0)
        stats = pool([sequence([row], 2)] * 3)
        self.assertEqual(stats["shown"], 6)
        self.assertEqual(stats["exposed"], 3)
        self.assertEqual(stats["longest_s"], .25)
        self.assertEqual(stats["episodes"], 3)

    def test_flash_boundaries_and_truth(self):
        for trial in range(3):
            for length in FLASH:
                start = SCENES.index(f"flash{length}") * LENGTH + 8 + trial
                for offset in (-1, 0, length - 1, length):
                    image, labels = scene(start + offset, trial)
                    self.assertEqual(bool((labels == 2).any()), 0 <= offset < length)
                    self.assertTrue(np.all(image[:, :, 0] > 0))

    def test_rotation_and_occlusion(self):
        def private(name, t):
            return scene(SCENES.index(name) * LENGTH + t + 8, 0)[1] == 2

        self.assertGreater(private("rotation", 0).sum(), 0)
        self.assertTrue(0 < private("occlusion", 20).sum() < private("static", 20).sum())
        self.assertFalse(private("hud", 20).any())
