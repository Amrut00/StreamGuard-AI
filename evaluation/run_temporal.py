"""Time production playback first. Score the recorded releases offline."""

import argparse
import json
import os
import sys
from pathlib import Path
from time import perf_counter, process_time, sleep

from temporal_scenes import COUNT, FPS, scene

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.resources import start_gpu_monitor, working_set
from streamguard.ocr import Worker
from streamguard.preview import render, unique
from streamguard.privacy import CATEGORIES

DELAY = 2
HZ = 10


def replay(mode, trial):
    worker = Worker(HZ, 0.5, [], CATEGORIES, "cuda", DELAY, mode, fps=FPS, side=1280)
    monitor = None
    releases, scans, inputs, flags = [], [], [], []
    previous = last = None
    frozen = False
    peak = 0
    try:
        deadline = perf_counter() + 60
        while worker.provider == "loading":
            if worker.failed or perf_counter() > deadline:
                raise RuntimeError("CUDA worker initialization failed")
            sleep(.01)
        if worker.provider != "CUDA":
            raise RuntimeError("CUDA required")
        monitor = start_gpu_monitor()
        start, cpu = perf_counter(), process_time()
        while True:
            now = perf_counter() - start
            if now >= COUNT / FPS + DELAY:
                break
            if len(inputs) < COUNT and now >= len(inputs) / FPS:
                frame, _ = scene(len(inputs), trial)
                stamp = perf_counter()
                worker.submit(frame, stamp)
                inputs.append(stamp - start)
                peak = max(peak, working_set())
            sample, status = worker.output(perf_counter())
            with worker.condition:
                if worker.failed:
                    raise RuntimeError("OCR failed")
                if worker.scans != len(scans):
                    if worker.scans != len(scans) + 1:
                        raise RuntimeError("Lost scan timing")
                    seq, _, ms, began = worker.result
                    scans.append(dict(index=seq - 1, ms=ms, start=began - start))
            if frozen != status.startswith("FROZEN"):
                frozen = not frozen
                flags.append(perf_counter() - start)
            if sample is not None and sample is not previous:
                previous = sample
                out = render(sample.pixels, "native", "", sample.boxes, [], 6)
                changed = unique(out, last)
                shown = perf_counter() - start
                releases.append(dict(index=sample.sequence - 1, shown=shown,
                                     delay=shown - (sample.captured - start), unique=changed,
                                     inspected=bool(sample.inspected), tracked=int(sample.tracked),
                                     polygons=[[[float(x), float(y)] for x, y in b.points]
                                               for b in sample.boxes]))
                last = out
            else:
                sleep(.001)
        elapsed = perf_counter() - start
        usage = (process_time() - cpu) * 100 / elapsed / os.cpu_count()
        if len(inputs) != COUNT or not releases:
            raise RuntimeError("Incomplete replay")
        if frozen:
            flags.append(elapsed)
    finally:
        if monitor:
            monitor.terminate()
            lines = monitor.communicate()[0].splitlines()
        worker.close()

    gpu = []
    for line in lines if monitor else []:
        parts = line.split(",")
        if len(parts) == 2 and all(v.strip().isdigit() for v in parts):
            gpu.append(list(map(int, parts)))
    return dict(mode=mode, trial=trial, elapsed=elapsed, cpu=usage, ram=peak,
                gpu=gpu, flags=flags, inputs=inputs, scans=scans, releases=releases)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="temporal-4.3")
    name = parser.parse_args().run
    if not name.startswith("temporal-") or Path(name).name != name:
        parser.error("Choose a new temporal- run directory")
    out = ROOT / "outputs" / name
    out.mkdir(parents=True, exist_ok=False)
    for trial in range(3):
        modes = ("strict", "smooth")
        for mode in modes if trial != 1 else reversed(modes):
            result = replay(mode, trial)
            path = out / f"{mode}-{trial}.json"
            path.write_text(json.dumps(result, allow_nan=False), encoding="utf8")
            print(mode, trial, len(result["releases"]), "released",
                  len(result["scans"]), "scans", flush=True)


if __name__ == "__main__":
    main()
