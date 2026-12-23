"""Small pixel grids with hand-computed expected results for Phase 4.2."""

import unittest

import numpy as np

from evaluation.metrics import analyze, coverage_stats, match, rates, totals
from streamguard.geometry import Quad
from streamguard.privacy import censor


def rect(x, y, right, bottom):
    return [(x, y), (right - 1, y), (right - 1, bottom - 1), (x, bottom - 1)]


def score(boxes, polygons, ignore=(), padding=0):
    row = {"targets": [dict(box=b, category="phone", element="text") for b in boxes],
           "ignore": [dict(box=b) for b in ignore]}
    canvas = np.full((20, 20, 4), 255, np.uint8)
    mask = censor(canvas, [Quad.from_points(p) for p in polygons], [], padding)[:, :, 0] == 0
    return analyze(row, polygons, mask)


class EvaluationTests(unittest.TestCase):
    def test_known_rates(self):
        r = rates(2, 1, 2)
        self.assertAlmostEqual(r["precision"], 2 / 3)
        self.assertEqual(r["recall"], 0.5)
        self.assertAlmostEqual(r["f1"], 4 / 7)
        self.assertIsNone(rates(0, 0, 2)["precision"])
        self.assertEqual(rates(0, 0, 2)["f1"], 0)

    def test_reassignment_beats_greedy(self):
        self.assertEqual(match([[0.9, 0.6], [0.8, 0.2]], 0.5), {0: 1, 1: 0})

    def test_exact_threshold_and_duplicate(self):
        p = rect(0, 0, 5, 10)
        r = score([[0, 0, 10, 10]], [p, p])
        self.assertEqual(r["boxes"][0][0.5], 0.5)
        self.assertEqual(r["metrics"][0.5]["fp"], 1)
        self.assertEqual(r["metrics"][0.75]["fn"], 1)
        self.assertEqual(r["boxes"][0]["covered"], 50)

    def test_one_mask_two_targets(self):
        r = score([[0, 0, 5, 10], [5, 0, 10, 10]], [rect(0, 0, 10, 10)])
        self.assertEqual(r["metrics"][0.5]["tp"], 1)
        self.assertEqual(r["metrics"][0.5]["fn"], 1)
        self.assertEqual(r["target_covered"], 100)

    def test_combined_partial_and_missed(self):
        r = score([[0, 0, 20, 10], [0, 10, 20, 20]],
                  [rect(0, 0, 10, 10), rect(8, 0, 19, 10)])
        self.assertEqual([b["coverage"] for b in r["boxes"]], [0.95, 0])
        self.assertEqual(r["excess"], 0)

    def test_ignore_and_target_precedence(self):
        r = score([[0, 0, 5, 5]], [rect(0, 0, 5, 5), rect(5, 0, 15, 5)],
                  [[0, 0, 10, 5]])
        self.assertEqual((r["ignored"], r["metrics"][0.5]["tp"]), (1, 1))
        self.assertEqual((r["outside"], r["excess"]), (50, 25))

    def test_negative_and_padding(self):
        r = score([], [rect(5, 5, 10, 10)], padding=2)
        self.assertGreater(r["excess"], 25)
        self.assertEqual(r["metrics"][0.5]["fp"], 1)
        self.assertEqual(score([], [])["masked"], 0)

    def test_padding_does_not_change_iou(self):
        r = score([[5, 5, 15, 15]], [rect(6, 6, 14, 14)], padding=2)
        self.assertEqual(r["boxes"][0][0.5], 0.64)
        self.assertEqual(r["boxes"][0]["coverage"], 1.0)
        self.assertGreater(r["excess"], 0)

    def test_diamond_uses_polygon_area_instead_of_enclosing_rectangle(self):
        diamond = [(2, 0), (4, 2), (2, 4), (0, 2)]
        r = score([[0, 0, 5, 5]], [diamond])
        self.assertEqual(r["boxes"][0]["covered"], 13)
        self.assertEqual(r["boxes"][0][0.5], 13 / 25)
        self.assertEqual(r["metrics"][0.75]["tp"], 0)

    def test_low_iou_touching_a_target_cannot_be_ignored(self):
        r = score([[0, 0, 2, 5]], [rect(1, 0, 10, 5)], [[2, 0, 10, 5]])
        self.assertEqual(r["ignored"], 0)
        self.assertEqual(r["metrics"][0.5]["fp"], 1)
        self.assertEqual(r["metrics"][0.5]["fn"], 1)

    def test_macro_and_micro_are_distinct(self):
        good = score([[0, 0, 5, 5]], [rect(0, 0, 5, 5)])
        missed = score([[0, 0, 5, 5], [5, 5, 10, 10]], [])
        negative = score([], [rect(0, 0, 5, 5)])
        objects = good["boxes"] + missed["boxes"]
        objects[0]["category"] = "email"
        m = totals([good, missed, negative], objects)[0.5]
        self.assertAlmostEqual(m["micro"]["recall"], 1 / 3)
        self.assertEqual(m["macro"]["recall"], 0.5)
        self.assertEqual(m["macro_n"]["precision"], 2)
        self.assertEqual(m["category_macro_recall"], 0.5)
        self.assertIsNone(m["categories"]["card"]["recall"])

    def test_coverage_boundary_is_inclusive(self):
        stats = coverage_stats([{"coverage": x} for x in (0, 0.94, 0.95, 1)])
        self.assertEqual(stats["protected_rate"], 0.5)
        self.assertEqual((stats["missed"], stats["partial"], stats["full"]), (1, 2, 1))
