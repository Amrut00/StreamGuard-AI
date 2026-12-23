"""Pixel-grid localization and redaction metrics. No OCR or model dependency."""

import cv2
import numpy as np

THRESHOLDS = (0.3, 0.5, 0.75)
PRIMARY = 0.5


def ratio(a, b):
    return a / b if b else None


def rates(tp, fp, fn):
    return dict(precision=ratio(tp, tp + fp), recall=ratio(tp, tp + fn),
                f1=ratio(2 * tp, 2 * tp + fp + fn))


def match(ious, threshold):
    """Maximum-cardinality one-to-one matching, preferring higher IoU edges."""
    owner = {}
    edges = [sorted((j for j, v in enumerate(row) if v >= threshold),
                    key=lambda j: -row[j]) for row in ious]

    def assign(i, visited):
        for j in edges[i]:
            if j in visited:
                continue
            visited.add(j)
            if j not in owner or assign(owner[j], visited):
                owner[j] = i
                return True
        return False

    for i in sorted(range(len(ious)), key=lambda i: -max(ious[i], default=0)):
        assign(i, set())
    return owner  # target index -> prediction index


def rectangle_mask(shape, objects):
    mask = np.zeros(shape, dtype=bool)
    for obj in objects:
        if obj["box"] is not None:
            x, y, right, bottom = obj["box"]
            mask[y:bottom, x:right] = True
    return mask


def analyze(record, polygons, redacted):
    """Score raw polygons for detection and the actual padded union for privacy."""
    truth = record["targets"]
    target = rectangle_mask(redacted.shape, truth)
    ignore = rectangle_mask(redacted.shape, record["ignore"]) & ~target
    coverage = []
    for obj in truth:
        x, y, right, bottom = obj["box"]
        patch = redacted[y:bottom, x:right]
        coverage.append({"category": obj["category"], "element": obj["element"],
                         "pixels": patch.size, "covered": int(np.count_nonzero(patch)),
                         "coverage": float(patch.mean())})

    ious, skipped = [], set()
    mask = np.zeros(redacted.shape, np.uint8)
    for i, polygon in enumerate(polygons):
        mask.fill(0)
        cv2.fillPoly(mask, [np.rint(polygon).astype(np.int32)], 1)
        area = cv2.countNonZero(mask)
        scores = []
        for obj, gt in zip(truth, coverage):
            x, y, right, bottom = obj["box"]
            intersection = cv2.countNonZero(mask[y:bottom, x:right])
            scores.append(intersection / (area + gt["pixels"] - intersection))
        # Never forgive a localization error on a supported target.
        if area and not any(scores) and np.count_nonzero(mask & ignore) * 2 >= area:
            skipped.add(i)
        ious.append(scores)

    measured = {}
    for threshold in THRESHOLDS:
        pairs = match(ious, threshold)
        tp = len(pairs)
        false = sorted(set(range(len(polygons))) - skipped - set(pairs.values()))
        measured[threshold] = dict(tp=tp, fp=len(false), fn=len(truth) - tp, false=false,
                                   **rates(tp, len(false), len(truth) - tp))
        for j, gt in enumerate(coverage):
            gt[threshold] = ious[pairs[j]][j] if j in pairs else 0.0
    return dict(boxes=coverage, metrics=measured, ignored=len(skipped),
                masked=int(np.count_nonzero(redacted)),
                outside=int(np.count_nonzero(redacted & ~target)),
                excess=int(np.count_nonzero(redacted & ~(target | ignore))),
                ordinary=int(np.count_nonzero(~(target | ignore))),
                target_area=int(np.count_nonzero(target)),
                target_covered=int(np.count_nonzero(target & redacted)))


def mean(values):
    defined = [v for v in values if v is not None]
    return float(np.mean(defined)) if defined else None


def totals(images, boxes):
    """Pool counts for micro rates. Average defined per-image rates for macro."""
    result = {}
    for threshold in THRESHOLDS:
        rows = [image["metrics"][threshold] for image in images]
        counts = {key: sum(r[key] for r in rows) for key in ("tp", "fp", "fn")}
        micro = rates(**counts)
        categories = {}
        for name in ("phone", "email", "card"):
            group = [b for b in boxes if b["category"] == name]
            hits = sum(b[threshold] > 0 for b in group)
            categories[name] = dict(targets=len(group), hits=hits, missed=len(group) - hits,
                                    recall=ratio(hits, len(group)))
        result[threshold] = dict(
            **counts, micro=micro, categories=categories,
            macro={key: mean(r[key] for r in rows) for key in micro},
            macro_n={key: sum(r[key] is not None for r in rows) for key in micro},
            category_macro_recall=mean(c["recall"] for c in categories.values()),
            matched_iou=mean(b[threshold] for b in boxes if b[threshold] > 0),
        )
    return result


def coverage_stats(boxes):
    values = [b["coverage"] for b in boxes]
    return dict(boxes=len(values), mean=mean(values), missed=values.count(0),
                partial=sum(0 < v < 1 for v in values), full=values.count(1),
                protected=sum(v >= 0.95 for v in values),
                protected_rate=mean(v >= 0.95 for v in values))
