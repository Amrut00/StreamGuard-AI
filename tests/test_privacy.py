import unittest
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock, patch

import numpy as np

from streamguard.ocr import Worker, scan
from streamguard.preview import render
from streamguard.privacy import CATEGORIES, censor, detect, settings, spans


class PatternTests(unittest.TestCase):
    def test_valid(self):
        for text in ("demo+tag @ example . org", "+91 90000 00001", "9O000-00001",
                     "+1 (202) 555-0147", "0044 20 7946 0123", "4111-1111-1111-1111",
                     "ABCDE 1234 F", "abcdeI234f"):
            self.assertTrue(list(spans(text)))

    def test_false_positives(self):
        for text in ("example.org", "demo@localhost", "1234567890", "2026-12-22",
                     "4111 1111 1111 1112", "0000000000000000", "ABCDE12345",
                     "notABCDF1234Z", "secrets", "version 2.3.4"):
            self.assertFalse(list(spans(text, ["secret"])))

    def test_categories(self):
        self.assertFalse(list(spans("demo@example.org", categories={"card"})))

    def test_neighboring_boxes(self):
        boxes = [(i * 55, 0, i * 55 + 50, 20) for i in range(6)]
        parts = ["From", "demo", "@", "example.org", "Project", "Orchid"]
        self.assertEqual(detect(zip(boxes, parts), ["project orchid"]), boxes[1:])
        self.assertEqual(detect(zip(boxes, ["4111", "1111", "1111", "1111"])), boxes[:4])

    def test_separate_rows_and_columns(self):
        for second in [(2, 35, 60, 55), (300, 0, 350, 20)]:
            self.assertFalse(detect([((1, 0, 45, 20), "Project"), (second, "Orchid")],
                                    ["project orchid"]))

    def test_two_phone_boxes(self):
        boxes = [(0, 0, 120, 20), (130, 0, 250, 20)]
        self.assertEqual(detect(zip(boxes, ["9000000001", "9000000002"])), boxes)

    @patch("streamguard.privacy.Path.read_text", return_value='{"regions":[[0,0,1,2]]}')
    def test_invalid_region(self, read):
        with self.assertRaises(ValueError):
            settings("privacy.json")


class MaskTests(unittest.TestCase):
    def test_opaque_padding_multiple_regions_and_native_ownership(self):
        native = np.full((100, 100, 4), 255, np.uint8)
        output = censor(native, [(1, 0, 6, 7), (90, 90, 99, 99)], [], 3)
        self.assertTrue((output[:10, :9] == [0, 0, 0, 255]).all())
        self.assertFalse(output[87:, 87:, :3].any())
        self.assertTrue(output[10:87].all())
        self.assertTrue(native.all())

    def test_scale_and_letterbox(self):
        native = np.full((1440, 1440, 4), 255, np.uint8)
        image = render(native, "720p", "", [(200, 200, 400, 400)], [[.5, .5, 1, 1]], 0)
        self.assertFalse(image[100:200, 380:480].any())
        self.assertTrue(image[100, 379].all())
        self.assertFalse(image[360:, 640:1000].any())
        self.assertTrue(image[359, 640].all())

    def test_low_confidence(self):
        model = Mock(return_value=([[[[0, 0], [10, 10]], "demo@example.org", "0.3"]], []))
        boxes, _ = scan(model, np.ones((12, 12, 4), np.uint8), .5, [], CATEGORIES)
        self.assertEqual(boxes, [])


class WorkerTests(unittest.TestCase):
    def wait_for(self, predicate):
        end = monotonic() + 3
        while not predicate():
            self.assertLess(monotonic(), end)
            sleep(.005)

    @patch("streamguard.ocr.engine", side_effect=RuntimeError("private detail"))
    def test_failure_blocks_output(self, engine):
        worker = Worker(3, .5, [], CATEGORIES)
        self.addCleanup(worker.close)
        self.wait_for(lambda: worker.failed)
        warning = worker.state()[0]
        self.assertIn("FAILED", warning)
        self.assertNotIn("private", warning)
        self.assertFalse(render(np.ones((20, 20, 4), np.uint8), "native", warning, [], [], 0).any())

    @patch("streamguard.ocr.engine")
    @patch("streamguard.ocr.scan", side_effect=RuntimeError("private detail"))
    def test_inference_error(self, failed_scan, engine):
        worker = Worker(3, .5, [], CATEGORIES)
        self.addCleanup(worker.close)
        worker.submit(np.ones((20, 20, 4), np.uint8))
        self.wait_for(lambda: worker.failed)
        self.assertIn("FAILED", worker.state()[0])

    @patch("streamguard.ocr.engine")
    def test_outdated_masks_block_changed_content(self, engine):
        worker = Worker(3, .5, [], CATEGORIES)
        self.addCleanup(worker.close)
        with worker.condition:
            worker.sequence = 2
            worker.result = (1, [(1, 2, 3, 4)], 10, monotonic() - 10)
            warning, boxes, _, _ = worker.state()
            self.assertIn("stale", warning)
            self.assertEqual(boxes, [])

    @patch("streamguard.ocr.engine")
    @patch("streamguard.ocr.scan")
    def test_latest_only_resize_and_static_persistence(self, scan_frame, engine):
        release, entered = Event(), Event()
        seen = []

        def fake(model, native, *args):
            seen.append(int(native[0, 0, 0]))
            entered.set()
            release.wait(2)
            return [(0, 0, 4, 4)], 12

        scan_frame.side_effect = fake
        worker = Worker(30, .5, [], CATEGORIES)
        self.addCleanup(worker.close)
        worker.submit(np.ones((20, 20, 4), np.uint8))
        self.wait_for(entered.is_set)
        for value in (2, 3):
            worker.submit(np.full((30, 30, 4), value, np.uint8))
        self.assertTrue(worker.state()[0])
        release.set()
        self.wait_for(lambda: worker.scans == 2)
        self.assertEqual(seen, [1, 3])
        engine.assert_called_once()
        with patch("streamguard.ocr.perf_counter", return_value=monotonic() + 100):
            self.assertFalse(worker.state()[0])
            self.assertEqual(len(worker.state()[1]), 1)
        worker.submit(np.ones((50, 50, 4), np.uint8))
        self.assertTrue(worker.state()[0])
