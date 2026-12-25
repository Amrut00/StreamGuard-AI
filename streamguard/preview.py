"""Experimental local preview. Unsafe for live broadcasting."""

import argparse
import sys
from time import perf_counter

import cv2
import numpy as np

from streamguard.capture import RESOLUTIONS, TITLE, WindowCapture, fit_frame, select_window, user32
from streamguard.ocr import Worker
from streamguard.privacy import censor, settings


FIRST_FRAME_TIMEOUT_SECONDS = 5
SMOOTH_WAIT_SECONDS = 0.006
DEFAULT_WAIT_SECONDS = 0.025


def draw_overlay(image: np.ndarray, stats: str) -> None:
    width = image.shape[1]
    scale = min(0.65, width / 1900)
    lines = stats.splitlines()
    cv2.rectangle(image, (0, 0), (width, 25 * len(lines)), (15, 15, 15), -1)
    for i, line in enumerate(lines):
        cv2.putText(image, line, (5, 18 + i * 25),
                    cv2.FONT_HERSHEY_SIMPLEX, scale, (80, 180, 255), 1, cv2.LINE_AA)
    cv2.imshow(TITLE, image)


def report(seconds, captured, samples):
    if not samples:
        print("No frames released during benchmark.")
        return
    print(f"{seconds:.2f} s | average capture {captured / seconds:.2f} FPS | "
          f"average preview {len(samples) / seconds:.2f} FPS | "
          f"processing mean {np.mean(samples):.2f} ms | P95 {np.percentile(samples, 95):.2f} ms")


def render(native: np.ndarray, resolution: str, warning, boxes, regions, padding: int) -> np.ndarray:
    """Block on warnings, otherwise redact native pixels before preview scaling."""
    if warning:
        width, height = RESOLUTIONS[resolution] or native.shape[1::-1]
        return np.zeros((height, width, 3), np.uint8)
    if boxes or regions:
        native = censor(native, boxes, regions, padding)
    return fit_frame(native, resolution)


def unique(image: np.ndarray, last: np.ndarray | None) -> bool:
    """Compare before drawing overlays so metric updates never count as fresh video."""
    return last is None or image.shape != last.shape or cv2.norm(image, last, cv2.NORM_INF) != 0


def preview(capture, resolution="native", benchmark=None, worker=None, regions=(), padding=6):
    draw_overlay(np.zeros((100, 900, 3), np.uint8), "Waiting for window... Q / Esc to exit")
    control = capture.source.start_free_threaded()
    try:
        waiting = perf_counter()
        started = None
        samples = []
        shown = last_count = 0
        capture_fps = preview_fps = 0.0
        previous = None
        last_image = None
        last_status = None
        delay_ms = 0
        last_scans = rate = 0
        while True:
            if capture.error:
                raise RuntimeError(capture.error)
            if capture.closed.is_set():
                print("Source closed.")
                return
            if control.is_finished():
                raise RuntimeError("Capture stopped unexpectedly. Check the source.")

            key = cv2.pollKey()
            if (key in (27, ord("q"), ord("Q"))
                    or cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1):
                return
            wait = SMOOTH_WAIT_SECONDS if worker and worker.mode == "smooth" else DEFAULT_WAIT_SECONDS
            capture.ready.wait(wait)
            now = perf_counter()
            if started is not None and benchmark and now - started >= benchmark:
                report(now - started, capture.count, samples)
                return

            frame = capture.take()
            if started is None:
                if frame is None:
                    if now - waiting > FIRST_FRAME_TIMEOUT_SECONDS:
                        raise RuntimeError("No frames received. Restore the window or try another app.")
                    continue
                started = interval = now

            if frame is not None:
                native, copy_ms = frame
                if worker:
                    worker.submit(native, capture.taken_at, copy_ms)

            if worker:
                sample, status = worker.output(now)
                scans = worker.scans
                fresh = sample is not None and sample is not previous
                blocked = sample is None
                changed = sample is not previous or status != last_status
                previous, last_status = sample, status
                label = ("SMOOTH - SAMPLED / MAY MISS TEXT" if worker.mode == "smooth"
                         else "STRICT - UNSAFE FOR LIVE")
                status = label + (" | " + status if status else "")
                boxes = sample.boxes if sample else []
                inference = sample.inference_ms if sample else 0
                device = worker.provider
            else:
                fresh = changed = frame is not None
                blocked = False
                boxes, inference, scans = [], 0, 0
                status, device = "OCR OFF - UNCENSORED", "off"

            refresh = now - interval >= 1
            if refresh:
                rate = (scans - last_scans) / (now - interval)
                last_scans = scans
                count = capture.count
                capture_fps = (count - last_count) / (now - interval)
                preview_fps = shown / (now - interval)
                last_count, shown, interval = count, 0, now
            if fresh or (changed and blocked):
                begin = perf_counter()
                pixels = sample.pixels if worker and not blocked else native
                image = render(pixels, resolution, blocked, boxes, regions, padding)
                capture_ms = sample.copy_ms if worker and not blocked else copy_ms
                ms = capture_ms + (perf_counter() - begin) * 1000
                size = f"{pixels.shape[1]}x{pixels.shape[0]} -> {image.shape[1]}x{image.shape[0]}"
            if fresh and unique(image, last_image):
                last_image = image
                shown += 1
                if benchmark:
                    samples.append(ms)
                if worker:
                    delay_ms = (perf_counter() - sample.captured) * 1000
            if changed or refresh:
                tracked = sample.tracked if worker and sample else 0
                draw_overlay(image.copy(), f"{size} | capture {capture_fps:.1f} FPS | "
                             f"preview {preview_fps:.1f} FPS | process {ms:.2f} ms\n"
                             f"{status} | {device} OCR {inference:.0f} ms | {rate:.1f} scans/s | "
                             f"{len(boxes) - tracked} direct | {tracked} tracked | {len(regions)} fixed | "
                             f"delay {delay_ms:.0f} ms")
    finally:
        if not control.is_finished():
            control.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--window", required=True, help="Unique part of a visible window title")
    parser.add_argument("--resolution", choices=RESOLUTIONS, default="native")
    parser.add_argument("--fps", type=int, choices=(30, 60), default=30)
    parser.add_argument("--benchmark", type=int, metavar="SECONDS", help="Measure for 1-600 seconds")
    parser.add_argument("--privacy", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--mode", choices=("strict", "smooth"),
                        help="Privacy playback (default: smooth). Use strict for inspected frames only.")
    parser.add_argument("--buffer-mib", type=int, default=1024)
    parser.add_argument("--ocr-side", type=int, default=1280, help="Detector long-side limit")
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    parser.add_argument("--delay", type=float, default=2, help="Minimum privacy delay in seconds")
    parser.add_argument("--ocr-hz", type=float, default=3)
    parser.add_argument("--confidence", type=float, default=0.5)
    parser.add_argument("--context-threshold", type=int, choices=(3, 4, 5), default=4,
                        help="Evidence points for ambiguous values (default 4)")
    parser.add_argument("--padding", type=int, default=6)
    parser.add_argument("--config", help="Private JSON settings file")
    args = parser.parse_args()
    if args.mode == "smooth" and not args.privacy:
        parser.error("Smooth mode requires --privacy")
    if not 1 <= args.buffer_mib <= 4096 or not 640 <= args.ocr_side <= 3840:
        parser.error("Use 1-4096 MiB and an OCR side between 640 and 3840 pixels.")
    if not 0 <= args.delay <= 30:
        parser.error("Delay must be between 0 and 30 seconds.")
    if args.benchmark is not None and not 1 <= args.benchmark <= 600:
        parser.error("--benchmark must be between 1 and 600 seconds")
    if not (0.1 <= args.ocr_hz <= 30 and 0 <= args.confidence <= 1 and args.padding >= 0):
        parser.error("Use 0.1-30 Hz, confidence 0-1 and nonnegative padding.")
    try:
        words, regions, categories = settings(args.config)
    except (OSError, ValueError, TypeError):
        parser.error("Cannot read privacy settings. Check the JSON and normalized coordinates.")
    worker = None
    try:
        user32.SetProcessDPIAware()
        capture = WindowCapture(select_window(args.window), args.fps)
        if args.privacy:
            worker = Worker(args.ocr_hz, args.confidence, words, categories, args.device, args.delay,
                            args.mode or "smooth", args.fps, args.buffer_mib, args.ocr_side, args.context_threshold)
        preview(capture, args.resolution, args.benchmark, worker, regions, args.padding)
    except KeyboardInterrupt:
        return 0
    except (ValueError, RuntimeError) as exc:
        print(f"Preview stopped: {exc}", file=sys.stderr)
        return 1
    except Exception:
        print("Capture or display failed. Check Windows permissions and the source.", file=sys.stderr)
        return 1
    finally:
        cv2.destroyAllWindows()
        if worker:
            worker.close()
    return 0
