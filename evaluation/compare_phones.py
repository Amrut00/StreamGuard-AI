"""Pair a complete WebPII run with the frozen audit or another named run."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from failure_analysis import describe, diagnostic, fp_cause
from inspect_masks import measure
from prepare_webpii import load_test, selected_images
from run_webpii import DIGEST, OUT, manifest
from trace_failures import baseline, values


def compare_targets(before, after):
    """Count per-value transitions. A recovery requires all estimated strokes."""
    counts = Counter()
    for old, new in zip(before, after, strict=True):
        if not old["pixels"] or any(old[k] != new[k] for k in
                                   ("category", "box", "ink_box", "pixels", "element")):
            raise ValueError("Estimates must use identical, measurable targets")
        if old["category"] == "phone" and not old["covered"]:
            counts["original_phone_misses"] += 1
            counts["phones_recovered"] += new["covered"] == new["pixels"]
            counts["phones_partial"] += 0 < new["covered"] < new["pixels"]
            counts["phones_new_iou_hits"] += bool(new["matched"])
        if old["covered"] < old["pixels"] and new["covered"] == new["pixels"]:
            origin = "partial" if old["covered"] else "missed"
            counts[f"{origin}_{old['category']}_recovered"] += 1
        counts["reduced_foreground"] += new["covered"] < old["covered"]
        counts["lost_full_protection"] += old["covered"] == old["pixels"] > new["covered"]
        counts["lost_iou_hits"] += bool(old["matched"] and not new["matched"])
        counts["new_iou_hits"] += bool(new["matched"] and not old["matched"])
    return counts


def predictions(directory, records):
    raw = (directory / "predictions.json").read_bytes()
    run = json.loads(raw)
    if (run["manifest"] != DIGEST or [r["row"] for r in run["results"]] != list(records)
            or any("error" in r for r in run["results"])):
        raise ValueError("Comparison requires two complete runs on the same manifest")
    return hashlib.sha256(raw).hexdigest(), run["results"]


def check_scores(directory, targets, fp):
    summary = json.loads((directory / "summary.json").read_text(encoding="utf8"))
    primary = summary["detection"]["0.5"]
    if sum(fp.values()) != primary["fp"] or describe(targets)["hits"] != primary["tp"]:
        raise ValueError("Check scoring results against predictions")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default=OUT.name)
    parser.add_argument("--reference", help="Named baseline instead of the original audit")
    args = parser.parse_args()
    for name in (args.run, args.reference):
        if name is not None and (not name.startswith("webpii-") or Path(name).name != name):
            parser.error("Expected a webpii- run directory name")
    directory = OUT.parent / args.run
    records = manifest()
    candidate, results = predictions(directory, records)
    if args.reference:
        digest, reference = predictions(OUT.parent / args.reference, records)
    else:
        digest, _ = baseline()
        if digest != "ffe827a8d26ecd1089117dcf2007a4b6990edf141f5bdcfde52e5cf9ad36bb78":
            raise ValueError("Expected the original reviewed predictions")
        audit = diagnostic("geometry.jsonl", digest)
        if list(audit) != list(records):
            raise ValueError("Incomplete baseline geometry")
        reference = list(audit.values())

    rows, shards = load_test()
    before, after = [], []
    old_fp, new_fp = Counter(), Counter()
    for (i, image), result, ref in zip(selected_images(shards, records), results, reference, strict=True):
        record = records[i]
        if i != result["row"] or hashlib.sha256(image).hexdigest() != record["pixel_sha256"]:
            raise ValueError("Image mismatch")
        expected = values(rows[i], record)
        current = measure(record, image, result["polygons"], expected)
        previous = ref
        if args.reference:
            # Identical geometry on the same image yields identical pixel masks.
            previous = (current if result["polygons"] == ref["polygons"]
                        else measure(record, image, ref["polygons"], expected))
        before.extend(previous["targets"])
        after.extend(current["targets"])
        for page, counts in ((previous, old_fp), (current, new_fp)):
            for j, pred in enumerate(page["predictions"]):
                if pred["false"]:
                    counts[fp_cause(page, j, image)] += 1

    changes = compare_targets(before, after)
    if args.reference:
        check_scores(OUT.parent / args.reference, before, old_fp)
    elif changes["original_phone_misses"] != 308 or old_fp["Ordinary text"] != 150:
        raise ValueError("Unexpected baseline cohort")
    check_scores(directory, after, new_fp)
    print(json.dumps(dict(baseline=digest, candidate=candidate,
                          before=describe(before), after=describe(after), changes=changes,
                          old_fp=old_fp, new_fp=new_fp), indent=2))


if __name__ == "__main__":
    main()
