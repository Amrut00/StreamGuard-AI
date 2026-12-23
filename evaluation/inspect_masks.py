"""Measure image contrast inside annotations independently of any prediction."""

from trace_failures import OUT, BASE, baseline, manifest, values
from report_webpii import mask_image
from prepare_webpii import load_test, selected_images
from metrics import analyze, PRIMARY
from streamguard.privacy import spans

import csv
import hashlib
import json

import cv2
import numpy as np


def estimate(image, obj):
    """Return a conservative foreground proxy for a flat-background annotated crop."""
    x, y, right, bottom = obj["box"]
    patch = cv2.cvtColor(image[y:bottom, x:right], cv2.COLOR_BGR2GRAY)
    # Exclude the input outline. Text annotations have no form border.
    dx, dy = (3, 2) if obj["element"] == "input" else (0, 0)
    inner = patch[dy:len(patch)-dy, dx:patch.shape[1]-dx]
    bg = int(np.median(inner))
    diff = np.abs(inner.astype(np.int16) - bg)
    ink = np.zeros_like(patch, dtype=bool)
    ink[dy:len(patch)-dy, dx:patch.shape[1]-dx] = diff >= 45
    l, t, w, h = cv2.boundingRect(ink.astype(np.uint8))
    if (np.mean(diff < 15) < .45 or w < 20 or h < 5 or ink.sum() < 25
            or np.any(ink.sum(axis=1) > .85 * w)):
        return None, None
    return ink, [x + l, y + t, x + l + w, y + t + h]


def measure(record, image, polygons, expected):
    mask = mask_image(record, polygons)
    evaluation = analyze(record, polygons, mask)
    false = evaluation["metrics"][PRIMARY]["false"]
    targets = []
    for obj, gt, value in zip(record["targets"], evaluation["boxes"], expected, strict=True):
        x, y, right, bottom = obj["box"]
        ink, bounds = estimate(image, obj)
        details = dict(ink_box=bounds, pixels=0, covered=0, overlaps=[])
        if ink is not None:
            details.update(pixels=int(ink.sum()), covered=int((ink & mask[y:bottom, x:right]).sum()))
        if obj["category"] == "phone":
            details.update(digits=len(value), plain=value.isascii() and value.isdigit(),
                           country=value.startswith(("+", "00")), space=" " in value,
                           hyphen="-" in value, parentheses="(" in value or ")" in value,
                           standalone=bool(list(spans(value))))
        targets.append(dict(category=obj["category"], element=obj["element"], box=obj["box"],
                            matched=gt[PRIMARY], box_coverage=gt["coverage"], **details))
    predictions = []
    for index, polygon in enumerate(polygons):
        raw = mask_image_single(mask.shape, polygon)
        padded = mask_image(record, [polygon])
        info = dict(false=index in false, area=int(raw.sum()), box=cv2.boundingRect(raw))
        for target in targets:
            x, y, r, b = target["box"]
            ink, bounds = estimate(image, target)
            overlap = dict(intersection=int(raw[y:b, x:r].sum()))
            if ink is not None:
                overlap.update(raw_ink=int((raw[y:b, x:r] & ink).sum()),
                               padded_ink=int((padded[y:b, x:r] & ink).sum()))
            target["overlaps"].append(overlap)
        predictions.append(info)
    return dict(targets=targets, predictions=predictions)


def mask_image_single(shape, polygon):
    plane = np.zeros(shape, np.uint8)
    cv2.fillPoly(plane, [np.rint(polygon).astype(np.int32)], 1)
    return plane


def main():
    records = manifest()
    digest, predictions = baseline()
    rows, shards = load_test()
    with (BASE / "boxes.csv").open() as f:
        official = {(int(r["row"]), int(r["target"])): float(r["matched_iou_0.5"])
                    for r in csv.DictReader(f)}
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "geometry.jsonl").open("w", encoding="utf8") as stream:
        for i, image in selected_images(shards, records):
            record = records[i]
            if hashlib.sha256(image).hexdigest() != record["pixel_sha256"]:
                raise ValueError("Source mismatch")
            data = measure(record, image, predictions[i]["polygons"], values(rows[i], record))
            if any(t["matched"] != official[i, j] for j, t in enumerate(data["targets"])):
                raise ValueError("IoU mismatch")
            print(json.dumps(dict(row=i, baseline=digest, **data)), file=stream)


if __name__ == "__main__":
    main()
