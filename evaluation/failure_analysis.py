"""Audit the saved Phase 4.2 errors. No baseline files are changed."""

from collections import Counter
import csv
import hashlib
import json
from statistics import mean

import cv2
import numpy as np

from inspect_masks import estimate, mask_image
from prepare_webpii import load_test, selected_images
from trace_failures import OUT, baseline, manifest
from webpii_charts import bars

CLASSES = ("phone", "email", "card")
FN = ("No OCR region", "Recognition mismatch", "Confidence rejection", "Pattern or context",
      "Unsupported standalone phone", "Position or extent", "Field whitespace",
      "Annotation error", "Uncertain")
FP = ("Ordinary text", "Sensitive, low IoU", "Duplicate or fragment", "Oversized",
      "Possible missing annotation", "Uncertain")
# Six reviewed pixel templates on this pinned dataset. These hashes contain no OCR text.
HELP = {"0a412ac8ca", "a3f26e7ee5"}
BRAND = {"d5f0db7496", "4c2b52bde7", "bf3f974c71", "dd1a615d73"}


def diagnostic(name, digest):
    data = {}
    for line in (OUT / name).read_text(encoding="utf8").splitlines():
        r = json.loads(line)
        if r["baseline"] != digest or r["row"] in data:
            raise ValueError("Diagnostic records are stale or duplicated")
        data[r["row"]] = r
    return data


def aligned_lines(target, j, trace):
    if not trace or not trace["identical"] or not target["ink_box"]:
        return []
    l, t, r, b = target["ink_box"]
    aligned = []
    for line in trace["lines"]:
        if line["target"] != j:
            continue
        x, y, right, bottom = line["box"]
        overlap = max(0, min(r, right) - max(x, l)) * max(0, min(b, bottom) - max(y, t))
        if overlap >= 0.5 * (r - l) * (b - t):
            aligned.append(line)
    return aligned


def area(box):
    x, y, r, b = box
    return (r - x) * (b - y)


def cause(t, lines, identical):
    if t["matched"]:
        return "Matched"
    if not t["pixels"]:
        return "Uncertain"
    if t["covered"]:
        if (t["element"] == "input" and t["covered"] == t["pixels"]
                and area(t["ink_box"]) <= area(t["box"]) / 2):
            return "Field whitespace"
        return "Position or extent"
    if not identical:
        return "Uncertain"
    if not lines:
        return "No OCR region"
    accepted = [l for l in lines if l["confidence"] >= .5 and not l["empty"]]
    if any(l["exact"] for l in accepted):
        if t["category"] == "phone" and not t["standalone"]:
            return "Unsupported standalone phone"
        return "Pattern or context"
    if any(l["exact"] and l["confidence"] < .5 for l in lines):
        return "Confidence rejection"
    if len(lines) == 1 and (lines[0]["empty"] or lines[0]["similarity"] >= .6):
        return "Recognition mismatch"
    return "Uncertain"


def fp_cause(page, j, image):
    pred = page["predictions"][j]
    hits = [t for t in page["targets"] if t["overlaps"][j].get("padded_ink", 0)]
    if hits:
        t = max(hits, key=lambda obj: obj["overlaps"][j]["padded_ink"])
        if sum(o.get("padded_ink", 0) > 0 for o in t["overlaps"]) > 1:
            return "Duplicate or fragment"
        if pred["area"] > 2 * area(t["box"]):
            return "Oversized"
        return "Sensitive, low IoU"
    if image is None:
        return "Uncertain"
    x, y, w, h = pred["box"]
    if (x, y) in {(282, 692), (575, 651)} and w < 25:
        patch = image[y:y+24, x-118:x+88]
        templates = HELP
    elif 988 <= x <= 992 and 712 <= y <= 713 and w < 25:
        patch = image[710:731, 930:1050]
        templates = BRAND
    else:
        return "Uncertain"
    if hashlib.sha256(patch.tobytes()).hexdigest()[:10] in templates:
        return "Ordinary text"
    return "Uncertain"


def write_csv(name, rows):
    with (OUT / name).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def describe(targets):
    good = [t for t in targets if t["pixels"]]
    return dict(n=len(targets), estimated=len(good), hits=sum(bool(t["matched"]) for t in targets),
                missed=sum(not t["covered"] for t in good),
                partial=sum(0 < t["covered"] < t["pixels"] for t in good),
                full=sum(t["covered"] == t["pixels"] for t in good),
                full_fn=sum(not t["matched"] and t["covered"] == t["pixels"] for t in good),
                ink_share=sum(t["covered"] for t in good) / sum(t["pixels"] for t in good),
                mean_share=mean(t["covered"] / t["pixels"] for t in good))


def phone_groups(values):
    phones = [t for t in values if t["category"] == "phone"]
    groups = {}
    for t in phones:
        for field, label in [
            ("element", t["element"]), ("glyph height", str(t["glyph_height"]) + " px"),
            ("page height", "<1000" if t["height"] < 1000 else
             "1000-1499" if t["height"] < 1500 else "1500+"),
            ("standalone pattern", "accepted" if t["standalone"] else "rejected"),
            ("page variant", t["variant"].split("_")[0]),
        ]:
            groups.setdefault(f"{field} / {label}", []).append(t)
    return {name: describe(group) for name, group in sorted(groups.items())}


def tabulate(data, traces, records, shards):
    targets, extras = [], []
    review = {i for i, page in data.items()
              if any(p["false"] and not any(t["overlaps"][j].get("padded_ink") for t in page["targets"])
                     for j, p in enumerate(page["predictions"]))}
    # Only the non-overlapping predictions need a template check.
    images = iter(selected_images(shards, review))
    for i, page in data.items():
        trace = traces.get(i)
        same = bool(trace and trace["identical"])
        image = None
        if i in review:
            index, image = next(images)
            if i != index:
                raise ValueError("Unexpected order")
        for j, t in enumerate(page["targets"]):
            lines = aligned_lines(t, j, trace)
            reason = cause(t, lines, same)
            bounds = t["ink_box"]
            targets.append(dict(row=i, target=j, category=t["category"], element=t["element"],
                                variant=records[i]["variant"], height=records[i]["height"],
                                glyph_height=bounds[3]-bounds[1] if bounds else None,
                                matched=t["matched"], coverage=t["box_coverage"],
                                pixels=t["pixels"], covered=t["covered"], reason=reason,
                                aligned=len(lines) if same else None,
                                exact=any(l["exact"] for l in lines) if same else None,
                                standalone=t.get("standalone")))
        for j, p in enumerate(page["predictions"]):
            if p["false"]:
                related = {t["category"] for t in page["targets"]
                           if t["overlaps"][j].get("padded_ink", 0)}
                extras.append(dict(row=i, prediction=j, reason=fp_cause(page, j, image),
                                   linked_target="/".join(sorted(related)) or "none"))
    return targets, extras


def illustrations(targets, extras, records, predictions, shards):
    examples = {}
    for kind, rows in (("FN", targets), ("FP", extras)):
        for row in rows:
            if row["reason"] != "Matched":
                examples.setdefault((kind, row["reason"]), row)
    # Include partial leaks, a separate brand template, and one fragmented pair.
    for row in targets:
        if 0 < row["covered"] < row["pixels"]:
            examples["partial", str(row["row"])] = row
    for row in extras:
        if row["reason"] == "Ordinary text" and row["row"] >= 2642:
            examples.setdefault(("FP", "brand"), row)
    directory = OUT / "examples"
    directory.mkdir(exist_ok=True)
    for i, image in selected_images(shards, {r["row"] for r in examples.values()}):
        polygons = predictions[i]["polygons"]
        record = records[i]
        mask = mask_image(record, polygons)
        annotated = image.copy()
        annotated[mask] = annotated[mask] * .45 + np.array([205, 112, 0]) * .55
        for obj in record["targets"]:
            x, y, right, bottom = obj["box"]
            ink, _ = estimate(image, obj)
            if ink is not None:
                roi = annotated[y:bottom, x:right]
                roi[ink & ~mask[y:bottom, x:right]] = (0, 0, 230)
            cv2.rectangle(annotated, (x, y), (right-1, bottom-1), (47, 158, 33), 1)
        for (kind, name), r in examples.items():
            if r["row"] != i:
                continue
            if kind == "FP":
                points = np.rint(polygons[r["prediction"]]).astype(np.int32)
                x, y, w, h = cv2.boundingRect(points)
                right, bottom = x+w, y+h
            else:
                x, y, right, bottom = record["targets"][r["target"]]["box"]
            crop = np.s_[max(0, y-48):bottom+48, max(0, x-180):right+180]
            panel = np.vstack([image[crop], annotated[crop]])
            path = directory / f"{kind}_{i}_{name.replace(' ', '_')}.png"
            if not cv2.imwrite(str(path), panel):
                raise OSError("Failed to write local example")


def share(n, total):
    return f"{n}/{total} ({n / total:.1%})"


def report(stats):
    fns, fps = stats["fn"], stats["fp"]
    groups = ("all", *CLASSES)
    lines = [
        "# Phase 4.2.1 · WebPII failure analysis", "",
        "Official IoU 0.50 results remain 1,143 TP, 619 FP, 782 FN and 62.00% F1. "
        "This report explains geometric errors without rescoring the benchmark.", "",
        "## Misses by primary explanation", "",
        "| Explanation | All | Phone | Email | Card |",
        "|---|---:|---:|---:|---:|",
    ]
    for reason in FN:
        cells = [share(fns[k][reason], sum(fns[k].values())) for k in groups]
        lines.append("| " + reason + " | " + " | ".join(cells) + " |")
    lines += ["", "No OCR region means no sufficiently aligned region. A neighbouring label may "
              "overlap part of the value. Zero primary assignments do not rule out secondary causes.",
              "", "## Unmatched predictions", "",
              "The last four columns refer to overlapping estimated ink, not predicted categories.",
              "", "| Explanation | Total | Phone | Email | Card | No ink |",
              "|---|---:|---:|---:|---:|---:|"]
    for reason in FP:
        linked = " | ".join(share(group[reason], sum(group.values()))
                            for group in stats["fp_links"].values())
        lines.append(f"| {reason} | {share(fps[reason], sum(fps.values()))} | {linked} |")
    lines += [
        "", "## Contrast-based estimate, separate from official IoU", "",
        "IoU hits use the original unpadded geometry at 0.50. Estimated ink uses the padded union. "
        "Full despite FN counts unmatched targets whose estimated ink is completely covered.",
        "",
        "| Group | Boxes | IoU hits | Estimated full | Partial | Zero | Full despite FN | Ink share |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, g in {**stats["coverage"], **stats["phones"]}.items():
        lines.append(f"| {name} | {g['estimated']} | {g['hits']} | {g['full']} | {g['partial']} | "
                     f"{g['missed']} | {g['full_fn']} | {g['ink_share']:.2%} |")
    lines += [
        "", "Ink share pools contrast pixels. It is not a character-level privacy guarantee. "
        "Page variant describes the form, not whether the individual target is complete. "
        "The eligible phone values are ten digits without country prefixes or separators. "
        "No comparison with international, formatted or partial phone strings is possible. "
        "Glyph height estimates rendered size. All pages are 1,280 pixels wide.", "",
        "## Evidence from this pinned run", "",
        "All 308 uncovered phone inputs were read correctly at confidence above 0.99. "
        "Their bare numbers failed the standalone pattern. The matcher groups neighbouring boxes "
        "on the same line, so labels above fields may not help. The six completely missed emails "
        "had a detected label above the address but no aligned OCR region for the address.",
        "",
        "Manual review traced 125 ordinary-text masks to phone help links and 25 to payment "
        "brand descriptions. The partial phone/card rule accepts an opening parenthesis alone. "
        "Two masks jointly covered a single email. The remaining low-IoU and oversized masks "
        "intersected estimated strokes. See the CSVs for links to individual rows.",
        "",
        "## Independent diagnostic replay", "",
        f"{stats['same']} of {stats['replayed']} replayed images reproduced the original polygons exactly. "
        f"These timing means use a seeded sample of {stats['profile_n']} images on {', '.join(stats['provider'])}. "
        "They do not decompose the original 556.79 ms retrospectively.", "",
        "| Stage | Mean ms |", "|---|---:|",
    ]
    for key, value in stats["profile"].items():
        lines.append(f"| {key.replace('_', ' ')} | {value:.2f} |")
    lines += [
        "", "Mask rendering is outside scan time. Recognition and detection include library overhead.",
        "", "## Priorities", "",
        "1. High impact, medium effort. Test linking phone labels above inputs and recognizing "
        "domestic values in strong context. Include negative identifiers and order numbers.",
        "2. High impact, low effort. Test whether a parenthesis alone triggers masking of adjacent "
        "help or payment text. Include genuine partial numbers in regression fixtures.",
        "3. High measurement impact, medium effort. Validate glyph annotations independently, "
        "especially wide form controls, and add diverse independent negatives.",
        "4. Medium impact, medium effort. Inspect split or merged email recognition and character "
        "edges before changing polygon projection.",
        "5. Performance, medium effort. Profile recognition batches and repeated crops on a separate "
        "development set. Do not tune on this test set.",
        "", "Examples show the original crop above a mask overlay. Green outlines mark the "
        "annotations, blue indicates masks and red highlights estimated uncovered strokes.",
        "", "See evaluation/FAILURES.md for decision rules, manual checks and caveats.",
        "", "![Misses](fn.svg)", "", "![Unmatched predictions](fp.svg)",
    ]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")


def main():
    digest, predictions = baseline()
    # The manual template review and written conclusions apply only to this artifact.
    if digest != "ffe827a8d26ecd1089117dcf2007a4b6990edf141f5bdcfde52e5cf9ad36bb78":
        raise ValueError("Use the reviewed Phase 4.2 predictions for this report")
    data = diagnostic("geometry.jsonl", digest)
    traces = diagnostic("trace.jsonl", digest)
    records = manifest()
    _, shards = load_test()
    if list(data) != list(records):
        raise ValueError("Incomplete geometry")
    targets, extras = tabulate(data, traces, records, shards)
    misses = [t for t in targets if not t["matched"]]
    errors = {r["row"] for r in misses + extras}
    timing = [r["stages"] for r in traces.values() if r["profile"]]
    if (len(misses), len(extras), len(timing)) != (782, 619, 128) or not errors <= traces.keys():
        raise ValueError("Missing replay records or unexpected baseline")
    stats = dict(
        baseline=digest, replayed=len(traces), same=sum(t["identical"] for t in traces.values()),
        provider=sorted({t["provider"] for t in traces.values()}), profile_n=len(timing),
        profile={key: mean(t[key] for t in timing) for key in timing[0]},
        fn={k: Counter(t["reason"] for t in misses if k == "all" or t["category"] == k)
            for k in ("all", *CLASSES)},
        fp=Counter(r["reason"] for r in extras),
        fp_links={k: Counter(r["reason"] for r in extras if r["linked_target"] == k)
                  for k in (*CLASSES, "none")},
        coverage={k: describe([t for t in targets if k == "all" or t["category"] == k])
                  for k in ("all", *CLASSES)},
        phones=phone_groups(targets),
        formats=Counter((t["digits"], t["plain"], t["country"]) for page in data.values()
                        for t in page["targets"] if t["category"] == "phone"),
    )
    stats["formats"] = {str(k): v for k, v in stats["formats"].items()}
    write_csv("targets.csv", targets)
    write_csv("unmatched.csv", extras)
    write_csv("stages.csv", [dict(row=i, **t["stages"]) for i, t in traces.items() if t["profile"]])
    for name, keys, counts, label in [
        ("fn", FN, stats["fn"]["all"], "Unmatched ground-truth boxes"),
        ("fp", FP, stats["fp"], "Unmatched predictions"),
    ]:
        short = {"Unsupported standalone phone": "Phone format", "Possible missing annotation": "Missing label?",
                 "Duplicate or fragment": "Duplicate / fragment", "Confidence rejection": "Low confidence",
                 "Recognition mismatch": "OCR mismatch"}
        bars(OUT / f"{name}.svg", label, "Primary explanation at IoU 0.50 (number of cases)",
             [(short.get(k, k), counts[k], "#087e78") for k in keys])
    illustrations(targets, extras, records, predictions, shards)
    (OUT / "summary.json").write_text(json.dumps(stats, indent=2), encoding="utf8")
    report(stats)


if __name__ == "__main__":
    main()
