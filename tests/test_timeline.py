import unittest
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import numpy as np

from streamguard.ocr import Worker
from streamguard.preview import render
from streamguard.privacy import CATEGORIES, detect, spans
from streamguard.timeline import Snapshot, Timeline


def sample(seq, t, x):
    pixels = np.full((30, 180, 4), 255, np.uint8)
    boxes = [] if x is None else [(x, 4, x + 12, 18)]
    return Snapshot(seq, t, pixels, boxes, 80)


class TimelineTests(unittest.TestCase):
    def test_moving_scrolling_then_deleted(self):
        timeline = Timeline(2)
        for i, x in enumerate((10, 80, None)):
            timeline.add(sample(i, i, x))
        self.assertIsNone(timeline.poll(1.99, 2)[0])
        for i, x in enumerate((10, 80, None)):
            item, _ = timeline.poll(i + 2, 2)
            self.assertEqual(item.sequence, i)
            out = render(item.pixels, "native", "", item.boxes, [], 0)
            self.assertEqual(bool(out[8, 10].any()), x != 10)
            self.assertEqual(bool(out[8, 80].any()), x != 80)

    def test_delayed_scan_holds_previous_result_without_timeout(self):
        timeline = Timeline(2)
        first = sample(1, 0, 10)
        timeline.add(first)
        self.assertIs(timeline.poll(2, 1)[0], first)
        item, status = timeline.poll(60, 2)
        self.assertIs(item, first)
        self.assertIn("FROZEN", status)
        second = sample(2, 4, 55)
        timeline.add(second)
        self.assertIs(timeline.poll(61, 2)[0], second)
        self.assertEqual(timeline.poll(200, 2)[1], "")

    def test_capacity_and_reset(self):
        item = sample(1, 0, 10)
        timeline = Timeline(2, item.pixels.nbytes)
        timeline.add(item)
        self.assertTrue(timeline.full(item.pixels.nbytes))
        timeline.poll(2, 1)
        self.assertFalse(timeline.full(item.pixels.nbytes))
        timeline.clear()
        self.assertIsNone(timeline.poll(100, 1)[0])

    @patch("streamguard.ocr.engine")
    @patch("streamguard.ocr.scan")
    def test_source_switch_late_result_and_failure(self, scan, engine):
        entered, release = Event(), Event()

        def fake(model, frame, *args):
            if frame[0, 0, 0] == 1:
                entered.set()
                release.wait(2)
                return [(1, 2, 3, 4)], 20
            if frame[0, 0, 0] == 3:
                raise RuntimeError
            return [], 10

        scan.side_effect = fake
        worker = Worker(30, .5, [], CATEGORIES, delay=0)
        self.addCleanup(worker.close)
        image = np.ones((32, 32, 4), np.uint8)
        worker.submit(image, source="a")
        self.assertTrue(entered.wait(2))
        worker.submit(image * 2, source="b")
        release.set()
        end = monotonic() + 3
        # The worker increments scans and then appends under the same lock.
        # Observe the completed update rather than the intermediate counter.
        while True:
            with worker.condition:
                if worker.scans >= 2:
                    self.assertEqual(len(worker.timeline.queue), 1)
                    break
            self.assertLess(monotonic(), end)
            sleep(.005)
        self.assertEqual(worker.output(monotonic())[0].sequence, 2)
        worker.submit(image * 3, source="b")
        while not worker.failed:
            self.assertLess(monotonic(), end)
            sleep(.005)
        self.assertIsNone(worker.output(monotonic())[0])
        self.assertIn("FAILED", worker.output(monotonic())[1])


class PrecisionTests(unittest.TestCase):
    def test_typing_and_deletion(self):
        digits = "9000000001"
        for length in list(range(1, 11)) + list(range(9, 0, -1)):
            self.assertTrue(list(spans("Phone: " + digits[:length])))
        self.assertFalse(list(spans("Phone: ")))

    def test_proportional_positions_and_multiple_matches(self):
        text = "Email: demo@example.org or test@example.org"
        chars = []
        x = 0
        for char in text:
            width = 5 if char in "il." else 16
            chars.append((char, .99, [(x, 0), (x + width, 20)]))
            x += width
        box = (0, 0, x, 20)
        boxes = detect([(box, text)], characters={box: chars})
        self.assertEqual(len(boxes), 2)
        self.assertGreater(boxes[0][0], 60)
        self.assertLess(boxes[0][2], boxes[1][0])
        self.assertEqual(detect([(box, text)], characters={box: chars[:-2]}), [box])
