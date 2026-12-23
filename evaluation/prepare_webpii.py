"""Prepare a deterministic local test subset. No model or application imports."""

from collections import Counter
import hashlib
import json
import math
import random

import cv2
import numpy as np
import pyarrow.parquet as pq

from download_webpii import REVISION, ROOT, SHARDS, verify

SEED = 42
SIZE = 500
OUT = ROOT / f"seed-{SEED}-{SIZE}"
SAMPLES = OUT / "visualizations"


def box_for(item, width, height):
    """Convert fractional CSS pixel xywh to a half-open native pixel rectangle."""
    coords = [item.get("bbox_" + k) for k in ("x", "y", "width", "height")]
    if not all(type(v) in (int, float) and math.isfinite(v) for v in coords):
        return None, "invalid"
    x, y, w, h = coords
    if w <= 0 or h <= 0 or not math.isfinite(x + w) or not math.isfinite(y + h):
        return None, "invalid"
    rect = [max(0, math.floor(x)), max(0, math.floor(y)),
            min(width, math.ceil(x + w)), min(height, math.ceil(y + h))]
    if rect[0] >= rect[2] or rect[1] >= rect[3]:
        return None, "invalid"
    if item.get("visible") is not True:
        return rect, "hidden"
    if (item.get("clipped") is not False or x < 0 or y < 0
            or x + w > width or y + h > height):
        return rect, "clipped"
    return rect, None


def draw_sample(image, record, directory=SAMPLES):
    """Draw on a copy so that the stored image remains untouched."""
    canvas = image.copy()
    if record["group"] == "negative":
        cv2.rectangle(canvas, (0, 0), (240, 28), (30, 95, 30), -1)
        cv2.putText(canvas, "Negative (reviewed)", (5, 21), 0, 0.6, (255, 255, 255), 1)
    for obj in record["targets"]:
        x, y, right, bottom = obj["box"]
        color = (40, 50, 220)
        cv2.rectangle(canvas, (x, y), (right - 1, bottom - 1), color, 2)
        label = obj["category"]
        origin = (x, y - 5 if y > 22 else min(bottom + 18, image.shape[0] - 2))
        for thickness, ink in [(4, (255, 255, 255)), (1, color)]:
            cv2.putText(canvas, label, origin, cv2.FONT_HERSHEY_SIMPLEX, 0.55, ink,
                        thickness, cv2.LINE_AA)
    if not cv2.imwrite(str(directory / f"{record['row']:04}.png"), canvas):
        raise OSError("Could not write visualization")


CATEGORIES = {
    "PII_EMAIL": "email", "PII_EMAIL2": "email", "PII_GIFT_EMAIL": "email",
    "PII_PHONE": "phone", "PII_PHONE_FORM": "phone", "PII_PHONE_ALT": "phone",
    "PII_CARD_NUMBER": "card",
}


def crop_hash(image, rect):
    x, y, right, bottom = rect
    return hashlib.sha256(image[y:bottom, x:right].tobytes()).digest()


def input_references(rows, shards, indices):
    """An input can have a value in the JSON before it is rendered on the page."""
    sources = {rows[i]["source_id"] for i in indices}
    refs = {i for i, row in enumerate(rows) if row["source_id"] in sources
            and row["variant"] in {"full", "empty"}
            and any(a["key"] in CATEGORIES and a["element_type"] == "input"
                    for a in json.loads(row["pii_elements_json"]))}
    hashes = {}
    for i, image in selected_images(shards, refs):
        row = rows[i]
        for item in json.loads(row["pii_elements_json"]):
            if item["key"] not in CATEGORIES or item["element_type"] != "input":
                continue
            rect, reason = box_for(item, image.shape[1], image.shape[0])
            if not reason:
                key = row["source_id"], item["key"], tuple(rect)
                hashes.setdefault(key, {})[row["variant"]] = crop_hash(image, rect)
    return hashes


def classify(item, row, image, rect, references):
    if item["key"] not in CATEGORIES:
        return "unsupported"
    if not (item.get("value") or "").strip():
        return "empty_value"
    if item["element_type"] == "input":
        key = row["source_id"], item["key"], tuple(rect)
        refs = references.get(key, {})
        current = crop_hash(image, rect)
        if current == refs.get("empty"):
            return "matches_empty"
        if current != refs.get("full") or "empty" not in refs:
            return "uncertain_input"
    elif item["element_type"] != "text":
        return "unknown_type"
    return None


def selected_images(shards, indices):
    """Read at most one compressed row group at a time, in official test order."""
    offset = 0
    for shard in shards:
        for group in range(shard.num_row_groups):
            count = shard.metadata.row_group(group).num_rows
            local = [i for i in range(count) if offset + i in indices]
            if local:
                images = shard.read_row_group(group, columns=["image"]).column("image")
                for i in local:
                    raw = images[i].as_py()["bytes"]
                    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    if image is None:
                        raise ValueError(f"Cannot decode row {offset + i}")
                    yield offset + i, image
            offset += count


def write_json(name, value, directory=OUT):
    (directory / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf8")


def load_test():
    shards = []
    rows = []
    columns = ["source_id", "variant", "page_type", "image_width", "image_height",
               "num_pii_elements", "pii_elements_json"]
    for name, digest in SHARDS.items():
        path = ROOT / name
        verify(path, digest)
        shard = pq.ParquetFile(path)
        shards.append(shard)
        rows.extend(shard.read(columns=columns).to_pylist())
    if len(rows) != 4481:
        raise ValueError("Unexpected WebPII test row count")
    return rows, shards


def prepare_records(rows, shards, indices):
    references = input_references(rows, shards, indices)
    records = []
    seen = {}
    counts = Counter()
    images_per_class = Counter()
    ignored = Counter()
    unsupported = Counter()
    for index, image in selected_images(shards, indices):
        row = rows[index]
        h, w = image.shape[:2]
        if (w, h) != (row["image_width"], row["image_height"]):
            raise ValueError(f"Unexpected dimensions for row {index}")
        digest = hashlib.sha256(image).hexdigest()
        key = (w, h, digest)
        record = {"row": index, "source_id": row["source_id"], "variant": row["variant"],
                  "width": w, "height": h, "pixel_sha256": digest, "duplicate_of": seen.get(key)}
        seen.setdefault(key, index)
        items = json.loads(row["pii_elements_json"])
        if len(items) != row["num_pii_elements"]:
            raise ValueError(f"PII count mismatch for row {index}")
        targets, exclusions = [], []
        for item in items:
            name = item["key"]
            rect, reason = box_for(item, w, h)
            if name not in CATEGORIES:
                unsupported[name] += 1
            reason = reason or classify(item, row, image, rect, references)
            if reason:
                ignored[reason] += 1
                exclusions.append({"key": name, "box": rect, "reason": reason})
            else:
                targets.append({"key": name, "category": CATEGORIES[name], "box": rect,
                                "element": item["element_type"]})
        counts.update(t["category"] for t in targets)
        images_per_class.update({t["category"] for t in targets})
        record.update(targets=targets, ignore=exclusions,
                      group="positive" if targets else "ignore" if items else "negative_candidate")
        records.append(record)
    if len(records) != len(indices):
        raise ValueError("Incomplete image selection")
    return records, counts, images_per_class, ignored, unsupported


def main():
    rows, shards = load_test()
    indices = set(random.Random(SEED).sample(range(len(rows)), SIZE))
    records, counts, images_per_class, ignored, unsupported = prepare_records(rows, shards, indices)
    SAMPLES.mkdir(parents=True, exist_ok=True)
    # Prefer different source pages and spread the inspection across categories.
    samples = []
    sources = set()
    for category in ("card", "email", "phone"):
        for rec in records:
            if rec["source_id"] in sources or rec["duplicate_of"] is not None:
                continue
            if any(t["category"] == category for t in rec["targets"]):
                samples.append(rec["row"])
                sources.add(rec["source_id"])
                if len(samples) >= {"card": 3, "email": 6, "phone": 10}[category]:
                    break
    if len(samples) != 10:
        raise ValueError("Not enough independent examples")
    lookup = {r["row"]: r for r in records}
    for index, image in selected_images(shards, set(samples)):
        draw_sample(image, lookup[index])
    summary = {
        "revision": REVISION, "split": "test", "seed": SEED, "size": SIZE,
        "test_rows": len(rows), "test_without_pii": sum(not r["num_pii_elements"] for r in rows),
        "source_pages": len({r["source_id"] for r in records}),
        "duplicate_images": SIZE - len(seen), "groups": Counter(r["group"] for r in records),
        "targets": counts, "images_per_category": images_per_class, "exclusions": ignored,
        "samples": samples,
        "selection_sha256": hashlib.sha256(json.dumps(sorted(indices)).encode()).hexdigest(),
    }
    write_json("manifest.json", records)
    write_json("summary.json", {**summary, "unsupported_keys": unsupported})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
