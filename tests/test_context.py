"""Fictional input only. No screen capture and no model downloads."""

import unittest

import cv2
import numpy as np

from streamguard.geometry import Quad
from streamguard.privacy import Edits, detect, evidence, spans
from streamguard.timeline import Snapshot
from streamguard.tracking import VideoTimeline, covered, follow


class ContextTests(unittest.TestCase):
    def test_positive_and_negative_context(self):
        for label in ("Phone:", "Ph.", "Mobile", "Contact", "WhatsApp", "Call",
                      "My phone number is", "my phone no is"):
            self.assertTrue(list(spans(label + " 9")))
        for label in ("Email:", "E-mail:", "Mail ID:", "my mail is"):
            for value in ("o", "orchid", "orchid@", "orchid@ex"):
                text = label + " " + value
                self.assertIn((len(text)-len(value), len(text)), spans(text))
        for label in ("Score", "XP", "Level", "Coins", "Damage", "Health", "FPS", "Ping",
                      "Resolution", "Price", "USD", "$"):
            self.assertFalse(list(spans(label + " 9000000001")))
        for text in ("XP +15000", "09:56", "2026-12-23", "9000000001 views", "9000000001%",
                     "9000000001 subscribers", "Email is useful for work", "Call of Duty",
                     "1280 x 720", "Health 92%", "Phone: 12:45"):
            self.assertFalse(list(spans(text)))

    def test_strong_patterns_win_and_threshold_is_configurable(self):
        for text in ("Score: +1 202 555 0147", "XP 4111 1111 1111 1111",
                     "Health 55% my mail is orchid", "FPS demo@example.org"):
            self.assertTrue(list(spans(text, threshold=5)))
        self.assertEqual(evidence("XP 9000000001", 3, 13, pattern=True), 1)
        self.assertTrue(list(spans("9000000001")))
        self.assertFalse(list(spans("9000000001", threshold=5)))

    def test_spatial_context_and_sentence_boundaries(self):
        label = (0, 0, 100, 20)
        value = (130, 1, 190, 21)
        self.assertEqual(detect([(label, "Email"), (value, "orchid")]), [value])
        self.assertEqual(detect([(label, "Score"), (value, "9000000001")]), [])
        self.assertFalse(detect([(label, "Phone:"), ((130, 60, 200, 80), "9")]))
        line = "My phone no is 9 and I am available"
        self.assertEqual([line[a:b] for a, b in spans(line)], ["9"])

    def test_insert_delete_and_extension(self):
        box = (4, 1, 200, 25)
        edits = Edits()
        for number in ("9000000001", "90000000012", "190000000012", "19000000001",
                       "1900000001", "190000001", "190000001", "19000001"):
            self.assertEqual(detect([(box, number)], edits=edits), [box])
        self.assertEqual(detect([], edits=edits), [])
        self.assertEqual(detect([(box, "19000001")], edits=edits), [])

    def test_first_character_without_value_ocr(self):
        label = Quad(((10, 10), (110, 10), (110, 42), (10, 42)))
        pixels = np.full((80, 300, 4), 255, np.uint8)
        for text in ("My mail is", "My phone number is", "WhatsApp:"):
            self.assertFalse(detect([(label, text)], image=pixels))
        cv2.putText(pixels, "9", (150, 35), 0, .8, (0, 0, 0, 255), 2)
        self.assertTrue(detect([(label, "My phone number is")], image=pixels))


class MotionTests(unittest.TestCase):
    def test_rapid_motion_and_occlusion(self):
        src = np.full((200, 700, 4), 240, np.uint8)
        cv2.putText(src, "+1 202 555 0147", (40, 110), 0, .85, (10, 10, 10, 255), 2)
        matrix = cv2.getRotationMatrix2D((160, 98), 8, 1)
        src = cv2.warpAffine(src, matrix, (700, 200), borderMode=cv2.BORDER_REPLICATE)
        points = cv2.transform(np.float32([[[36,85],[280,85],[280,118],[36,118]]]), matrix)[0]
        mask = Quad.from_points(points)
        target = np.roll(src, 172, axis=1)
        target[55:140, 304:326] = 202
        moved = follow(src, target, mask)
        self.assertIsInstance(moved, Quad)
        self.assertAlmostEqual(moved.bounds[0]-mask.bounds[0], 172, delta=3)
        self.assertTrue(covered(moved, {moved}))
        outer = Quad(((0, 0), (700, 0), (700, 200), (0, 200)))
        inner = Quad(tuple((np.int64(x), np.int64(y)) for x, y in moved.points))
        self.assertTrue(covered(inner, {outer}))

    def test_scene_boundary_and_short_flash(self):
        timeline = VideoTimeline(2, 6)
        timeline.slots = 64
        for i in range(3):
            image = np.full((90, 400, 4), 255 if i < 2 else 20, np.uint8)
            if i == 1:
                cv2.putText(image, "flash@example.org", (10, 55), 0, .65, (0, 0, 0, 255), 2)
            timeline.push(Snapshot(i, i/30, image, [], 5, inspected=i != 1))
        timeline.poll(2)
        # An unsampled flash can be missed. Do not invent coverage or carry
        # masks across an unrelated scene to disguise that limitation.
        self.assertFalse(timeline.poll(2.04)[0].boxes)
        self.assertEqual(timeline.poll(2.08)[0].scene, 1)
