"""Run the local, uncensored Windows development preview."""

import argparse
import sys
from time import perf_counter

import cv2
import numpy as np

from capture import RESOLUTIONS, TITLE, WindowCapture, fit_frame, select_window, user32


def draw_overlay(image, stats):
    width = image.shape[1]
    scale = min(0.65, width / 1900)
    cv2.rectangle(image, (0, 0), (width, 36), (15, 15, 15), -1)
    cv2.putText(image, "UNCENSORED | " + stats, (5, 24),
                cv2.FONT_HERSHEY_SIMPLEX, scale, (80, 180, 255), 1, cv2.LINE_AA)
    cv2.imshow(TITLE, image)


def report(seconds, captured, samples):
    print(f"{seconds:.2f} s | average capture {captured / seconds:.2f} FPS | "
          f"average preview {len(samples) / seconds:.2f} FPS | "
          f"processing mean {np.mean(samples):.2f} ms | P95 {np.percentile(samples, 95):.2f} ms")


def preview(capture, resolution="native", benchmark=None):
    draw_overlay(np.zeros((100, 900, 3), np.uint8), "Waiting for window... Q / Esc to exit")
    control = capture.source.start_free_threaded()
    try:
        waiting = perf_counter()
        started = None
        samples = []
        shown = last_count = 0
        capture_fps = preview_fps = 0.0
        while True:
            if capture.error:
                raise RuntimeError(capture.error)
            if capture.closed.is_set():
                print("Source closed.")
                return
            if control.is_finished():
                raise RuntimeError("Capture stopped unexpectedly. Check the source.")

            key = cv2.pollKey()
            if key in (27, ord("q"), ord("Q")) or cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1:
                return
            capture.ready.wait(0.025)
            now = perf_counter()
            if started is not None and benchmark and now - started >= benchmark:
                report(now - started, capture.count, samples)
                return

            frame = capture.take()
            if started is None:
                if frame is None:
                    if now - waiting > 5:
                        raise RuntimeError("No frames received. Restore the window or try another app.")
                    continue
                started = interval = now

            refresh = now - interval >= 1
            if refresh:
                count = capture.count
                capture_fps = (count - last_count) / (now - interval)
                preview_fps = shown / (now - interval)
                last_count, shown, interval = count, 0, now
            if frame is not None:
                native, copy_ms = frame
                begin = perf_counter()
                image = fit_frame(native, resolution)
                ms = copy_ms + (perf_counter() - begin) * 1000
                size = f"{native.shape[1]}x{native.shape[0]} -> {image.shape[1]}x{image.shape[0]}"
                shown += 1
                if benchmark:
                    samples.append(ms)
            if frame is not None or refresh:
                draw_overlay(image, f"{size} | capture {capture_fps:.1f} FPS | "
                             f"preview {preview_fps:.1f} FPS | process {ms:.2f} ms")
    finally:
        if not control.is_finished():
            control.stop()


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--window", required=True, help="Unique part of a visible window title")
    parser.add_argument("--resolution", choices=RESOLUTIONS, default="native")
    parser.add_argument("--fps", type=int, choices=(30, 60), default=30)
    parser.add_argument("--benchmark", type=int, metavar="SECONDS", help="Measure for 1-600 seconds")
    args = parser.parse_args()
    if args.benchmark is not None and not 1 <= args.benchmark <= 600:
        parser.error("--benchmark must be between 1 and 600 seconds")
    try:
        user32.SetProcessDPIAware()
        capture = WindowCapture(select_window(args.window), args.fps)
        preview(capture, args.resolution, args.benchmark)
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
