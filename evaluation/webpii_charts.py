"""Write standalone SVG charts without a plotting dependency."""

from html import escape

import numpy as np


def bars(path, title, subtitle, rows, percentage=False):
    height = 112 + len(rows) * 38
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 {height}" '
        f'width="840" height="{height}" font-family="Segoe UI,Arial,sans-serif" fill="#16304a">',
        '<rect width="100%" height="100%" fill="#f7fafc"/>',
        f'<text x="24" y="34" font-size="22" font-weight="bold">{escape(title)}</text>',
        f'<text x="24" y="61" font-size="14">{escape(subtitle)}</text>',
    ]
    maximum = 1 if percentage else max([1] + [v for _, v, _ in rows])
    for index, (label, value, color) in enumerate(rows):
        y = 82 + index * 38
        text = "n/a" if value is None else f"{value:.2%}" if percentage else f"{value:,}"
        width = (value or 0) / maximum * 510
        svg += [
            f'<text x="24" y="{y+16}" font-size="15">{escape(label)}</text>',
            f'<rect x="204" y="{y}" width="510" height="22" rx="3" fill="#e1e9f0"/>',
            f'<rect x="204" y="{y}" width="{width:.3f}" height="22" rx="3" fill="{color}"/>',
            f'<text x="814" y="{y+16}" font-size="15" text-anchor="end">{text}</text>',
        ]
    path.write_text("\n".join(svg + ["</svg>"]), encoding="utf8")


def charts(root, stats, images, boxes):
    teal, blue, orange = "#087e78", "#366bac", "#bd5629"
    colors = [blue, teal, orange]
    scores = stats["detection"]
    bars(root / "categories.svg", "Recall by annotated category",
         "One-to-one localization at IoU 0.50. Production predictions have no class label.",
         [(k.title(), g["recall"], teal) for k, g in scores[0.5]["categories"].items()], True)
    bars(root / "localization.svg", "Localization across IoU thresholds",
         "Pooled counts for all successful images. Unpadded polygons.",
         [(f"{t:.2f}   {metric.title()}", v, color) for t, group in scores.items()
          for (metric, v), color in zip(group["micro"].items(), colors)], True)
    bars(root / "errors.svg", "Unmatched predictions and targets",
         "False positives and false negatives are counted separately at each IoU threshold.",
         [(f"{t:.2f}   {name}", group[key], color) for t, group in scores.items()
          for key, name, color in (("fp", "False positives", orange), ("fn", "Missed targets", blue))])
    values = np.array([b["coverage"] for b in boxes])
    groups = [("Zero", values == 0), ("Above 0 to <25%", (values > 0) & (values < .25)),
              ("25 to <50%", (values >= .25) & (values < .5)),
              ("50 to <75%", (values >= .5) & (values < .75)),
              ("75 to <95%", (values >= .75) & (values < .95)),
              ("95 to <100%", (values >= .95) & (values < 1)), ("Complete", values == 1)]
    bars(root / "coverage.svg", "Sensitive box coverage",
         "Number of annotated boxes by fraction covered by the combined padded masks.",
         [(label, int(mask.sum()), teal if i >= 5 else orange) for i, (label, mask) in enumerate(groups)])
    times = [r["scan_ms"] for r in images]
    step = max(1, int(np.ceil(np.percentile(times, 95) / 100)) * 10)
    edges = [i * step for i in range(11)]
    counts, _ = np.histogram(times, [*edges, np.inf])
    labels = [f"{a} to <{b} ms" for a, b in zip(edges, edges[1:])] + [f"≥{edges[-1]} ms"]
    bars(root / "latency.svg", "Production scan latency",
         "Successful images per interval. Includes first scan, excludes model initialization.",
         [(label, int(n), blue) for label, n in zip(labels, counts)])
