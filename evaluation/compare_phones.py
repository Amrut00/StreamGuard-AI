"""Pair a complete WebPII run with the frozen pre-4.2.2 foreground audit."""

from collections import Counter
import hashlib
import json

from failure_analysis import describe, diagnostic, fp_cause
from inspect_masks import measure
from prepare_webpii import load_test, selected_images
from run_webpii import DIGEST, manifest, run_directory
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
        counts["reduced_foreground"] += new["covered"] < old["covered"]
        counts["lost_full_protection"] += old["covered"] == old["pixels"] > new["covered"]
        counts["lost_iou_hits"] += bool(old["matched"] and not new["matched"])
        counts["new_iou_hits"] += bool(new["matched"] and not old["matched"])
    return counts


def main():
    directory = run_directory()
    records = manifest()
    digest, _ = baseline()
    if digest != "ffe827a8d26ecd1089117dcf2007a4b6990edf141f5bdcfde52e5cf9ad36bb78":
        raise ValueError("Expected the original reviewed predictions")
    reference = diagnostic("geometry.jsonl", digest)
    raw = (directory / "predictions.json").read_bytes()
    run = json.loads(raw)
    if (run["manifest"] != DIGEST or list(reference) != list(records)
            or [r["row"] for r in run["results"]] != list(records)
            or any("error" in r for r in run["results"])):
        raise ValueError("Comparison requires two complete runs on the same manifest")

    rows, shards = load_test()
    before, after = [], []
    old_fp, new_fp = Counter(), Counter()
    for (i, image), result in zip(selected_images(shards, records), run["results"], strict=True):
        record = records[i]
        if i != result["row"] or hashlib.sha256(image).hexdigest() != record["pixel_sha256"]:
            raise ValueError("Image mismatch")
        previous = reference[i]
        current = measure(record, image, result["polygons"], values(rows[i], record))
        before.extend(previous["targets"])
        after.extend(current["targets"])
        for page, counts in ((previous, old_fp), (current, new_fp)):
            for j, pred in enumerate(page["predictions"]):
                if pred["false"]:
                    counts[fp_cause(page, j, image)] += 1

    changes = compare_targets(before, after)
    if changes["original_phone_misses"] != 308 or old_fp["Ordinary text"] != 150:
        raise ValueError("Unexpected baseline cohort")
    summary = json.loads((directory / "summary.json").read_text(encoding="utf8"))
    primary = summary["detection"]["0.5"]
    if (sum(new_fp.values()) != primary["fp"] or describe(after)["hits"] != primary["tp"]):
        raise ValueError("Check scoring results against predictions")
    print(json.dumps(dict(baseline=digest, candidate=hashlib.sha256(raw).hexdigest(),
                          before=describe(before), after=describe(after), changes=changes,
                          old_fp=old_fp, new_fp=new_fp), indent=2))


if __name__ == "__main__":
    main()
