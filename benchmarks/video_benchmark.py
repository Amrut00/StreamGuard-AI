"""Deterministic synthetic browser/video workload. Never captures a real window."""

import argparse
import os
import time

import cv2
import numpy as np

from benchmarks.resources import report_gpu, start_gpu_monitor, working_set
from streamguard.ocr import Worker, engine, scan
from streamguard.preview import render, unique
from streamguard.privacy import CATEGORIES


def scene(i):
    """Return native pixels and per-frame ground truth for private and public ink."""
    cut = (i // 120) % 2
    image = np.full((720, 1280, 4), 32 if cut else 248, np.uint8)
    image[:, :, 3] = 255
    truth = np.zeros(image.shape[:2], np.uint8)
    color = (245, 245, 245, 255) if cut else (12, 12, 12, 255)

    def text(value, x, y, kind=1, scale=0.75):
        cv2.putText(image, value, (x, y), 0, scale, color, 2, cv2.LINE_AA)
        # Never anti-alias class IDs: interpolating 2 against 0 creates false 1s.
        w, h = cv2.getTextSize(value, 0, scale, 2)[0]
        ink = np.zeros((2 * h + 8, w + 8), np.uint8)
        cv2.putText(ink, value, (3, h + 3), 0, scale, 255, 2, cv2.LINE_AA)
        patch = truth[y - h - 3:y + h + 5, x - 3:x + w + 5]
        patch[ink[:patch.shape[0], :patch.shape[1]] > 0] = kind

    text("Home    Library    Subscriptions", 22, 38)
    text("Search videos", 540, 38)
    text("demo@example.org", 960, 38, 2, 0.68)
    # Moving shapes, pan and a hard cut. Leave the side panel for scrolling text.
    image[70:540, :840] = (30, 46, 85, 255) if cut else (215, 175, 132, 255)
    for j in range(7):
        cv2.circle(image, (65 + (i * 5 + j * 100) % 700, 155 + 32 * j), 51,
                   (50 + j * 22, 180, 50 + j * 15, 255), -1)
    text("Now playing", 28, 590)
    text("Channel updates", 28, 650, scale=0.62)
    text("Discussion", 875, 110)
    y = 185 + (i * 2) % 220
    text("New messages", 882, y, scale=0.64)
    text("user@example.org", 882, y + 48, 2, 0.73)
    text("Thanks for sharing", 882, y + 96, scale=0.64)
    x = 370 + abs(i % 100 - 50) * 3
    text("+1 202 555 0147", x, 610, 2, 0.96)
    text("Play next", 900, 640)
    if 17 <= i % 90 < 20:
        text("flash@example.org", 420, 690, 3)
    return image, truth


def profile(device):
    frames = [scene(i)[0] for i in range(0, 100, 10)]
    for side, batch, cache in [(1280, 6, False), (960, 6, False), (1280, 12, False), (1280, 6, True)]:
        model = engine(device, side, cache)
        if not cache:
            model.text_rec.rec_batch_num = batch
        scan(model, frames[0], 0.5, [], CATEGORIES)
        times, stages, hits = [], [], 0
        for a in frames:
            boxes, ms = scan(model, a, 0.5, [], CATEGORIES)
            times.append(ms)
            stages.append(model.profile)
            hits += any(x < 1020 and y < 30 < b and r > 1020 for x, y, r, b in boxes)
        print(side, batch, "cache", cache, "avg/P95", np.round([np.mean(times), np.percentile(times, 95)], 2),
              "prep/det/rec/other", np.round(np.mean(stages, axis=0), 2), "small hits", hits)


def replay(mode, device, hz, side):
    worker = Worker(hz, 0.5, [], CATEGORIES, device, 2, mode, side=side)
    monitor = None
    try:
        # Model import can stall this synthetic producer. Start its clock only
        # once both sessions exist, still including the first inference.
        deadline = time.perf_counter() + 60
        while worker.provider == "loading":
            if worker.failed or time.perf_counter() > deadline:
                raise RuntimeError("OCR initialization failed")
            time.sleep(0.01)
        monitor = start_gpu_monitor()
        previous = last_image = None
        latencies, delays, costs, output_times = [], [], [], []
        count = wrong = exposed = flash = missed = seen = 0
        tracked = exposed_tracked = transitions = active_scans = 0
        last_exposure = None
        freeze_start = None
        frozen = 0.0
        released_slots = set()
        peak = 0
        start, cpu = time.perf_counter(), time.process_time()
        while True:
            now = time.perf_counter()
            elapsed = now - start
            if elapsed >= 12.2:
                break
            if count < 300 and elapsed >= count / 30:
                frame, _ = scene(count)
                worker.submit(frame, time.perf_counter())
                count += 1
                peak = max(peak, working_set())
            before = time.perf_counter()
            sample, status = worker.output(before)
            if status.startswith("FROZEN"):
                if freeze_start is None:
                    freeze_start = before
            elif freeze_start is not None:
                frozen += before - freeze_start
                freeze_start = None
            if worker.failed:
                raise RuntimeError("OCR failed")
            costs.append((time.perf_counter() - before) * 1000)
            if worker.scans != seen:
                seen = worker.scans
                if before - start < 10:
                    active_scans = seen
                latencies.append(worker.result[2])
            if sample is not None and sample is not previous:
                previous = sample
                out = render(sample.pixels, "native", "", sample.boxes, [], 6)
                if not unique(out, last_image):
                    continue
                last_image = out
                output_times.append(time.perf_counter())
                slot = int((output_times[-1] - start - 2) * 30)
                if 0 <= slot < 300:
                    released_slots.add(slot)
                delays.append(output_times[-1] - sample.captured)
                _, labels = scene(sample.sequence - 1)
                visible = out[:, :, 0] != 0
                leak = bool(np.any(visible & (labels >= 2)))
                exposed += leak
                tracked += bool(sample.tracked)
                exposed_tracked += bool(sample.tracked) and leak
                transitions += last_exposure is not None and leak != last_exposure
                last_exposure = leak
                wrong += int(np.any(~visible & (labels == 1)))
                flash += int(np.any(labels == 3))
                missed += int(np.any(visible & (labels == 3)))
            else:
                time.sleep(0.002)
        if not delays:
            raise RuntimeError("No releases during replay")
        print(mode, "synthetic input FPS / unique output FPS / scans per input second",
              count / 10, round(len(delays) / max(10, output_times[-1] - start - 2), 2),
              active_scans / 10)
        print("latency avg/p95 ms, mean delay s, polling avg/p95 ms",
              np.round([np.mean(latencies), np.percentile(latencies, 95), np.mean(delays),
                        np.mean(costs), np.percentile(costs, 95)], 3))
        print("unique, exposed, overmasked, flash shown, flash exposed",
              len(delays), exposed, wrong, flash, missed)
        if freeze_start is not None:
            frozen += time.perf_counter() - freeze_start
        print("unreleased inputs, empty 30 Hz slots, flagged freeze seconds, tracked releases,"
              " exposed tracked, exposure transitions", count - len(delays),
              300 - len(released_slots), round(frozen, 3), tracked, exposed_tracked, transitions)
        print("process CPU % / peak working set MiB",
              round((time.process_time() - cpu) * 100/(time.perf_counter() - start) / os.cpu_count(), 2), round(peak))
    finally:
        report_gpu(monitor, "device peak MiB / mean GPU %")
        worker.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--mode", choices=("strict", "smooth", "profile"), required=True)
    parser.add_argument("--ocr-hz", type=int, choices=range(1, 31), default=6)
    parser.add_argument("--ocr-side", type=int, default=1280)
    args = parser.parse_args()
    if args.mode == "profile":
        profile(args.device)
    else:
        replay(args.mode, args.device, args.ocr_hz, args.ocr_side)


if __name__ == "__main__":
    raise SystemExit(main())
