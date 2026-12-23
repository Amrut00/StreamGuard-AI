"""Delay only inspected snapshots, never pair old coordinates with new pixels."""

from collections import deque
from dataclasses import dataclass
from math import ceil

import cv2
import numpy as np


QUEUE_HEADROOM = 4


@dataclass(eq=False)
class Snapshot:
    """Keep the native input, capture time and its own inspection result together."""

    sequence: int
    captured: float
    pixels: np.ndarray
    boxes: list
    inference_ms: float
    copy_ms: float = 0
    scene: int = 0
    inspected: bool = False
    tracked: int = 0


def scene_thumbnail(image, previous):
    thumb = cv2.resize(image, (48, 27), interpolation=cv2.INTER_NEAREST)
    if previous is None:
        return thumb, False
    difference = cv2.absdiff(thumb, previous)[:, :, :3]
    return thumb, bool(np.mean(difference) > 45 or np.mean(difference.max(axis=2) > 65) > 0.42)


def capacity(delay: float, fps: float, size: int, budget: int) -> int:
    """Allow scheduling jitter and reject a pixel budget too small for the delay."""
    slots = ceil(delay * fps) + QUEUE_HEADROOM
    required = slots * size
    if required > budget:
        raise ValueError(f"Delay queue requires {ceil(required / 2**20)} MiB. "
                         "Reduce source size or FPS, or increase --buffer-mib.")
    return slots


class Timeline:
    """Strict playback holds the last inspected snapshot when OCR falls behind."""

    def __init__(self, delay, budget=256 * 1024 * 1024):
        self.delay = delay
        self.budget = budget
        self.slots = 90
        self.clear()

    def clear(self):
        self.queue = deque()
        self.current = None
        self.used = 0
        self.last_release = None
        self.thumbnail = None
        self.scene = 0

    def add(self, sample):
        # Keep the oldest due frame when full. Backpressure limits new scans.
        if self.full(sample.pixels.nbytes):
            raise BufferError("Inspected frame queue is full")
        self.thumbnail, cut = scene_thumbnail(sample.pixels, self.thumbnail)
        self.scene += int(cut)
        sample.scene = self.scene
        self.queue.append(sample)
        self.used += sample.pixels.nbytes

    def full(self, size):
        return bool(self.queue) and (self.used + size > self.budget or len(self.queue) >= self.slots)

    def poll(self, now, latest):
        while self.queue and self.queue[0].captured + self.delay <= now:
            self.current = self.queue.popleft()
            self.used -= self.current.pixels.nbytes
            self.last_release = now
        if not self.current:
            return None, "Waiting for inspected frame"
        if self.current.sequence != latest and (not self.queue or now - self.last_release > 1):
            return self.current, "FROZEN - holding inspected frame"
        return self.current, ""
