"""Fictional form layouts. No OCR models or captured screenshots required."""

import unittest

from streamguard.geometry import Quad
from streamguard.privacy import Edits, detect, spans


class PhoneFieldTests(unittest.TestCase):
    label = (10, 10, 135, 30)
    value = (17, 42, 122, 62)

    def field(self, number, label="Phone number", **kwargs):
        return detect([(self.label, label), (self.value, number)], **kwargs)

    def test_above_and_left(self):
        for label in ("Phone", "Mobile phone number:", "Tel.", "Phone number: (Learn more)",
                      "Contact no.", "Cell phone *", "Work phone", "YourMobilePhoneNumber:"):
            with self.subTest(label=label):
                self.assertEqual(self.field("2025550147", label), [self.value])
                beside = (164, 11, 282, 30)
                self.assertEqual(detect([(beside, "2"), (self.label, label)]), [beside])

    def test_relative_spacing_and_original_polygon(self):
        for scale in (1, 2, 4):
            label = tuple(n * scale for n in self.label)
            value = Quad(tuple((x * scale, y * scale)
                               for x, y in ((16, 42), (124, 43), (124, 61), (15, 60))))
            self.assertEqual(detect([(label, "Phone"), (value, "3035550100")]), [value])

    def test_adjacent_columns_and_sections(self):
        second = (150, 42, 260, 62)
        for heading in ("Order ID", "Tracking number", "Transaction #", "Score", "Views"):
            rows = [(self.label, "Phone"), ((145, 10, 265, 30), heading),
                    (self.value, "2025550147"), (second, "9000000001")]
            self.assertEqual(detect(rows), [self.value], heading)
        for box in ((160, 42, 265, 62), (10, 100, 120, 120), (250, 10, 350, 30)):
            self.assertFalse(detect([(self.label, "Phone"), (box, "2025550147")]))
        self.assertFalse(detect([(self.label, "Phone"), ((10, 31, 98, 47), "Order"),
                                 ((10, 52, 130, 72), "2025550147")]))

    def test_formats_and_domestic_prefixes(self):
        for number in ("2025550147", "3035550100", "4155550103", "5550100123", "9000000001",
                       "(202) 555-0147", "202.555.0147", "+1 (202) 555-0147", "0044 20 7946 0123"):
            self.assertEqual(self.field(number), [self.value], number)
        for standalone in ("9000000001", "+91 90000 00001", "+1 (202) 555-0147"):
            self.assertTrue(list(spans(standalone)))
        self.assertFalse(list(spans("2025550147")))

    def test_negative_evidence(self):
        for prefix in ("Order ID:", "Transaction #", "Tracking no.", "Invoice number", "XP",
                       "Damage", "Level", "FPS", "Stats", "Ping", "Health", "$", "USD"):
            for digits in ("2025550147", "9000000001"):
                self.assertFalse(list(spans(prefix + " " + digits)), prefix)
        for value in ("9000000001 views", "9000000001 subscribers", "9000000001%",
                      "Phone: 03/12/2026", "Phone: 2026-12-23", "Phone: 13:45",
                      "Phone: 1,000 views"):
            self.assertFalse(list(spans(value)), value)
        self.assertTrue(list(spans("Score: +1 202 555 0147")))

    def test_punctuation_and_descriptions(self):
        for label in ("Phone number:", "Card:", "Mobile", "Credit card number:"):
            for suffix in ("(", "(Learn more)", "(Visa or Mastercard)", "+", "( )", " +.- "):
                self.assertFalse(list(spans(label + " " + suffix)))
            for suffix in ("1", "(2", "(20", "(202)", "+1"):
                self.assertTrue(list(spans(label + " " + suffix)))
        self.assertFalse(self.field("()"))
        self.assertEqual(list(spans("Phone: 2 (help)")), [(7, 8)])

    def test_editing_and_deletion(self):
        edits = Edits()
        for value in ("2", "2", "20", "2025550147", "20255501478", "202355501478",
                      "20235550147", "2025550147", "202", "2"):
            self.assertEqual(self.field(value, edits=edits), [self.value])
        self.assertFalse(detect([(self.label, "Phone")], edits=edits))
        self.assertFalse(detect([(self.value, "2025550147")], edits=edits))

    def test_disabled_categories_and_explicit_keywords(self):
        for categories in (set(), {"card"}, {"email", "pan"}):
            self.assertFalse(self.field("9000000001", categories=categories))
            self.assertFalse(list(spans("Phone: 2", categories=categories)))
        self.assertFalse(list(spans("Card: 2", categories={"india"})))
        self.assertEqual(self.field("9000000001", "Order ID", words=["9000000001"]),
                         [self.value])
        self.assertEqual(self.field("2025550147", categories={"international"}), [self.value])
