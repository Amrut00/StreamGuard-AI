"""Synthetic stacked lines, independent masks and explicit field language."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from streamguard.email_recovery import MAX_CROPS, recover_emails
from streamguard.geometry import Quad
from streamguard.ocr import scan
from streamguard.privacy import detect, spans


def rect(x, y, r, b):
    return Quad(((x, y), (r, y), (r, b), (x, b)))


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.image = np.full((140, 660, 3), 255, np.uint8)
        self.rows = [(rect(20, 20, 100, 44), "Email address:")]
        self.image[24:34, 25:49] = 0
        # A second native line of glyphs with two-pixel internal gaps.
        for x in range(25, 121, 6):
            self.image[42:54, x:x+4] = 0
        self.rec = Mock(return_value=SimpleNamespace(txts=["demo@example.org"], scores=[.99]))

    def test_missing_line_and_shifted_boundary(self):
        token = rect(25, 42, 119, 54)
        self.assertEqual(recover_emails(self.image, self.rows, [], self.rec, .5), [token])
        partial = rect(48, 34, 123, 60)
        other = rect(150, 34, 260, 60)
        result = recover_emails(self.image, self.rows, [partial, other], self.rec, .5)
        self.assertEqual(result, [rect(25, 42, 123, 54), other])

    def test_uncertain_readings_keep_existing_mask(self):
        original = [rect(18, 32, 124, 60)]
        for text, score in (("demo@example.org", .4), ("ordinary", .99)):
            self.rec.return_value = SimpleNamespace(txts=[text], scores=[score])
            self.assertEqual(recover_emails(self.image, self.rows, original, self.rec, .5), original)

    def test_multiple_independent_and_bounded(self):
        for i in range(1, 6):
            self.image[:, i*105:i*105+100] = self.image[:, :100]
        rows = [(rect(10, 20, 630, 44), "Email contacts")]
        self.rec.return_value = SimpleNamespace(txts=["a@example.org"] * MAX_CROPS,
                                                scores=[.9] * MAX_CROPS)
        result = recover_emails(self.image, rows, [], self.rec, .5)
        self.rec.assert_called_once()
        self.assertEqual(len(self.rec.call_args.args[0].img), MAX_CROPS)
        self.assertEqual(len(result), MAX_CROPS)
        self.assertTrue(all(a.bounds[2] < b.bounds[0] for a, b in zip(result, result[1:])))

    def test_skip_without_downscaling_category_or_cue(self):
        native = np.dstack((self.image, self.image[:, :, 0]))
        for side, categories, cue in ((1280, {"email"}, "Email"), (240, {"india"}, "Email"),
                                      (240, {"email"}, "Order")):
            model = Mock(detector_side=side, text_rec=self.rec,
                         return_value=([(self.rows[0][0].points, cue, .99)], None))
            scan(model, native, .5, [], categories)
        self.rec.assert_not_called()


class FieldLanguageTests(unittest.TestCase):
    def test_explicit_identifiers(self):
        for label in ("My UserID is", "My username is", "User ID:", "Username ="):
            line = label + " demo_user123."
            self.assertEqual([line[a:b] for a, b in spans(line)], ["demo_user123"])
            self.assertFalse(list(spans(line, categories={"email"})))
        line = "Mail: a@example.org.Username = demo_user123"
        self.assertEqual({line[a:b] for a, b in spans(line)}, {"a@example.org", "demo_user123"})

    def test_generic_mentions(self):
        for text in ("My name is Avery", "My username is missing", "My username is not set",
                     "Username is required", "Choose a user ID", "My UserID is Avery",
                     "The username is demo_user123", "Username: ..."):
            self.assertFalse(list(spans(text)), text)

    def test_phone_linking_verb(self):
        value = rect(250, 10, 350, 28)
        for label in ("My mobile phone number is:", "My mobile phone numberis:",
                      "MyMobilePhoneNumberIs:"):
            rows = [(rect(5, 9, 230, 30), label), (value, "2025550147")]
            self.assertEqual(detect(rows), [value])
            self.assertFalse(detect(rows, categories={"userid"}))
        for label in ("My mobile phone number plan:", "My order number is:"):
            self.assertFalse(detect([(rect(5, 9, 230, 30), label), (value, "2025550147")]))
