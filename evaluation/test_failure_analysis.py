"""Run with python -m unittest discover -s evaluation -p test_failure_analysis.py."""

import unittest

import numpy as np

from compare_phones import compare_targets
from failure_analysis import cause, fp_cause, describe
from inspect_masks import estimate, measure


class FailureTests(unittest.TestCase):
    def setUp(self):
        self.image = np.full((32, 180, 3), 255, np.uint8)
        self.image[0, :] = self.image[-1, :] = 0
        for x in range(10, 65, 6):
            self.image[10:21, x:x+3] = 0
        self.obj = dict(category="phone", box=[0, 0, 180, 32], element="input")
        self.record = dict(targets=[self.obj], ignore=[], height=32, width=180)
        self.field = [[8, 8], [69, 8], [69, 22], [8, 22]]

    def page(self, polygons):
        return measure(self.record, self.image, polygons, ["2025550147"])

    def test_border_is_not_ink(self):
        ink, bounds = estimate(self.image, self.obj)
        self.assertEqual(ink.sum(), 330)
        self.assertEqual(bounds, [10, 10, 67, 21])

    def test_recovery_is_distinct_from_localization(self):
        bare = self.page([])["targets"]
        protected = self.page([self.field])["targets"]
        gain = compare_targets(bare, protected)
        self.assertEqual(gain["phones_recovered"], 1)
        self.assertEqual(gain["phones_new_iou_hits"], 0)
        loss = compare_targets(protected, bare)
        self.assertEqual(loss["lost_full_protection"], 1)
        self.assertEqual(loss["reduced_foreground"], 1)
        partial = [dict(protected[0], covered=1)]
        self.assertEqual(compare_targets(bare, partial)["phones_recovered"], 0)
        with self.assertRaises(ValueError):
            compare_targets(bare, [dict(protected[0], pixels=1)])

    def test_whitespace_is_not_exposure(self):
        page = self.page([self.field])
        target = page["targets"][0]
        self.assertEqual(cause(target, [], True), "Field whitespace")
        self.assertEqual(describe([target])["full_fn"], 1)
        self.assertEqual(fp_cause(page, 0, None), "Sensitive, low IoU")

    def test_split_email_recovery_counts(self):
        target = dict(self.page([self.field])["targets"][0], category="email")
        old = [dict(target, covered=n) for n in (0, 1, target["pixels"])]
        changes = compare_targets(old, [target] * 3)
        self.assertEqual(changes["missed_email_recovered"], 1)
        self.assertEqual(changes["partial_email_recovered"], 1)
        self.assertEqual(changes["reduced_foreground"], 0)

    def test_duplicate_and_oversize(self):
        page = self.page([self.field, self.field])
        self.assertEqual(fp_cause(page, 0, None), "Duplicate or fragment")
        page["predictions"][0]["area"] = 20000
        page["targets"][0]["overlaps"].pop()
        self.assertEqual(fp_cause(page, 0, None), "Oversized")

    def test_replay_evidence_required(self):
        target = self.page([])["targets"][0]
        self.assertEqual(cause(target, [], False), "Uncertain")
        self.assertEqual(cause(target, [], True), "No OCR region")
        line = dict(confidence=.3, exact=True, empty=False, similarity=1)
        self.assertEqual(cause(target, [line], True), "Confidence rejection")
        line["confidence"] = .98
        self.assertEqual(cause(target, [line], True), "Unsupported standalone phone")
        line.update(exact=False, similarity=.9)
        self.assertEqual(cause(target, [line], True), "Recognition mismatch")

    def test_flat_crop_unscorable(self):
        self.image.fill(245)
        self.assertEqual(estimate(self.image, self.obj), (None, None))
        self.assertEqual(cause(self.page([])["targets"][0], [], True), "Uncertain")

    def test_background_only_overlap(self):
        page = self.page([[[95, 6], [111, 6], [111, 15], [95, 15]]])
        self.assertGreater(page["targets"][0]["box_coverage"], 0)
        self.assertEqual(page["targets"][0]["covered"], 0)
        self.assertEqual(fp_cause(page, 0, None), "Uncertain")
