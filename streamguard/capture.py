"""Select a Windows source and hand the latest native frame to the preview."""

import ctypes
from ctypes import wintypes
from threading import Event, Lock
from time import perf_counter

import cv2
import numpy as np
from windows_capture import WindowsCapture

WIDTH, HEIGHT = 1280, 720
TITLE = "StreamGuard AI - EXPERIMENTAL - UNSAFE FOR LIVE BROADCAST"
user32 = ctypes.WinDLL("user32", use_last_error=True)


def select_window(query: str) -> int:
    """Resolve one visible window to its handle, which survives title changes."""
    query = query.strip().casefold()
    if not query or query == TITLE.casefold():
        raise ValueError("Choose a non-empty title other than the preview.")
    matches = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(1024)
            user32.GetWindowTextW(hwnd, title, len(title))
            if query in title.value.casefold() and title.value != TITLE:
                matches.append(hwnd)
        return True

    if not user32.EnumWindows(visit, 0):
        raise RuntimeError("Windows could not enumerate sources.")
    if len(matches) != 1:
        raise ValueError(f"Found {len(matches)} matching windows. Use a unique title fragment.")
    if user32.IsIconic(matches[0]):
        raise ValueError("Restore the minimized window before capturing.")
    return matches[0]


RESOLUTIONS = {"native": None, "1080p": (1920, 1080), "720p": (WIDTH, HEIGHT)}


def validate(pixels: np.ndarray) -> None:
    if (not isinstance(pixels, np.ndarray) or pixels.dtype != np.uint8
            or pixels.ndim != 3 or pixels.shape[2] != 4 or not pixels.size):
        raise ValueError("Invalid capture frame.")


def fit_frame(pixels: np.ndarray, resolution: str = "native") -> np.ndarray:
    """Build a separate BGR preview without enlarging or modifying native pixels."""
    validate(pixels)
    h, w = pixels.shape[:2]
    width, height = RESOLUTIONS[resolution] or (w, h)
    scale = min(1, width / w, height / h)
    if scale < 1:
        w, h = max(1, round(w * scale)), max(1, round(h * scale))
        pixels = cv2.resize(pixels, (w, h), interpolation=cv2.INTER_AREA)
    image = cv2.cvtColor(pixels, cv2.COLOR_BGRA2BGR)
    if (w, h) == (width, height):
        return image
    x, y = (width - w) // 2, (height - h) // 2
    return cv2.copyMakeBorder(image, y, height - h - y, x, width - w - x, cv2.BORDER_CONSTANT)


class WindowCapture:
    """Copy unique updates out of Windows-owned memory into one replaceable slot."""

    def __init__(self, hwnd, fps=30):
        self.source = WindowsCapture(window_hwnd=hwnd, cursor_capture=False)
        self.source.event(self.on_frame_arrived)
        self.source.event(self.on_closed)
        self.closed = Event()
        self.ready = Event()
        self.lock = Lock()
        self.latest = self.previous = None
        self.error = None
        self.count = 0
        self.period = 1 / fps
        self.next_frame = 0

    def on_frame_arrived(self, frame, control):
        start = perf_counter()
        if start < self.next_frame:
            return
        try:
            pixels = frame.frame_buffer
            validate(pixels)
            if (self.previous is not None and self.previous.shape == pixels.shape
                    and cv2.norm(pixels, self.previous, cv2.NORM_INF) == 0):
                return
            # Keep the original schedule through small delays, reset after a stall.
            if start - self.next_frame >= self.period:
                self.next_frame = start
            self.next_frame += self.period
            # Windows releases the mapped buffer when this callback returns.
            self.previous = pixels.copy()
            elapsed_ms = (perf_counter() - start) * 1000
            with self.lock:
                self.count += 1
                self.latest = self.previous, elapsed_ms
                self.timestamp = start
                self.ready.set()
        except Exception:
            self.error = "Could not process a capture frame. Restore the window and retry."
            control.stop()

    def on_closed(self):
        self.closed.set()
        self.ready.set()

    def take(self) -> tuple[np.ndarray, float] | None:
        with self.lock:
            result, self.latest = self.latest, None
            if result is not None:
                self.taken_at = self.timestamp
            self.ready.clear()
            return result
