"""Synthetic-only comparison. No captured images or recognized text leave memory."""

import argparse
import os
import subprocess
from time import perf_counter, process_time, sleep

import numpy as np

from evaluate_ocr import fixture
from ocr import Worker, engine, scan
from preview import render
from privacy import CATEGORIES

OPTIONS = (.5, ["Project Orchid"], CATEGORIES)


def scene(i):
    image = np.roll(fixture(), (i // 15 % 2) * 32, axis=0)
    image[0, 0, 0] = i % 255
    return image


def leaks(image, i):
    shift = (i // 15 % 2) * 32
    return any(image[shift + 45 + j * 75, 65:280].any() for j in range(4))


def uncovered(image, sample):
    shift = ((sample.sequence - 1) // 15 % 2) * 32
    rows = slice(shift + 10, shift + 300)
    ink = sample.pixels[rows, :, 0] < 255
    return bool(image[rows][ink].any())


def measure(device):
    model = engine(device)
    print("Detection and recognition providers:",
          *(p.session.session.get_providers()[0] for p in (model.text_det, model.text_rec)))
    timings, stages = [], []
    healthy = 0
    for i in range(6):
        boxes, ms = scan(model, scene(i * 15), *OPTIONS)
        timings.append(ms)
        stages.append(model.profile)
        shift = i % 2 * 32
        for row in range(5):
            hit = any(y <= shift + 45 + row * 75 <= bottom for x, y, right, bottom in boxes)
            healthy += int(hit == (row < 4))
    print("6 calls mean/P95 ms", np.round([np.mean(timings), np.percentile(timings, 95)], 2),
          "correct row decisions", healthy, "/30")
    print("Mean prepare/detect/recognize/other ms", np.round(np.mean(stages, axis=0), 2))
    print("Warm mean ms", round(np.mean(timings[1:]), 2))


def replay(device, hz, delay):
    worker = Worker(hz, *OPTIONS, device, delay)
    monitor = None
    try:
        try:
            monitor = subprocess.Popen(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
                                        "--format=csv,noheader,nounits", "-lms", "500"],
                                       stdout=subprocess.PIPE, text=True)
        except OSError:
            pass
        previous = None
        blocked = True
        transitions = exposed = partial = 0
        delays = []
        start, cpu = perf_counter(), process_time()
        for i in range(360):
            sleep(max(0, start + i/30 - perf_counter()))
            image = scene(i)
            worker.submit(image)
            sample, warning = worker.output(perf_counter())
            if worker.failed:
                raise RuntimeError("OCR failed during replay")
            transitions += int(sample is None and not blocked)
            blocked = sample is None
            if sample and sample is not previous:
                output = render(sample.pixels, "native", "", sample.boxes, [], 6)
                delays.append(perf_counter() - sample.captured)
                exposed += int(leaks(output, sample.sequence - 1))
                partial += int(uncovered(output, sample))
            previous = sample
        seconds = perf_counter() - start
        print("Process CPU % of logical capacity",
              round(100 * (process_time() - cpu) / seconds / os.cpu_count(), 2))
        print("Scans/s, new preview FPS, mean release delay s",
              np.round([worker.scans/seconds, len(delays)/seconds, np.mean(delays) if delays else np.nan], 3))
        print("Exposed probes / releases, black transitions", exposed, len(delays), transitions)
        print("Releases with any uncovered sensitive ink", partial)
    finally:
        if monitor:
            monitor.terminate()
            lines = monitor.communicate()[0].splitlines()
            values = [list(map(int, line.split(","))) for line in lines
                      if len(line.split(",")) == 2 and all(v.strip().isdigit() for v in line.split(","))]
            if values:
                print("Device-wide peak MiB / mean GPU %", max(v[0] for v in values),
                      round(np.mean([v[1] for v in values]), 1))
        worker.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=("cpu", "cuda"), required=True)
    parser.add_argument("--ocr-hz", type=int, choices=range(1, 31), default=3)
    args = parser.parse_args()
    measure(args.device)
    replay(args.device, args.ocr_hz, 2)
