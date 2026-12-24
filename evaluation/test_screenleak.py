"""Check native pixel coordinates, exclusions and annotation privacy."""

import unittest

from prepare_screenleak import convert


class ScreenLeakTest(unittest.TestCase):
    def setUp(self):
        self.item = dict(id="fixture", image_path="corpus/sample/images/a.png",
                         width_px=100, height_px=50, app="test", template="mock",
                         device_scale_factor=2, spans=[])

    def test_groups_and_coordinates(self):
        self.assertEqual(convert(self.item)["group"], "clean")
        self.item["spans"].append(dict(label="secret", bbox=[1, 2, 3, 4]))
        self.assertEqual(convert(self.item)["group"], "unsupported")
        for label in ("private_email", "private_phone"):
            self.item["spans"].append(dict(label=label, text="hidden", bbox=[70, 10, 30, 40]))
        row = convert(self.item)
        self.assertEqual(row["group"], "positive")
        self.assertEqual(len(row["ignore"]), 1)
        self.assertEqual([t["category"] for t in row["targets"]], ["email", "phone"])
        self.assertEqual(row["targets"][0]["box"], [70, 10, 100, 50])
        self.assertNotIn("hidden", str(row))

    def test_invalid(self):
        for box in ([0, 0, 0, 2], [-1, 1, 2, 2], [1, 1, 100, 10]):
            self.item["spans"] = [dict(label="private_phone", bbox=box)]
            with self.assertRaises(ValueError):
                convert(self.item)
