"""Build local Phase 4.4 tables and dependency-free SVG charts from timing traces."""

import argparse
import json
from collections import defaultdict

from performance_metrics import startup, summarize
from report_temporal import write_csv
from run_performance import LONG, NAMES, PERIOD, directory, plans
from webpii_charts import bars


def trend(path, rows, title, series):
    """Independent scales per panel. Each point is one complete workload cycle."""
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="740" '
           'font-family="Segoe UI, Arial" fill="#16304a">',
           '<rect width="100%" height="100%" fill="#f7fafc"/>',
           f'<text x="32" y="35" font-size="22">{title}</text>']
    for i, (key, label) in enumerate(series):
        y = 70 + 157 * i
        svg.append(f'<text x="32" y="{y}" font-size="16">{label}</text>')
        values = [r[key] for r in rows]
        if None in values:
            svg.append(f'<text x="106" y="{y+70}">Missing samples</text>')
            continue
        lo, hi = min(values), max(values)
        margin = max((hi - lo) * .1, .05)
        lo, hi = max(0, lo - margin), hi + margin
        points = []
        for n, v in enumerate(values):
            x = 106 + 742 * n / (len(values) - 1)
            points.append(f"{x},{y + 122 - 98 * (v - lo) / (hi - lo)}")
        for level, value in ((24, hi), (122, lo)):
            svg.append(f'<text x="30" y="{y+level+5}">{value:.2f}</text>'
                       f'<path d="M106 {y+level}h742" stroke="#cad5df"/>')
        svg.append(f'<polyline fill="none" stroke="#087e78" stroke-width="3" '
                   f'points="{" ".join(points)}"/>')
    for i in (1, 5, 10, 15, 20, 25):
        x = 106 + 742 * (i - 1) / 24
        svg.append(f'<text x="{x}" y="697" text-anchor="middle">{i * PERIOD}</text>')
    svg.append('<text x="450" y="727" text-anchor="middle">Cycle end (seconds)</text></svg>')
    path.write_text("\n".join(svg), encoding="utf8")


def table(rows, keys):
    def cell(v):
        if v is None:
            return "n/a"
        return f"{v:.3f}" if isinstance(v, float) else str(v)

    return ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys),
            *["| " + " | ".join(cell(row[k]) for k in keys) + " |" for row in rows]]


def reports(dest, groups):
    trials, overall, workloads, ranges = [], [], [], []
    for label, runs in groups.items():
        rows = [dict(config=label, trial=r["trial"], **startup(r), **summarize([r]))
                for r in runs]
        trials.extend(rows)
        overall.append(dict(config=label, **summarize(runs)))
        if len(runs) > 1:
            for key in ("released_fps", "unique_fps", "hz", "avg_ms", "p95_ms",
                        "p99_ms", "delay_s", "gap_p95_ms", "cpu_pct", "gpu_pct",
                        "ram_peak", "vram_peak"):
                vals = [r[key] for r in rows if r[key] is not None]
                if vals:
                    ranges.append(dict(config=label, metric=key, low=min(vals), high=max(vals)))
        if label != "sustained":
            for name, a, b in zip(NAMES, (0, 4, 8, 10), (4, 8, 10, 12)):
                workloads.append(dict(config=label, workload=name, **summarize(runs, a, b)))
    long = groups["sustained"]
    cycles = [dict(end_s=s + PERIOD, **summarize(long, s, s + PERIOD))
              for s in range(0, LONG, PERIOD)]
    minutes = [dict(minute=s // 60 + 1, **summarize(long, s, s + 60))
               for s in range(0, LONG, 60)]
    data = dict(overall=overall, trials=trials, workloads=workloads, ranges=ranges,
                cycles=cycles, minutes=minutes)
    dest.mkdir(exist_ok=False)
    for key, rows in data.items():
        write_csv(dest / f"{key}.csv", rows)
    (dest / "summary.json").write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")
    lines = ["# Headless synthetic performance", "",
             "See evaluation/PERFORMANCE.md for units, limitations and methodology.", ""]
    for title, rows, keys in (
        ("Throughput", overall, "config input_fps released_fps unique_fps hz skipped frozen_s"),
        ("Scan and playback timing", overall,
         "config avg_ms median_ms p95_ms p99_ms delay_s gap_std_ms gap_p95_ms gap_max_ms"),
        ("Resources", overall, "config cpu_pct gpu_pct ram_peak vram_peak queue_peak slots"),
        ("Individual trials", trials,
         "config trial init_s first_scan_ms warm_avg_ms released_fps unique_fps hz avg_ms"),
        ("Workloads", workloads, "config workload released_fps unique_fps hz avg_ms skipped"),
        ("Trial ranges", ranges, "config metric low high"),
        ("Sustained", minutes,
         "minute released_fps unique_fps hz avg_ms ram_mean vram_mean queue_avg queue_peak frozen_s"),
    ):
        lines.extend([f"## {title}", "", *table(rows, keys.split()), ""])
    (dest / "results.md").write_text("\n".join(lines), encoding="utf8")
    for key, title in (("cpu_pct", "Process CPU (%)"), ("gpu_pct", "Device GPU (%)"),
                       ("ram_peak", "Process RAM peak (MiB)"), ("vram_peak", "Device VRAM peak (MiB)")):
        bars(dest / f"{key}.svg", title, "Native headless playback, including source generation",
             [(r["config"], round(r[key], 2) if r[key] is not None else None,
               "#385aa3" if "strict" in r["config"] else "#087e78") for r in overall])
    trend(dest / "stability.svg", cycles, "720p Smooth CUDA · playback",
          [("released_fps", "Released FPS"), ("unique_fps", "Visually unique FPS"),
           ("hz", "Completed scans per second"), ("avg_ms", "Mean scan time (ms)")])
    trend(dest / "memory.svg", cycles, "720p Smooth CUDA · resources",
          [("ram_mean", "Process working set (MiB)"), ("vram_mean", "Device VRAM (MiB)"),
           ("queue_avg", "Mean queued frames"), ("gpu_pct", "Device GPU (%)")])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="performance-4.4")
    args = parser.parse_args()
    out = directory(args.run)
    groups = defaultdict(list)
    for i, config in enumerate(plans()):
        run = json.loads((out / f"trial-{i:02}.json").read_bytes())
        if run.get("protocol") != 2 or tuple(run[k] for k in
                ("device", "height", "mode", "seconds", "trial")) != config:
            raise ValueError(f"Unexpected protocol or configuration at index {i}")
        device, height, mode, seconds, _ = config
        key = "sustained" if seconds == LONG else f"{device} {height} {mode}"
        groups[key].append(run)
    reports(out / "report", groups)


if __name__ == "__main__":
    main()
