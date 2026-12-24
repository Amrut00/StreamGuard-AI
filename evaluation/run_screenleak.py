"""Score the frozen public sample and save local geometry and aggregate metrics."""

import argparse
import hashlib
import json

import cv2
import numpy as np

from prepare_screenleak import DIGEST, REV, ROOT
from run_webpii import PROJECT, CATEGORIES, engine, scan
from metrics import analyze, coverage_stats, ratio, totals
from report_webpii import mask_image


def summarize(images):
    boxes = [box for image in images for box in image["boxes"]]
    clean = [r for r in images if r["group"] == "clean"]
    latency = [r["scan_ms"] for r in images]
    return dict(
        successful=len(images), detection=totals(images, boxes),
        coverage=coverage_stats(boxes),
        by_category={c: coverage_stats([b for b in boxes if b["category"] == c])
                     for c in ("email", "phone")},
        excess_share=ratio(sum(r["excess"] for r in images), sum(r["masked"] for r in images)),
        clean=len(clean), unexpected=sum(r["masked"] > 0 for r in clean),
        ignored=sum(r["ignored"] for r in images),
        avg_ms=float(np.mean(latency)), median_ms=float(np.median(latency)),
        p95_ms=float(np.percentile(latency, 95)),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="screenleak-4.2.5")
    name = parser.parse_args().run
    if not name.startswith("screenleak-") or not name.replace("-", "").replace(".", "").isalnum():
        parser.error("Choose a fresh screenleak- run name")
    out = PROJECT / "outputs" / name
    data = (ROOT / "manifest.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Frozen manifest required")
    if out.exists():
        raise FileExistsError("Choose a new --run to preserve prior results")

    model = engine()
    providers = [p.session.session.get_providers()[0] for p in (model.text_det, model.text_rec)]
    images = []
    for row in json.loads(data):
        image = cv2.imread(str(ROOT / row["path"]))
        if image is None or hashlib.sha256(image).hexdigest() != row["pixel_sha256"]:
            raise ValueError("Frozen image required")
        model.text_rec.cache.clear()
        model.text_rec.used = 0
        native = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
        boxes, ms = scan(model, native, 0.5, [], CATEGORIES, threshold=4, edits=None)
        polygons = [b.points for b in boxes]
        if not np.isfinite(polygons).all():
            raise ValueError("Nonfinite coordinates")
        result = analyze(row, polygons, mask_image(row, polygons))
        images.append(dict(id=row["id"], group=row["group"], app=row["app"],
                           scan_ms=ms, polygons=polygons, **result))

    report = dict(revision=REV, manifest=DIGEST, providers=providers, **summarize(images))
    out.mkdir(parents=True, exist_ok=False)
    for filename, payload in (("summary", report), ("images", images)):
        (out / f"{filename}.json").write_text(
            json.dumps(payload, indent=2, allow_nan=False), encoding="utf8")
    print(providers, report["successful"], "images scored")


if __name__ == "__main__":
    main()
