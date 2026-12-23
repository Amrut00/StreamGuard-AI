"""Replay frozen failure pages locally. No recognized strings leave memory."""

import csv
from collections import Counter
from contextlib import ExitStack
from difflib import SequenceMatcher
import hashlib
import importlib
import json
import random
import re
from time import perf_counter
from unittest.mock import patch

import cv2
import numpy as np

from run_webpii import DIGEST, OUT as BASE, PADDING, manifest
from prepare_webpii import box_for, load_test, selected_images
from streamguard import ocr, privacy

OUT = BASE.parent / "webpii-4.2.1"


def baseline():
    data = (BASE / "predictions.json").read_bytes()
    run = json.loads(data)
    if run["manifest"] != DIGEST:
        raise ValueError("Wrong prediction manifest")
    return hashlib.sha256(data).hexdigest(), {p["row"]: p for p in run["results"]}


def values(row, record):
    items = json.loads(row["pii_elements_json"])
    return [next(a["value"] for a in items if a["key"] == target["key"]
                 and box_for(a, record["width"], record["height"])[0] == target["box"])
            for target in record["targets"]]


def normal(text, kind):
    if kind == "email":
        return "".join(text.lower().split())
    return re.sub(r"\D", "", text)


def evidence(record, expected, trace):
    lines = []
    for points, text, score in zip(trace["boxes"], trace["texts"], trace["scores"], strict=True):
        x, y, r, b = map(int, ocr.Quad.from_points(points))
        for j, obj in enumerate(record["targets"]):
            l, t, right, bottom = obj["box"]
            if min(r, right) <= max(l, x) or min(b, bottom) <= max(t, y):
                continue
            want = normal(expected[j], obj["category"])
            got = normal(text, obj["category"])
            lines.append(dict(target=j, box=[x, y, r, b], confidence=float(score),
                              exact=bool(want and want in got), empty=not text.strip(),
                              similarity=round(SequenceMatcher(None, want, got).ratio(), 3),
                              standalone=bool(list(privacy.spans(text)))))
    return lines


def instrument(stack, module, name, trace, key):
    original = getattr(module, name)

    def observe(*args, **kwargs):
        start = perf_counter()
        result = original(*args, **kwargs)
        trace["times"][key] += 1000 * (perf_counter() - start)
        if key == "recognition":
            trace["texts"] = tuple(result.txts or ())
            trace["scores"] = tuple(result.scores or ())
        elif key == "map":
            trace["boxes"] = result.copy()
        elif key == "early" and result is not None:
            trace["early"].add(result)
        elif key == "polygon":
            trace["origins"][result] = list(map(int, args[0]))
        return result

    stack.enter_context(patch.object(module, name, observe))


def main():
    digest, predictions = baseline()
    records = manifest()
    rows, shards = load_test()
    with (BASE / "images.csv").open() as stream:
        errors = {int(r["row"]) for r in csv.DictReader(stream)
                  if int(r["fp_0.5"]) or int(r["fn_0.5"])}
    profile = set(random.Random(42).sample(sorted(records), 128))
    indices = errors | profile
    model = ocr.engine()
    trace = {}
    OUT.mkdir(exist_ok=True, parents=True)
    print(model.provider, len(errors), "failure pages,", len(indices), "replay pages", flush=True)
    with ExitStack() as stack, (OUT / "trace.jsonl").open("w", encoding="utf8") as stream:
        for module, name, key in [
            (model, "preprocess_img", "resize"), (model, "detect_and_crop", "detection"),
            (model, "recognize_txt", "recognition"), (model, "calc_word_boxes", "characters"),
            (importlib.import_module("rapidocr.main"), "map_boxes_to_original", "map"),
            (ocr, "detect", "privacy"), (privacy, "precise_box", "polygon"),
            (privacy, "early_ink", "early"),
        ]:
            instrument(stack, module, name, trace, key)
        for n, (i, image) in enumerate(selected_images(shards, indices), 1):
            record = records[i]
            if hashlib.sha256(image).hexdigest() != record["pixel_sha256"]:
                raise ValueError(f"Pixel mismatch at {i}")
            native = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
            model.text_rec.cache.clear()
            model.text_rec.used = 0
            trace.clear()
            trace.update(times=Counter(), origins={}, early=set(), texts=[], scores=[], boxes=[])
            boxes, ms = ocr.scan(model, native, 0.5, [], privacy.CATEGORIES, threshold=4, edits=None)
            start = perf_counter()
            privacy.censor(native, boxes, [], PADDING)
            mask_ms = (perf_counter() - start) * 1000
            times = trace["times"]
            stages = dict(preprocessing=model.profile[0] + times["resize"],
                          detection_crop=times["detection"], recognition=times["recognition"],
                          character_geometry=times["characters"],
                          privacy_rules=times["privacy"] - times["polygon"],
                          polygon=times["polygon"])
            stages.update(other=ms - sum(stages.values()), scan=ms, masking=mask_ms)
            result = dict(row=i, baseline=digest, profile=i in profile, provider=model.provider,
                          identical=np.array_equal([b.points for b in boxes], predictions[i]["polygons"]),
                          stages=stages, lines=evidence(record, values(rows[i], record), trace),
                          origins=[trace["origins"].get(b) for b in boxes],
                          early=[b in trace["early"] for b in boxes])
            print(json.dumps(result, allow_nan=False), file=stream, flush=True)
            if n % 100 == 0 or n == 1:
                print(n, "replayed", flush=True)


if __name__ == "__main__":
    main()
