"""Exercise local inference on generated fictional data without saving pixels."""

import cv2
import numpy as np

from streamguard.ocr import engine, scan
from streamguard.privacy import CATEGORIES, censor

SAMPLES = [
    ("email", "demo@example.org"),
    ("international", "+1 202 555 0147"),
    ("card", "4111 1111 1111 1111"),
    ("keywords", "Project Orchid"),
    ("ordinary", "Today is sunny"),
]


def fixture():
    image = np.full((400, 860, 4), 255, np.uint8)
    for index, (_, text) in enumerate(SAMPLES):
        cv2.putText(image, text, (40, 60 + index * 75), cv2.FONT_HERSHEY_SIMPLEX,
                    1.35, (0, 0, 0, 255), 2, cv2.LINE_AA)
    return image


def check_labels(model):
    image = np.full((400, 1100, 4), 255, np.uint8)
    labels = ["Email: ", "Contact: ", "Card: "]
    for j, label in enumerate(labels):
        cv2.putText(image, label + SAMPLES[j][1], (20, 85 + 90 * j), 0, 1.35,
                    (0, 0, 0, 255), 2, cv2.LINE_AA)
    boxes, _ = scan(model, image, 0.5, [], CATEGORIES)
    masked = censor(image, boxes, [], 6)
    for j, label in enumerate(labels):
        y = 85 + 90 * j
        width = cv2.getTextSize(label, 0, 1.35, 2)[0][0]
        region = masked[y - 35:y + 15, 20 + width - 3:, 0]
        ink = image[y - 35:y + 15, 20 + width - 3:, 0] < 255
        kept = np.array_equal(image[y - 35:y + 15, :width - 10], masked[y - 35:y + 15, :width - 10])
        print(label, "label body preserved", kept, "value covered", not region[ink].any())


def main() -> None:
    model = engine()
    print("Provider", model.provider)
    image = fixture()
    times = []
    for _ in range(3):
        boxes, ms = scan(model, image, 0.5, ["Project Orchid"], CATEGORIES)
        times.append(ms)
    print(f"Mean OCR time over three scans: {np.mean(times):.1f} ms")
    for index, (label, _) in enumerate(SAMPLES):
        hit = any(top <= 45 + index * 75 <= bottom for _, top, _, bottom in boxes)
        print(label, "masked" if hit else "clear")
    check_labels(model)


if __name__ == "__main__":
    raise SystemExit(main())
