"""Refine all local WebPII test rows into a separate, deduplicated manifest."""

from collections import Counter, defaultdict
import hashlib
import json
import random

from prepare_webpii import (
    REVISION, ROOT, draw_sample, load_test, prepare_records, selected_images, write_json,
)

OUT = ROOT / "full-test"
# Pinned test indices reviewed as negative candidates, after pixel deduplication.
REVIEWED = {*range(795, 820), 2243, 2244, *range(2617, 2642)}
# In these pinned source pages the input clips the last characters internally,
# even though the form control itself is entirely on screen. Only apply this
# review to matching filled crops (the shared preparation step checks this).
CLIPPED_FIELDS = {(str(i), "card") for i in range(1500, 1525)} | {("1787", "email")}


def apply_review(records):
    for record in records:
        keep = []
        for target in record["targets"]:
            if (target["element"] == "input"
                    and (record["source_id"], target["category"]) in CLIPPED_FIELDS):
                record["ignore"].append({"key": target["key"], "box": target["box"],
                                         "reason": "rendered_clipped"})
            else:
                keep.append(target)
        if record["targets"] and not keep:
            record["group"] = "ignore"
        record["targets"] = keep


def signature(items):
    """Compare unordered multisets, including duplicate annotations."""
    return sorted(json.dumps(item, sort_keys=True) for item in items)


def deduplicate(records, rows):
    groups = defaultdict(list)
    for record in records:
        groups[record["pixel_sha256"], record["width"], record["height"]].append(record)
    unique, conflicts = [], []
    for members in groups.values():
        first = members[0].copy()
        first.pop("duplicate_of")
        first["duplicates"] = [r["row"] for r in members[1:]]
        if first["duplicates"]:
            raw, labels, targets = set(), set(), set()
            for member in members:
                items = json.loads(rows[member["row"]]["pii_elements_json"])
                # Compare source values in memory only. Never export them.
                raw.add(tuple(signature(items)))
                labels.add(tuple(signature(member["ignore"])))
                targets.add(tuple(signature(member["targets"])))
            if len(raw) > 1 or len(labels) > 1 or len(targets) > 1:
                conflicts.append({"row": first["row"], "duplicates": first["duplicates"],
                                  "raw": len(raw) > 1, "ignore": len(labels) > 1,
                                  "targets": len(targets) > 1})
                if len(targets) > 1 or len(labels) > 1 or (len(raw) > 1 and first["targets"]):
                    first["group"] = "conflict"
        if first["group"] == "negative_candidate":
            first["group"] = "negative" if first["row"] in REVIEWED else "unreviewed"
        unique.append(first)
    return unique, conflicts


def samples_for(eligible, rows):
    """Four distinct source pages per category and one of each negative layout."""
    pool = list(eligible)
    random.Random(42).shuffle(pool)
    samples = []
    sources = set()
    for category in ("card", "email", "phone"):
        candidates = [r for r in pool if any(t["category"] == category for t in r["targets"])]
        # Include text and input boxes where both are available.
        candidates.sort(key=lambda r: not any(t["element"] == "text" and t["category"] == category
                                               for t in r["targets"]))
        if category != "card":
            fields = [r for r in candidates if any(t["element"] == "input" and t["category"] == category
                                                  for t in r["targets"])]
            candidates[2:2] = fields[:2]
        selected = 0
        for r in candidates:
            if r["source_id"] in sources:
                continue
            samples.append(r["row"])
            sources.add(r["source_id"])
            selected += 1
            if selected == 4:
                break
    for layout in ("cart", "payment", "cross-sells"):
        samples.append(next(r["row"] for r in pool if r["group"] == "negative"
                            and rows[r["row"]]["page_type"] == layout))
    if len(set(samples)) != 15:
        raise ValueError("Expected 15 different examples")
    return sorted(samples)


def summarize(group):
    return {
        "images": len(group),
        "groups": Counter(r["group"] for r in group),
        "targets": Counter(t["category"] for r in group for t in r["targets"]),
        "images_per_category": Counter(c for r in group for c in {t["category"] for t in r["targets"]}),
        "ignore_reasons": Counter(i["reason"] for r in group for i in r["ignore"]),
    }


def assemble(records, rows, shards):
    apply_review(records)
    write_json("audit.json", records, OUT)
    unique, conflicts = deduplicate(records, rows)
    eligible = [r for r in unique if r["group"] in {"positive", "negative"}]
    samples = samples_for(eligible, rows)
    directory = OUT / "visualizations"
    directory.mkdir(parents=True, exist_ok=True)
    lookup = {r["row"]: r for r in eligible}
    for index, image in selected_images(shards, set(samples)):
        draw_sample(image, lookup[index], directory)
    write_json("conflicts.json", conflicts, OUT)
    write_json("manifest.json", eligible, OUT)
    summary = {
        "revision": REVISION,
        "split": "test",
        "source_rows": summarize(records),
        "duplicates_removed": len(records) - len(unique),
        "duplicate_groups": sum(bool(r["duplicates"]) for r in unique),
        "conflicting_groups": len(conflicts),
        "unique": summarize(unique),
        "eligible": summarize(eligible),
        "samples": samples,
        "manifest_sha256": hashlib.sha256((OUT / "manifest.json").read_bytes()).hexdigest(),
    }
    write_json("summary.json", summary, OUT)
    print(json.dumps(summary, indent=2))


def main():
    rows, shards = load_test()
    records, *_ = prepare_records(rows, shards, range(len(rows)))
    OUT.mkdir(parents=True, exist_ok=True)
    assemble(records, rows, shards)


if __name__ == "__main__":
    main()
