"""Sequential, headless, real-time trials of the frozen production preview path."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
from time import perf_counter, process_time, sleep

import cv2
import numpy as np

from run_temporal import DELAY, FPS, HZ, ROOT, Worker, CATEGORIES, render, unique
from benchmarks.resources import start_gpu_monitor, working_set
from benchmarks.video_benchmark import scene

WARM = 4
PERIOD = 12
LONG = 300
NAMES = ("motion", "web", "static", "editing")


def frame(index, height):
    """Repeat a 12-second composition. The two resolutions share content and timing."""
    i = index % (PERIOD * FPS)
    if i < 4 * FPS:
        image = scene(i)[0]
    else:
        image = np.full((720, 1280, 4), 244, np.uint8)
        image[:, :, 3] = 255

        def line(text, x, y, scale=.7):
            cv2.putText(image, text, (x, y), 0, scale, (35, 38, 52, 255), 2, cv2.LINE_AA)

        if i < 8 * FPS:
            offset = (i - 4 * FPS) * 3
            for j in range(28):
                y = 100 + 39 * j - offset
                if 60 < y < 750:
                    line(f"Project {j:02}   |   Review notes and schedule", 35, y)
                    line(f"team{j}@example.org", 620, y)
                    line("In review" if j % 2 else "Complete", 1020, y)
            image[:55] = (210, 224, 230, 255)
            line("Workspace          Tasks           Contacts           Reports", 32, 37)
        else:
            line("Desktop    /    Contact preferences", 55, 80, 1)
            line("Phone: +1 202 555 0147", 150, 230, .95)
            value = "editor@example.org"
            if i >= 10 * FPS:
                value = value[:1 + (i - 10 * FPS) // 3]
            line("Email: " + value, 150, 330, .95)
            line("Save changes      Cancel", 150, 520)
    if height == 720:
        return image
    return cv2.resize(image, (1920, 1080), interpolation=cv2.INTER_LINEAR)


def plans():
    primary = [("cuda", height, mode, PERIOD)
               for height in (720, 1080)
               for mode in ("strict", "smooth")]
    for trial in range(3):
        for config in primary[trial:] + primary[:trial]:
            yield (*config, trial)
    for mode in ("strict", "smooth"):
        yield ("cpu", 720, mode, PERIOD, 0)
    yield ("cuda", 720, "smooth", LONG, 0)


def gpu_samples(monitor, samples, start):
    # Drain the pipe continuously, even on the five-minute trial.
    for line in monitor.stdout:
        fields = line.split(",")
        if len(fields) == 2 and all(v.strip().isdigit() for v in fields):
            samples.append([perf_counter() - start, *map(int, fields)])


def trial(device, height, mode, seconds, repeat):
    init = perf_counter()
    worker = Worker(HZ, .5, [], CATEGORIES, device, DELAY, mode, fps=FPS)
    monitor = None
    inputs, releases, scans, flags, gpu, resources = [], [], [], [], [], []
    previous = last = None
    frozen = False
    try:
        while worker.provider == "loading":
            if worker.failed or perf_counter() - init > 90:
                raise RuntimeError("Worker start failed")
            sleep(.005)
        if worker.provider.lower() != device:
            raise RuntimeError("Provider mismatch")
        init_s = perf_counter() - init
        monitor = start_gpu_monitor()
        start = perf_counter() + WARM
        # The worker publishes under its lock. A slow render can otherwise
        # miss several completions between consecutive calls to output().
        method = "complete" if mode == "smooth" else "add"
        publish = getattr(worker.timeline, method)

        def observe(snapshot):
            publish(snapshot)
            seq, _, ms, began = worker.result
            scans.append([seq - 1 - WARM * FPS, began - start, ms])

        setattr(worker.timeline, method, observe)
        if monitor:
            reader = Thread(target=gpu_samples, args=(monitor, gpu, start), daemon=True)
            reader.start()
        count = (WARM + seconds + DELAY) * FPS
        while perf_counter() - start < seconds + DELAY:
            now = perf_counter() - start
            # Deliver all due inputs before polling again after an overrun.
            while len(inputs) < count and now >= len(inputs) / FPS - WARM:
                index = len(inputs) - WARM * FPS
                image = frame(index, height)
                stamp = perf_counter()
                worker.submit(image, stamp)
                inputs.append(stamp - start)
                with worker.condition:
                    length = len(worker.timeline.queue)
                resources.append([perf_counter() - start, process_time(), working_set(), length])
            sample, status = worker.output(perf_counter())
            with worker.condition:
                if worker.failed:
                    raise RuntimeError("Production OCR failed")
                if worker.scans != len(scans):
                    raise RuntimeError("Scan timing missing")
            if frozen != status.startswith("FROZEN"):
                frozen = not frozen
                flags.append(perf_counter() - start)
            if sample is not None and sample is not previous:
                if mode == "strict" and not sample.inspected:
                    raise RuntimeError("Unexpected Strict release")
                previous = sample
                output = render(sample.pixels, "native", "", sample.boxes, [], 6)
                changed = unique(output, last)
                shown = perf_counter()
                releases.append([sample.sequence - 1 - WARM * FPS, shown - start,
                                 shown - sample.captured, changed])
                last = output
            else:
                sleep(.001)
        if frozen:
            flags.append(perf_counter() - start)
        if len(inputs) < (WARM + seconds) * FPS or not releases:
            raise RuntimeError("Incomplete input or playback")
        slots = worker.timeline.slots
    finally:
        if monitor:
            monitor.terminate()
            reader.join()
        worker.close()
    return dict(protocol=2, device=device, mode=mode, height=height, seconds=seconds, trial=repeat,
                init_s=init_s, cores=os.cpu_count(), slots=slots, inputs=inputs, gpu=gpu,
                releases=releases, resources=resources, scans=scans, flags=flags)


def directory(name):
    if not name.startswith("performance-") or Path(name).name != name:
        raise ValueError("Choose a performance- run directory")
    return ROOT / "outputs" / name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="performance-4.4")
    parser.add_argument("--index", type=int, choices=range(len(list(plans()))))
    args = parser.parse_args()
    out = directory(args.run)
    if args.index is None:
        out.mkdir(exist_ok=False, parents=True)
        failures = []
        for i, config in enumerate(plans()):
            print(i, config, flush=True)
            # Fresh process for each run to isolate model allocations and startup.
            result = subprocess.run([sys.executable, __file__, "--run", args.run, "--index", str(i)])
            if result.returncode:
                failures.append(i)
        if failures:
            raise SystemExit(f"Failed trial indices: {failures}")
    else:
        path = out / f"trial-{args.index:02}.json"
        if path.exists():
            raise FileExistsError(path)
        data = trial(*list(plans())[args.index])
        with path.open("x", encoding="utf8") as dest:
            json.dump(data, dest, allow_nan=False)
        print(len(data["releases"]), "releases including warm-up", flush=True)


if __name__ == "__main__":
    main()
