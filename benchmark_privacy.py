"""Privacy replay. All labels, frames and truth maps are synthetic and in memory."""

import argparse
import time

import cv2
import numpy as np

from ocr import Worker, engine, scan
from preview import render, unique
from privacy import CATEGORIES
from video_benchmark import working_set
import subprocess
import os


def scenario(i, stress=False):
    """Three four-second segments. Truth classes 1 ordinary, 2 private, 3 partial."""
    phase, tick = divmod(i, 120)
    paper = 240 if phase != 1 else 35
    image = np.full((720, 1280, 4), paper, np.uint8)
    image[:, :, 3] = 255
    truth = np.zeros(image.shape[:2], np.uint8)
    expected = np.zeros_like(truth)

    def text(s, x, y, kind=1, size=.84):
        if not s:
            return
        w, h = cv2.getTextSize(s, 0, size, 2)[0]
        ink = np.zeros((2*h+8, w+8), np.uint8)
        cv2.putText(ink, s, (3, h+3), 0, size, 255, 2, cv2.LINE_AA)
        ys, xs = slice(y-h-3, y+h+5), slice(x-3, x+w+5)
        truth[ys, xs][ink > 65] = kind
        cv2.putText(image, s, (x, y), 0, size, (24, 24, 24, 255), 2, cv2.LINE_AA)
        if kind > 1:
            xx, yy, ww, hh = cv2.boundingRect(ink)
            cv2.rectangle(expected, (x-3+xx, y-h-3+yy),
                          (x-4+xx+ww, y-h-4+yy+hh), 255, -1)

    if stress and phase == 0:
        text("My mail is", 60, 140)
        text("My phone no is", 60, 225)
        n = min(18, 1 + tick//8, max(0, 120-tick))
        text("orchid@example.org"[:n], 247, 140, 3)
        phone = "90000000012"[:min(11, 1+tick//2, (120-tick)//2)]
        text(phone, 305, 225, 3 if len(phone) < 10 else 2)
        text("WhatsApp:", 60, 330)
        text("9" if tick < 72 else "9000000001", 240, 330, 3 if tick < 72 else 2)
        text("9000000001" + ("7" if tick >= 30 else ""), 60, 425, 2)
        text("Price $42.90   18:25", 60, 535)
    elif phase == 0:
        text("Edit profile", 60, 70)
        text("E-mail ID:", 60, 160)
        text("Mobile no:", 60, 245)
        text("Save changes", 60, 335)
        for value, y, step in [("orchid@example.org", 160, 5), ("9000000001", 245, 2)]:
            n = min(len(value), tick//step+1, (120-tick)//2)
            text(value[:n], 235, y, 3 if n < len(value) else 2)
        text("Order 1472   Total $42.90   18:25", 65, 500)
    elif phase == 1:
        cv2.rectangle(image, (320, 70), (950, 630), (244, 244, 244, 255), -1)
        text("Contact details", 400, 165)
        text("Phone: +1 202 555 0147", 381, 280, 2, 1.05)
        text("Online today", 400, 335)
        text("demo@example.org", 400, 425, 2, 1.08)
        text("Last active 12:04", 400, 490)
        # The label is public, independently of the value on the same line.
        truth[240:300, :485][truth[240:300, :485] == 2] = 1
        expected[240:300, :485] = 0
        if tick < 80:
            matrix = np.vstack([cv2.getRotationMatrix2D((640, 360), 14 if tick < 40 else -21, .92),
                                [0, 0, 1]])
        else:
            matrix = cv2.getPerspectiveTransform(np.float32([[320,70],[950,70],[950,630],[320,630]]),
                                                np.float32([[290,175],[908,55],[968,555],[418,685]]))
        matrix[0, 2] += 182*np.sin(tick*.16) if stress else tick % 40
        image = cv2.warpPerspective(image, matrix, (1280, 720), borderValue=(35,35,35,255))
        truth, expected = [cv2.warpPerspective(a, matrix, (1280, 720), flags=cv2.INTER_NEAREST)
                           for a in (truth, expected)]
        if stress and 47 <= tick < 60:
            image[180:355, 670:755] = (110, 110, 110, 255)
            truth[180:355, 670:755] = expected[180:355, 670:755] = 0
    else:
        for j in range(12):
            y = 54 + 51*j - tick % 32
            text(f"12:{10+j}  Chat {j+1}", 24, y, size=.62)
            text(["Thanks for joining", "Score 3 - 2", "Price $19.99", "2026-10-14"][j % 4],
                 230, y, size=.69)
        if stress:
            text("Score 9000000001", 740, 84)
            text("FPS 120   Ping 18   XP +15000", 690, 335)
            text("Health 90%   Coins 340", 690, 470)
            if 40 <= tick < 43:
                text("flash@example.org", 690, 610, 2)
        else:
            text("Now playing", 740, 84)
        text("Email:", 695, 180)
        text("demo@example.org", 820, 180, 2)
        text("Watch again at 07:45", 730, 270)
        text("+1 202 555 0147", 710+tick, 405, 2)
        text("This is an ordinary subtitle.", 690, 540)
    cv2.circle(image, (45+i*3, 704), 8, (160, 75, 60, 255), -1)
    return image, truth, expected


def replay(mode, device, stress=False):
    worker = Worker(6, .5, [], CATEGORIES, device, 2, mode)
    monitor = None
    try:
        deadline = time.perf_counter() + 60
        while worker.provider == "loading":
            if worker.failed or time.perf_counter() > deadline:
                raise RuntimeError("Cannot initialize OCR")
            time.sleep(.01)
        try:
            monitor = subprocess.Popen(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
                                        "--format=csv,noheader,nounits", "-lms", "500"],
                                       stdout=subprocess.PIPE, text=True)
        except OSError:
            pass
        last = previous = None
        counts = np.zeros((3, 6), int)
        latencies, delays, excess, polls = [], [], [], []
        count = seen = peak = 0
        start, cpu = time.perf_counter(), time.process_time()
        while time.perf_counter() - start < 14.25:
            if count < 360 and time.perf_counter() - start >= count/30:
                image = scenario(count, stress)[0]
                worker.submit(image)
                count += 1
                peak = max(peak, working_set())
            now = time.perf_counter()
            sample, _ = worker.output(now)
            polls.append((time.perf_counter()-now)*1000)
            if worker.failed:
                raise RuntimeError("OCR failed")
            if worker.scans != seen:
                seen = worker.scans
                latencies.append(worker.result[2])
            if sample is None or sample is previous:
                time.sleep(.002)
                continue
            previous = sample
            out = render(sample.pixels, "native", "", sample.boxes, [], 6)
            if not unique(out, last):
                continue
            last = out
            delays.append(time.perf_counter()-sample.captured)
            index = sample.sequence - 1
            _, truth, expected = scenario(index, stress)
            visible = out[:, :, 0] != 0
            counts[index//120] += [1, np.any(truth >= 2), np.any(visible & (truth >= 2)),
                                  np.any(truth == 3), np.any(visible & (truth == 3)),
                                  np.any(~visible & (truth == 1))]
            excess.append(np.mean(~visible & (expected == 0))*100)
        print(mode, "released/private/exposed/partial/exposed partial/public hit", counts.tolist(),
              counts.sum(axis=0).tolist())
        print("fps, avg/P95 OCR, excess %, delay s, CPU %, RAM MiB, P95 poll ms",
              np.round([len(delays)/12, np.mean(latencies), np.percentile(latencies,95),
                        np.mean(excess), np.mean(delays), (time.process_time()-cpu)*100/
                        (time.perf_counter()-start)/os.cpu_count(), peak, np.percentile(polls,95)], 3))
    finally:
        if monitor:
            monitor.terminate()
            lines = monitor.communicate()[0].splitlines()
            values = [list(map(int, r.split(","))) for r in lines
                      if len(r.split(",")) == 2 and all(v.strip().isdigit() for v in r.split(","))]
            if values:
                print("peak GPU MiB / mean GPU %", max(v[0] for v in values),
                      round(np.mean([v[1] for v in values]), 1))
        worker.close()


def profile(device):
    model = engine(device)
    stages = []
    scan(model, scenario(240)[0], .5, [], CATEGORIES)
    for i in range(241, 301, 5):
        _, ms = scan(model, scenario(i)[0], .5, [], CATEGORIES)
        stages.append([*model.profile, ms, model.text_rec.hits])
    print("prepare/detect/recognize/other/total ms and cache hits", np.round(np.mean(stages, axis=0), 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--mode", choices=("strict", "smooth", "profile"), required=True)
    args = parser.parse_args()
    if args.mode == "profile":
        profile(args.device)
    else:
        replay(args.mode, args.device, args.stress)
