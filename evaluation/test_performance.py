"""Deterministic checks for performance accounting, without loading OCR."""

import unittest

from performance_metrics import overlap, startup, summarize
from run_performance import DELAY, FPS, LONG, PERIOD, WARM, plans


def fixture():
    stamps = [i / FPS - WARM for i in range((WARM + 1) * FPS)]
    return dict(seconds=1, init_s=1.2, cores=2, slots=64, inputs=stamps,
                scans=[[-2, -0.1, 800], [0, 0, 40], [3, .1, 60]],
                releases=[[i, stamps[i + WARM * FPS] + DELAY, DELAY, i != 1]
                          for i in range(3)],
                resources=[[t, t / 2 + 4, 800, 60] for t in stamps],
                gpu=[[-1, 9999, 99], [.3, 500, 10], [.8, 600, 20]],
                flags=[1.8, 2.1, 2.5, 3.3])


class PerformanceTests(unittest.TestCase):
    def test_matrix(self):
        configs = list(plans())
        self.assertEqual(len(set(configs)), 15)
        self.assertEqual(sum(c[0] == "cuda" and c[3] == PERIOD for c in configs), 12)
        self.assertEqual(configs[-1], ("cuda", 720, "smooth", LONG, 0))

    def test_warmup_and_repeats(self):
        run = fixture()
        stats = summarize([run, run])
        self.assertEqual(startup(run)["first_scan_ms"], 800)
        self.assertEqual(stats["avg_ms"], 50)
        self.assertEqual(stats["p99_ms"], 60)
        self.assertEqual(stats["skipped"], 54)
        self.assertEqual(stats["unscanned"], 56)
        self.assertEqual(stats["unique_fps"], 2)
        self.assertEqual(stats["released_fps"], 3)
        self.assertAlmostEqual(stats["gap_max_ms"], 1000 / FPS)
        self.assertAlmostEqual(stats["frozen_s"], 1.2)
        self.assertAlmostEqual(stats["cpu_pct"], 25)
        self.assertEqual(stats["gpu_pct"], 15)
        self.assertEqual(stats["vram_peak"], 600)

    def test_window_clipping_and_missing_data(self):
        self.assertEqual(overlap([0, 2, 5, 6], 2, 5), 0)
        run = fixture()
        run.update(releases=[], gpu=[], scans=[])
        stats = summarize([run])
        self.assertIsNone(stats["delay_s"])
        self.assertIsNone(stats["gpu_pct"])
        self.assertIsNone(stats["avg_ms"])
        self.assertEqual(stats["skipped"], FPS)

    def test_bad_timing_and_capacity(self):
        run = fixture()
        run["releases"][0][2] = 1
        with self.assertRaises(ValueError):
            summarize([run])
        run = fixture()
        run["slots"] = 59
        with self.assertRaises(ValueError):
            summarize([run])
