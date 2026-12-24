"""Reduce input-indexed trials. Keep timing intervals inside each process."""

import numpy as np

from run_performance import DELAY, FPS, WARM


def average(values):
    return float(np.mean(values)) if values else None


def percentile(values, quantile):
    return float(np.percentile(values, quantile)) if values else None


def overlap(flags, start, end):
    """Clip worker freeze intervals to the delayed playback window."""
    return sum(max(0., min(end, b) - max(start, a))
               for a, b in zip(flags[::2], flags[1::2]))


def summarize(runs, begin=0, end=None):
    """Pool identical windows across trials. Each release belongs to one input."""
    if end is None:
        end = runs[0]["seconds"]
    low, high = begin * FPS, end * FPS
    duration = (end - begin) * len(runs)
    latency, delay, gaps, queue, ram, gpu, vram, cpu = [], [], [], [], [], [], [], []
    scanned = changes = 0
    frozen = input_span = 0.
    for r in runs:
        first = WARM * FPS + low
        after = WARM * FPS + high
        stamps = r["inputs"][first:after]
        input_span += stamps[-1] - stamps[0]
        scans = [(index, ms) for index, _, ms in r["scans"] if low <= index < high]
        scanned += len({i for i, _ in scans})
        latency.extend(ms for _, ms in scans)
        releases = [row for row in r["releases"] if low <= row[0] < high]
        for index, shown, lag, changed in releases:
            if lag < DELAY or abs(shown - lag - r["inputs"][index + WARM * FPS]) > 1e-5:
                raise ValueError("Release not paired with original input")
            changes += int(changed)
            delay.append(lag)
        for a, b in zip(releases, releases[1:]):
            if a[0] >= b[0] or a[1] >= b[1]:
                raise ValueError("Non-monotonic delivery")
            gaps.append((b[1] - a[1]) * 1000)
        frozen += overlap(r["flags"], begin + DELAY, end + DELAY)
        samples = r["resources"][first:after]
        queue.extend(s[3] for s in samples)
        ram.extend(s[2] for s in samples)
        if max(s[3] for s in samples) > r["slots"]:
            raise ValueError("Queue exceeded capacity")
        a, b = samples[0], samples[-1]
        cpu.append(100 * (b[1] - a[1]) / (b[0] - a[0]) / r["cores"])
        for when, memory, load in r["gpu"]:
            if begin <= when < end:
                vram.append(memory)
                gpu.append(load)

    return dict(
        trials=len(runs), inputs=duration * FPS, released=len(delay), unique=changes,
        input_fps=(high - low - 1) * len(runs) / input_span,
        released_fps=len(delay) / duration, unique_fps=changes / duration,
        skipped=duration * FPS - len(delay), unscanned=duration * FPS - scanned,
        scans=len(latency), hz=len(latency) / duration, avg_ms=average(latency),
        median_ms=percentile(latency, 50), p95_ms=percentile(latency, 95),
        p99_ms=percentile(latency, 99), delay_s=average(delay), delay_p95_s=percentile(delay, 95),
        gap_std_ms=float(np.std(gaps)) if gaps else None, gap_p95_ms=percentile(gaps, 95),
        gap_max_ms=max(gaps, default=None), frozen_s=frozen,
        cpu_pct=average(cpu), gpu_pct=average(gpu), gpu_samples=len(gpu),
        ram_mean=average(ram), ram_peak=max(ram), vram_mean=average(vram),
        vram_peak=max(vram, default=None), queue_avg=average(queue),
        queue_peak=max(queue), slots=runs[0]["slots"],
        full_samples=sum(q == runs[0]["slots"] for q in queue),
    )


def startup(run):
    warm = [ms for i, _, ms in run["scans"] if i < 0]
    return dict(init_s=run["init_s"], first_scan_ms=warm[0] if warm else None,
                warm_scans=len(warm), warm_avg_ms=average(warm))
