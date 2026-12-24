"""Reconstruct synthetic foreground offline and report matched playback trials."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from report_webpii import mask_image
from run_temporal import DELAY, HZ, ROOT
from temporal_metrics import measure, pool, sequence
from temporal_scenes import COUNT, FLASH, FPS, LENGTH, SCENES, scene
from webpii_charts import bars

MODES = ("strict", "smooth")
COLORS = ("#385aa3", "#087e78")


def score(run):
    releases = run["releases"]
    rows = {name: [] for name in SCENES}
    previous = -1
    for i, record in enumerate(releases):
        index = record["index"]
        if not previous < index < COUNT or record["delay"] < DELAY:
            raise ValueError("Invalid output order or early release")
        if run["mode"] == "strict" and not record["inspected"]:
            raise ValueError("Uninspected Strict release")
        previous = index
        end = releases[i + 1]["shown"] if i + 1 < len(releases) else run["elapsed"]
        _, labels = scene(index, run["trial"])
        mask = mask_image(dict(width=1280, height=720), record["polygons"])
        rows[SCENES[index // LENGTH]].append(dict(
            measure(labels, mask), hold=end - record["shown"],
            inspected=record["inspected"], tracked=record["tracked"]))
    expected = {"hud": 0, "multiple": 3, "cut": 2}
    results = {}
    for name, items in rows.items():
        counts, runs = sequence(items, expected.get(name, 1))
        length = int(name[5:]) if name.startswith("flash") else 48
        counts["sensitive_inputs"] = 0 if name == "hud" else length
        counts["unreleased_sensitive"] = counts["sensitive_inputs"] - counts["sensitive"]
        if counts["unreleased_sensitive"] < 0:
            raise ValueError("Unexpected sensitive frames")
        results[name] = counts, runs
    return results


def performance(runs):
    frames = [r for run in runs for r in run["releases"]]
    scans = [s for run in runs for s in run["scans"]]
    devices = [s for run in runs for s in run["gpu"]]
    inputs = COUNT * len(runs)
    unscanned = sum(COUNT - len({s["index"] for s in run["scans"]}) for run in runs)
    unique = sum(r["unique"] for r in frames)
    frozen = sum(end - start for r in runs
                 for start, end in zip(r["flags"][::2], r["flags"][1::2]))
    latencies = [s["ms"] for s in scans]
    holds = [b - a for r in runs
             for a, b in zip([f["shown"] for f in r["releases"]],
                             [f["shown"] for f in r["releases"][1:]] + [r["elapsed"]])]
    return dict(inputs=inputs, skipped=inputs - len(frames), unscanned=unscanned,
                scans=len(scans), hz=len(scans) * FPS / inputs,
                fps=unique / sum(r["elapsed"] - DELAY for r in runs),
                unique=unique, repeated=len(frames) - unique,
                avg_ms=float(np.mean(latencies)), p95_ms=float(np.percentile(latencies, 95)),
                delay_s=float(np.mean([r["delay"] for r in frames])),
                frozen_s=frozen, held_beyond_slot_s=sum(max(0, h - 1 / FPS) for h in holds),
                cpu=float(np.mean([r["cpu"] for r in runs])), ram=max(r["ram"] for r in runs),
                gpu=float(np.mean([s[1] for s in devices])) if devices else None,
                vram=max((s[0] for s in devices), default=None))


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def charts(path, overall, scenarios):
    bars(path / "flashes.svg", "Brief events with any exposure",
         "Denominator is displayed events only. N/A means none shown. Three trials each.",
         [(f"{n} frames   {mode}", scenarios[mode][f"flash{n}"]["event_rate"], color)
          for n in FLASH for mode, color in zip(MODES, COLORS)], True)
    for filename, title, keys in (("playback", "Unique output and OCR throughput", ("fps", "hz")),
                                  ("latency", "OCR latency in milliseconds", ("avg_ms", "p95_ms"))):
        bars(path / f"{filename}.svg", title, "720p, 30 FPS source, 10 Hz requested, CUDA",
             [(f"{mode}   {key}", round(overall[mode][key], 2), color)
              for key in keys for mode, color in zip(MODES, COLORS)])


def markdown(overall, scenarios):
    lines = ["# Synthetic CUDA replay", "", "| Metric | Strict | Smooth |", "|---|---:|---:|"]
    for key in dict.fromkeys(k for row in overall.values() for k in row):
        values = [overall[m].get(key) for m in MODES]
        cells = ["—" if v is None else str(round(v, 5)) for v in values]
        lines.append(f"| {key} | {' | '.join(cells)} |")
    lines.extend(["", "Rates are fractions. See evaluation/TEMPORAL.md for definitions.", "",
                  "| Scenario | Mode | Exposed / sensitive releases | Exposed / shown events "
                  "| Never shown | Ink coverage | Longest leak (s) |",
                  "|---|---|---:|---:|---:|---:|---:|"])
    for name in SCENES:
        for mode in MODES:
            s = scenarios[mode][name]
            coverage = "—" if s["coverage"] is None else f"{s['coverage']:.2%}"
            lines.append(f"| {name} | {mode} | {s.get('leaking', 0)}/{s.get('sensitive', 0)} "
                         f"| {s['exposed']}/{s['shown']} | {s['never']} | {coverage} "
                         f"| {s['longest_s']:.3f} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="temporal-4.3")
    args = parser.parse_args()
    if Path(args.run).name != args.run or not args.run.startswith("temporal-"):
        parser.error("Expected a temporal- run directory")
    out = ROOT / "outputs" / args.run
    overall, scenarios, trials = {}, {}, []
    for mode in MODES:
        runs, parts = [], []
        for trial in range(3):
            run = json.loads((out / f"{mode}-{trial}.json").read_bytes())
            if (run["mode"], run["trial"], len(run["inputs"])) != (mode, trial, COUNT):
                raise ValueError("Unmatched trial")
            rows = score(run)
            runs.append(run)
            parts.append(rows)
            trials.append(dict(mode=mode, trial=trial, **performance([run]), **pool(rows.values())))
        scenarios[mode] = {name: pool(p[name] for p in parts) for name in SCENES}
        overall[mode] = dict(**performance(runs), **pool(v for p in parts for v in p.values()))

    report = out / "report"
    report.mkdir(exist_ok=False)
    data = dict(fps=FPS, delay=DELAY, requested_hz=HZ, overall=overall, scenarios=scenarios)
    (report / "summary.json").write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")
    write_csv(report / "trials.csv", trials)
    write_csv(report / "scenarios.csv", [dict(mode=m, scenario=k, **v)
                                         for m in MODES for k, v in scenarios[m].items()])
    (report / "results.md").write_text(markdown(overall, scenarios), encoding="utf8")
    charts(report, overall, scenarios)


if __name__ == "__main__":
    main()
