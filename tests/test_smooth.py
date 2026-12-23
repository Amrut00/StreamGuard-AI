import unittest
from unittest.mock import Mock

import numpy as np

from streamguard.preview import unique
from streamguard.privacy import spans
from streamguard.timeline import Snapshot, capacity
from streamguard.tracking import VideoTimeline, follow


def frame(seq, timestamp, x=30, inspected=False, color=245):
    pixels = np.full((120, 300, 4), color, np.uint8)
    pixels[40:60, x:x+60, :3] = np.random.default_rng(4).integers(
        0, 255, size=(20, 60, 3), dtype=np.uint8)
    boxes = [(x, 40, x+60, 60)] if inspected else []
    return Snapshot(seq, timestamp, pixels, boxes, 20, inspected=inspected)


class SmoothTests(unittest.TestCase):
    def setUp(self):
        self.timeline = VideoTimeline(2, 3)
        self.timeline.slots = 64

    def test_exact_then_moving_template(self):
        anchor = frame(1, 0, inspected=True)
        self.timeline.push(anchor)
        self.timeline.push(frame(2, .03))
        self.timeline.push(frame(3, .06, 50))
        self.assertIsNone(self.timeline.poll(1.999)[0])
        self.assertEqual(self.timeline.poll(2)[0].sequence, 1)
        self.assertEqual(self.timeline.poll(2.04)[0].boxes, anchor.boxes)
        box = self.timeline.poll(2.07)[0].boxes[0]
        self.assertTrue(42 < box[0] <= 50 and box[2] >= 110)

    def test_uncertain_search_expands(self):
        anchor = frame(1, 0, inspected=True)
        box = follow(anchor.pixels, np.zeros_like(anchor.pixels), anchor.boxes[0])
        self.assertLess(box[0], 30)
        self.assertGreater(box[2], 90)

    def test_retroactive_coverage(self):
        self.timeline.push(frame(1, 0))
        future = frame(2, .4, inspected=True)
        self.timeline.push(future)
        self.assertEqual(self.timeline.poll(2)[0].boxes, future.boxes)

    def test_scene_change_holds_then_invalidates(self):
        self.timeline.push(frame(1, 0, inspected=True))
        self.timeline.push(frame(2, .2, color=0))
        previous, _ = self.timeline.poll(2)
        held, message = self.timeline.poll(2.3)
        self.assertIs(held, previous)
        self.assertIn("FROZEN", message)
        new = frame(3, .4, color=0)
        new.inspected = True
        self.timeline.push(new)
        self.assertEqual(self.timeline.poll(2.35)[0].boxes, [])
        self.timeline.clear()
        self.assertIsNone(self.timeline.poll(100)[0])

    def test_late_scan_and_stale_reference(self):
        anchor = frame(1, 0, inspected=True)
        self.timeline.push(frame(2, .3))
        self.timeline.complete(anchor)
        self.assertEqual(self.timeline.poll(2.31)[0].sequence, 2)
        self.timeline.push(frame(3, 5))
        self.assertIn("FROZEN", self.timeline.poll(8)[1])

    def test_queue_bound_and_delay(self):
        self.assertEqual(capacity(2, 30, 1920*1080*4, 1024*2**20), 64)
        with self.assertRaises(ValueError):
            capacity(2, 30, 3840*2160*4, 1024*2**20)
        for i in range(70):
            self.timeline.push(frame(i, i/60, inspected=True))
        self.assertEqual(len(self.timeline.queue), 64)
        self.assertIsNone(self.timeline.poll(2.05)[0])

    def test_duplicate_output_not_counted(self):
        same = frame(1, 0).pixels
        self.assertFalse(unique(same, same.copy()))
        self.assertTrue(unique(same, frame(2, .1, x=50).pixels))

    def test_incomplete_values(self):
        for value in ["demo@", "demo@exa", "demo@example.", "+1 202 55", "E-mail = ab", "Phone: 9"]:
            self.assertTrue(list(spans(value)))
        for value in ["contact us", "order 12345", "@team", "2 + 2"]:
            self.assertFalse(list(spans(value)))

    def test_cache_requires_identical_crops(self):
        from streamguard.recognition import CachedRecognizer
        from rapidocr.ch_ppocr_rec.typings import TextRecInput, TextRecOutput

        model = Mock()
        model.return_value = TextRecOutput([], ("test",), [.9], (None,))
        cached = CachedRecognizer(model)
        image = np.ones((20, 100, 3), np.uint8)
        cached(TextRecInput([image]))
        cached(TextRecInput([image.copy()]))
        self.assertEqual(model.call_count, 1)
        image[0, 0] = 0
        cached(TextRecInput([image]))
        self.assertEqual(model.call_count, 2)
