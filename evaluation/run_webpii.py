"""Run independent local production scans. Persist geometry and timing only."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import cv2
import numpy as np

from prepare_webpii import ROOT, load_test, selected_images

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from streamguard.ocr import engine, scan
from streamguard.privacy import CATEGORIES, censor

OUT = PROJECT / "outputs" / "webpii-4.2"
MANIFEST = ROOT / "full-test" / "manifest.json"
DIGEST = "79e4d01a8aa58d3b5abbfa0887a3924e805defc9eb5fcb6a1a566179945b4ea0"
PADDING = 6


def manifest():
    data = MANIFEST.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Expected the verified Phase 4.1.1 manifest")
    return {r["row"]: r for r in json.loads(data)}


def run_directory():
    """Keep the historic audit pinned to OUT even when running a new comparison."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default=OUT.name, help="Local webpii- output directory name")
    name = parser.parse_args().run
    if not name.startswith("webpii-") or Path(name).name != name:
        parser.error("Expected a webpii- run directory name")
    return OUT.parent / name


def main():
    destination = run_directory()
    start = perf_counter()
    if (destination / "predictions.json").exists():
        raise FileExistsError("Choose a fresh --run name to preserve existing results")
    rows = manifest()
    _, shards = load_test()
    destination.mkdir(parents=True, exist_ok=True)
    init = perf_counter()
    model = engine()
    init_seconds = perf_counter() - init
    providers = [p.session.session.get_providers()[0] for p in (model.text_det, model.text_rec)]
    print("Detection and recognition:", providers, flush=True)
    results = []
    begin = perf_counter()
    for index, image in selected_images(shards, rows):
        if hashlib.sha256(image).hexdigest() != rows[index]["pixel_sha256"]:
            raise ValueError(f"Pixel mismatch at row {index}")
        # Preserve production reuse inside one scan only.
        model.text_rec.cache.clear()
        model.text_rec.used = 0
        t = perf_counter()
        try:
            native = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
            boxes, ms = scan(model, native, 0.5, [], CATEGORIES, threshold=4, edits=None)
            censor(native, boxes, [], PADDING)
            elapsed = (perf_counter() - t) * 1000
            polygons = [b.points for b in boxes]
            if not np.isfinite(polygons).all():
                raise ValueError("Invalid prediction")
            results.append(dict(row=index, polygons=polygons, scan_ms=ms, processing_ms=elapsed))
        except Exception as exc:
            results.append(dict(row=index, error=type(exc).__name__))
        if len(results) % 50 == 0 or len(results) == 1:
            print(len(results), "processed,", sum("error" in r for r in results),
                  "failed,", round(perf_counter() - begin, 1), "seconds", flush=True)
    if len(results) != len(rows):
        raise ValueError("Incomplete test split")
    end = perf_counter()
    data = dict(manifest=DIGEST, providers=providers, init_s=init_seconds,
                scan_pass_s=end - begin, inference_run_s=end - start, results=results)
    (destination / "predictions.json").write_text(json.dumps(data, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    main()
