"""Fictional single-line OCR results with known character boundaries."""

import unittest

import cv2
import numpy as np

from streamguard.geometry import Quad
from streamguard.privacy import censor, detect, spans
from streamguard.timeline import Snapshot
from streamguard.tracking import VideoTimeline


def line(text, size=20, angle=0, uncertain=()):
    # Rotate the line and its glyphs together, as on a tilted display.
    transform = cv2.getRotationMatrix2D((0, 0), angle, 1)
    transform[:, 2] = [20, 210]

    def quad(left, right):
        points = np.float32([[(left, 0), (right, 0), (right, size), (left, size)]])
        return Quad.from_points(cv2.transform(points, transform)[0])

    chars = []
    x = 0
    for i, c in enumerate(text):
        width = size * (.3 if c in "il.:" else .6)
        chars.append((c, .4 if i in uncertain else .99, quad(x, x+width).points))
        x += width
    box = quad(0, x)
    return box, chars


class MultiValueTests(unittest.TestCase):
    def test_independent_spans(self):
        for text, values in [
            ("Phone: 9000000001. Mail: demo@example.org", ["9000000001", "demo@example.org"]),
            ("Hello. Phone: 9000000001. Mail: demo@example.org.UserID: demo_user123.",
             ["9000000001", "demo@example.org", "demo_user123"]),
            ("9000000001. 8000000002. Write to a@example.org. Please reply. b@example.net",
             ["9000000001", "8000000002", "a@example.org", "b@example.net"]),
            ("User ID = one-two. UserID: two.three", ["one-two", "two.three"]),
        ]:
            hits = sorted({text[a:b].strip() for a, b in spans(text)})
            self.assertEqual(hits, sorted(values))
        self.assertFalse(list(spans("Hello demo_user123")))
        self.assertFalse(list(spans("UserID: demo_user123", categories={"email"})))

    def test_single_box_rotated_and_uncertain_edges(self):
        text = ("Hello my name is John. Phone: 9000000001. Please reply tomorrow. "
                "Mail: demo@example.org. UserID: demo_user123")
        for size, angle in [(14, 0), (20, 7), (28, -6)]:
            for bad in [(), (text.index("9"), text.index(". UserID"))]:
                box, chars = line(text, size, angle, bad)
                masks = detect([(box, text)], characters={box: chars})
                self.assertEqual(len(masks), 3)
                output = censor(np.full((480, 2100, 4), 255, np.uint8), masks, [], 2)
                for word in ("9000000001", "demo@example.org", "demo_user123",
                             "Hello", "Phone", "tomorrow", "Mail", "UserID"):
                    private = word in ("9000000001", "demo@example.org", "demo_user123")
                    for i in range(text.index(word), text.index(word)+len(word)):
                        # Padding beyond a doubtful period may touch its neighbour.
                        if bad and i == text.index("UserID"):
                            continue
                        x, y = np.rint(np.mean(chars[i][2], axis=0)).astype(int)
                        self.assertEqual(output[y, x, 0] == 0, private)
                self.assertIn(box, detect([(box, text)], characters={box: chars[:-1]}))

    def test_typing_editing_and_lookahead(self):
        for interval in (.1, 1.5):
            timeline = VideoTimeline(2, 6)
            timeline.slots = 64
            frames = []
            for i, value in enumerate(("d", "demo", "demo@", "demo@example.org", "de", "", "x")):
                text = f"Hello. Phone: 90000000012. Mail: {value}. UserID: sample"
                box, chars = line(text)
                image = np.full((260, 1200, 4), 255, np.uint8)
                for char, _, points in chars:
                    if not char.isspace():
                        cv2.putText(image, char, tuple(np.int32(points[3])), 0, .48, (22,)*4, 1)
                masks = detect([(box, text)], characters={box: chars})
                self.assertEqual(len(masks), 3 if value else 2)
                frame = Snapshot(i, i*interval, image, masks, 0, inspected=True)
                frames.append((frame, text, chars, value))
                timeline.push(frame)
            for frame, text, chars, value in frames:
                result, _ = timeline.poll(frame.captured+2)
                output = censor(frame.pixels, result.boxes, [], 2)
                for token in ("90000000012", value, "sample", "Hello", "Mail"):
                    if token:
                        x, y = np.mean(chars[text.index(token)][2], axis=0).astype(int)
                        self.assertEqual(output[y, x, 0] == 0, token not in ("Hello", "Mail"))
