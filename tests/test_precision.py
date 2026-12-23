import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from streamguard.geometry import Quad
from streamguard.privacy import censor, detect, spans
from streamguard.timeline import Snapshot
from streamguard.tracking import VideoTimeline, follow


class PolygonTests(unittest.TestCase):
    def test_corners_are_clear_and_polygon_opaque(self):
        image = np.full((140, 220, 4), 255, np.uint8)
        for angle in (-35, -12, 22, 40):
            points = cv2.boxPoints(((110, 70), (140, 22), angle))
            quad = Quad.from_points(points)
            out = censor(image, [quad], [], 2)
            x, y, _, _ = quad
            self.assertTrue(out[y, x].all())
            self.assertEqual(out[70, 110].tolist(), [0, 0, 0, 255])
            self.assertTrue(image.all())

    def test_perspective_substring(self):
        corners = np.float32([[20, 40], [250, 10], [235, 60], [40, 70]])
        q = Quad.from_points(corners)
        text = "Tel:12345"
        transform = cv2.getPerspectiveTransform(
            np.float32([[0, 0], [180, 0], [180, 32], [0, 32]]), corners)
        chars = []
        for i, letter in enumerate(text):
            x = i*20
            glyph = np.float32([[[x, 0], [x+20, 0], [x+20, 32], [x, 32]]])
            chars.append((letter, .99, cv2.perspectiveTransform(glyph, transform)[0]))
        mask = detect([(q, text)], characters={q: chars})[0]
        self.assertGreater(mask.bounds[0], 65)
        self.assertNotEqual(mask.points[0][1], mask.points[1][1])
        self.assertEqual(q.substring(text, 4, 9, chars[:-1]), q)

    def test_close_lines_remain_separate(self):
        a = Quad(((10, 10), (110, 20), (110, 30), (10, 20)))
        b = a.shifted(0, 21)
        masks = detect([(a, "demo@example.org"), (b, "Tickets $39.90")])
        self.assertEqual(masks, [a])

    def test_strong_labels_and_negative_controls(self):
        for text in ("E-mail ID: ex", "Mobile no. : 9", "Tel: +1", "Phone Number: 90",
                     "Contact # = 202", "Email Address: demo", "Cellphone: 7"):
            self.assertTrue(list(spans(text)))
        for text in ("Score 3 - 2", "12:05", "2026-10-14", "Price $19.90", "Phone support",
                     "Contact: help desk", "Total +1200", "This is an ordinary subtitle."):
            self.assertFalse(list(spans(text)))


class EditingTests(unittest.TestCase):
    @staticmethod
    def typing(seq, value, boxes, y=60):
        pixels = np.full((140, 410, 4), 255, np.uint8)
        cv2.putText(pixels, value, (25, y), 0, .8, (10, 10, 10, 255), 2, cv2.LINE_AA)
        return Snapshot(seq, seq*.4, pixels, boxes, 10, inspected=True)

    def test_future_confirmation_past_empty_scans(self):
        timeline = VideoTimeline(2, 6)
        timeline.slots = 64
        first = self.typing(0, "demo", [], 67)
        timeline.push(first)
        for seq in range(1, 4):
            timeline.push(self.typing(seq, "demo", []))
        full = Quad(((23, 38), (305, 38), (305, 68), (23, 68)))
        timeline.push(self.typing(4, "demo@example.org", [full]))
        released, _ = timeline.poll(2)
        self.assertEqual(released.tracked, 1)
        self.assertLess(released.boxes[0].bounds[2], 140)
        out = censor(first.pixels, released.boxes, [], 3)
        self.assertFalse(out[first.pixels[:, :, 0] < 100, 0].any())

    def test_deletion_and_unrelated_scene(self):
        full = Quad(((23, 38), (305, 38), (305, 68), (23, 68)))
        source = self.typing(0, "demo@example.org", [full])
        blank = self.typing(1, "", [])
        self.assertIsNone(follow(source.pixels, blank.pixels, full))
        timeline = VideoTimeline(2, 6)
        timeline.slots = 64
        early = self.typing(0, "demo", [])
        timeline.push(early)
        other = self.typing(1, "demo@example.org", [full])
        other.pixels[70:] = 0
        timeline.push(other)
        self.assertFalse(timeline.poll(2)[0].boxes)


class CacheTests(unittest.TestCase):
    def test_duplicate_crops_and_intervening_scans(self):
        from streamguard.recognition import CachedRecognizer
        from rapidocr.ch_ppocr_rec.typings import TextRecInput, TextRecOutput

        base = Mock()
        base.return_value = TextRecOutput([], ("mock",), [.99], (None,))
        cached = CachedRecognizer(base)
        a = np.ones((24, 80, 3), np.uint8)
        result = cached(TextRecInput([a, a.copy()]))
        self.assertEqual(len(base.call_args.args[0].img), 1)
        self.assertEqual(len(result.txts), 2)
        cached(TextRecInput([a * 2]))
        cached(TextRecInput([a]))
        self.assertEqual(base.call_count, 2)
        for value in range(300):
            cached(TextRecInput([np.full((3, 4, 3), value, np.uint16)]))
        self.assertLessEqual(len(cached.cache), 256)
        self.assertLessEqual(cached.used, 8 * 1024 * 1024)
