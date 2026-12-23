"""Score frozen WebPII outputs without rerunning OCR."""

import csv
import json
from time import perf_counter

import cv2
import numpy as np

from run_webpii import DIGEST, OUT, PADDING, manifest, run_directory
from prepare_webpii import load_test, selected_images
from streamguard.geometry import Quad
from streamguard.privacy import censor
from metrics import PRIMARY, THRESHOLDS, analyze, coverage_stats, mean, ratio, totals
from webpii_charts import charts


def write_csv(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def mask_image(row, polygons):
    # Redact white pixels to distinguish new black ink from existing black text.
    white = np.full((row["height"], row["width"], 4), 255, np.uint8)
    return censor(white, [Quad.from_points(p) for p in polygons], [], PADDING)[:, :, 0] == 0


def score(rows, run):
    predictions = run["results"]
    if run["manifest"] != DIGEST or [p["row"] for p in predictions] != list(rows):
        raise ValueError("Predictions and manifest do not align")
    images, boxes, failed = [], [], []
    for pred in predictions:
        row = rows[pred["row"]]
        if "error" in pred:
            failed.append(pred)
            continue
        mask = mask_image(row, pred["polygons"])
        result = analyze(row, pred["polygons"], mask)
        objects = result.pop("boxes")
        for i, obj in enumerate(objects):
            boxes.append({"row": row["row"], "target": i, **obj})
        images.append(dict(row=row["row"], group=row["group"], targets=len(objects),
                           predictions=len(pred["polygons"]), scan_ms=pred["scan_ms"],
                           processing_ms=pred["processing_ms"], **result))
    if not images:
        raise ValueError("No successful images")
    return images, boxes, failed


def summary(run, images, boxes, failed):
    detection = totals(images, boxes)
    negatives = [r for r in images if r["group"] == "negative"]
    areas = {key: sum(r[key] for r in images) for key in
             ("target_area", "target_covered", "masked", "outside", "ordinary", "excess")}
    areas.update(union_coverage=ratio(areas["target_covered"], areas["target_area"]),
                 excess_mask_share=ratio(areas["excess"], areas["masked"]),
                 excess_ordinary_share=ratio(areas["excess"], areas["ordinary"]))
    latency = [r["scan_ms"] for r in images]
    return dict(
        manifest=DIGEST, providers=run["providers"], successful=len(images), failures=failed,
        init_s=run["init_s"], scan_pass_s=run["scan_pass_s"], inference_run_s=run["inference_run_s"],
        mean_scan_ms=mean(latency), p95_scan_ms=float(np.percentile(latency, 95)),
        mean_processing_ms=mean(r["processing_ms"] for r in images),
        detection=detection, coverage=coverage_stats(boxes), area=areas,
        negative_images=len(negatives), unexpected=sum(r["masked"] > 0 for r in negatives),
        ignored_predictions=sum(r["ignored"] for r in images),
        unmatched_but_covered=sum(b[PRIMARY] == 0 and b["coverage"] >= .95 for b in boxes),
        by_category={k: coverage_stats([b for b in boxes if b["category"] == k])
                     for k in ("phone", "email", "card")},
        by_element={k: dict(coverage_stats([b for b in boxes if b["element"] == k]),
                            hits=sum(b[PRIMARY] > 0 and b["element"] == k for b in boxes))
                    for k in ("input", "text")},
    )


def examples(rows, run, images, boxes):
    """Pick first and middle qualifying images in test order, no hand selection."""
    cases = {
        "success": [b["row"] for b in boxes if b[PRIMARY] and b["coverage"] >= .95],
        "missed": [b["row"] for b in boxes if b["coverage"] == 0],
        "partial": [b["row"] for b in boxes if 0 < b["coverage"] < .95],
        "false_positive": [r["row"] for r in images if r["metrics"][PRIMARY]["fp"]],
    }
    selection = {}
    for label, ids in cases.items():
        ids = list(dict.fromkeys(ids))
        if ids:
            for i in {ids[0], ids[len(ids) // 2]}:
                selection.setdefault(i, []).append(label)
    destination = OUT / "examples"
    destination.mkdir(exist_ok=True)
    _, shards = load_test()
    predictions = {r["row"]: r for r in run["results"]}
    scores = {r["row"]: r for r in images}
    for i, image in selected_images(shards, set(selection)):
        row = rows[i]
        polygons = predictions[i]["polygons"]
        mask = mask_image(row, polygons)
        image[mask] = (image[mask] * .45 + np.array([215, 130, 0]) * .55).astype(np.uint8)
        for obj in row["targets"]:
            x, y, right, bottom = obj["box"]
            cv2.rectangle(image, (x, y), (right - 1, bottom - 1), (60, 185, 30), 2)
        for j in scores[i]["metrics"][PRIMARY]["false"]:
            cv2.polylines(image, [np.rint(polygons[j]).astype(np.int32)], True, (30, 30, 230), 2)
        for label in selection[i]:
            path = destination / f"{label}_{i:04}.png"
            if not cv2.imwrite(str(path), image):
                raise OSError("Cannot save local example")
    return selection


def percent(value):
    return "n/a" if value is None else f"{100 * value:.2f}%"


def report(s):
    c, area = s["coverage"], s["area"]
    lines = [
        "# StreamGuard AI · WebPII detection and redaction",
        "",
        f"Evaluated {s['successful']} images with {len(s['failures'])} failures. "
        f"Detection and recognition used {' and '.join(s['providers'])}.",
        "",
        "## One-to-one localization",
        "",
        "| IoU | TP | FP | FN | Micro P / R / F1 | Image macro P / R / F1 | Mean matched IoU |",
        "|---|---:|---:|---:|---|---|---:|",
    ]
    for threshold, m in s["detection"].items():
        scores = [" / ".join(percent(x) for x in m[key].values()) for key in ("micro", "macro")]
        lines.append(f"| {threshold} | {m['tp']} | {m['fp']} | {m['fn']} | {scores[0]} | "
                     f"{scores[1]} | {percent(m['matched_iou'])} |")
    lines += ["", "## Recall by ground-truth category", "",
              "| Category | Boxes | IoU 0.30 | IoU 0.50 | IoU 0.75 | ≥95% covered |",
              "|---|---:|---:|---:|---:|---:|"]
    for key, group in s["by_category"].items():
        cells = " | ".join(percent(m["categories"][key]["recall"]) for m in s["detection"].values())
        lines.append(f"| {key} | {group['boxes']} | {cells} | {percent(group['protected_rate'])} |")
    primary = s["detection"][PRIMARY]
    lines += [
        "", f"At IoU 0.50 category macro recall was {percent(primary['category_macro_recall'])}. "
        f"{s['ignored_predictions']} predictions were ignored. Predictions carry no category.",
        "", "## Privacy coverage", "",
        f"Mean box coverage was {percent(c['mean'])}. The mask covered "
        f"{percent(area['union_coverage'])} of all target pixels by box union. "
        f"{c['protected']}/{c['boxes']} boxes reached 95% ({percent(c['protected_rate'])}). "
        f"{c['missed']} had zero coverage, {c['partial']} partial and {c['full']} complete coverage.",
        "",
        f"{area['outside']:,} masked pixels were outside targets. After excluding ignore regions, "
        f"{area['excess']:,} were excess ({percent(area['excess_mask_share'])} of all masked pixels, "
        f"{percent(area['excess_ordinary_share'])} of eligible background). "
        f"{s['unexpected']}/{s['negative_images']} negative images had masks. All negatives come "
        "from three Amazon layouts, so broader false-alarm rates remain unknown.",
        "", "## Interpretation", "",
        f"{s['unmatched_but_covered']} boxes without a match at 0.50 still reached 95% coverage. "
        "A loose mask can trigger both a false positive and a missed target. Input boxes can include "
        "empty space. These measurements do not show whether individual characters were legible.",
        "",
    ]
    for kind, group in s["by_element"].items():
        lines.append(f"- {kind} regions had {group['hits']}/{group['boxes']} matches at 0.50 "
                     f"and {group['missed']} completely uncovered boxes.")
    lines += [
        "", "## Timing", "",
        f"Initialization {s['init_s']:.2f} s. Image pass {s['scan_pass_s']:.2f} s. "
        f"Scoring and artifacts {s['scoring_s']:.2f} s. Total {s['total_s']:.2f} s. "
        f"Mean/P95 scan {s['mean_scan_ms']:.2f}/{s['p95_scan_ms']:.2f} ms. "
        f"Mean processing {s['mean_processing_ms']:.2f} ms per successful image.",
        "", "## Method", "",
        "Native images, independent scans, defaults 1280 / 0.5 / 4. Maximum-cardinality matching "
        "uses unpadded raster polygons. Predictions with zero target overlap and at least half "
        "their area in ignored regions are excluded. Macro means omit undefined ratios. "
        "Privacy uses the combined production masks with six pixels of padding.",
        "", "Examples use green target outlines, blue mask tint and red unmatched predictions.",
    ]
    for name in ("categories", "localization", "coverage", "latency", "errors"):
        lines.extend(["", f"![{name}]({name}.svg)"])
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")


def main():
    global OUT
    OUT = run_directory()
    if (OUT / "summary.json").exists():
        raise FileExistsError("Rescore a copy of predictions.json under a fresh --run name")
    start = perf_counter()
    rows = manifest()
    run = json.loads((OUT / "predictions.json").read_text(encoding="utf8"))
    images, boxes, failed = score(rows, run)
    stats = summary(run, images, boxes, failed)
    flat = []
    for image in images:
        line = {k: v for k, v in image.items() if k != "metrics"}
        for threshold, metrics in image["metrics"].items():
            line.update({f"{key}_{threshold}": v for key, v in metrics.items() if key != "false"})
        flat.append(line)
    write_csv("images.csv", flat)
    write_csv("boxes.csv", [{f"matched_iou_{k}" if isinstance(k, float) else k: v
                            for k, v in b.items()} for b in boxes])
    write_csv("localization.csv", [
        dict(iou=t, tp=m["tp"], fp=m["fp"], fn=m["fn"], **m["micro"],
             **{f"macro_{key}": value for key, value in m["macro"].items()},
             matched_iou=m["matched_iou"], category_macro_recall=m["category_macro_recall"])
        for t, m in stats["detection"].items()])
    write_csv("categories.csv", [
        dict(iou=t, category=k, **group) for t, m in stats["detection"].items()
        for k, group in m["categories"].items()])
    stats["examples"] = examples(rows, run, images, boxes)
    charts(OUT, stats, images, boxes)
    stats["scoring_s"] = perf_counter() - start
    stats["total_s"] = stats["inference_run_s"] + stats["scoring_s"]
    report(stats)
    (OUT / "summary.json").write_text(json.dumps(stats, indent=2, allow_nan=False), encoding="utf8")
    print(f"Report saved to outputs/{OUT.name}/report.md")


if __name__ == "__main__":
    main()
