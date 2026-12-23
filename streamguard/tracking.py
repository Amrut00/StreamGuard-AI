"""Experimental sampled playback with local template tracking and delayed lookahead."""

from collections import deque

import cv2
import numpy as np

from streamguard.geometry import Quad
from streamguard.timeline import Snapshot, scene_thumbnail


def moved(box, dx, dy, width, height):
    if isinstance(box, Quad):
        return box.shifted(dx, dy)
    x, y, r, b = box
    return max(0, x + dx - 2), max(0, y + dy - 2), min(width, r + dx + 2), min(height, b + dy + 2)


def prefix(source, target, box):
    """Verify shared leading glyphs, even when the rest has not been typed yet."""
    x, y, r, b = box
    h, w = target.shape[:2]
    if (x < 0 or y < 0 or r > w or b > h or r - x < 10 or b - y < 8
            or isinstance(box, Quad) and abs(box.points[0][1] - box.points[1][1]) > (b - y) * 0.25):
        return None
    # Require a distinctive prefix rather than a blank background or caret.
    a = cv2.cvtColor(source[y:b, x:r], cv2.COLOR_BGRA2GRAY)
    n = min(a.shape[1], max(12, (b - y) // 2))
    ink = a[:, :n]
    if ink.std() < 16 or np.count_nonzero(np.ptp(ink, axis=0) > 35) < 5:
        return None
    left, top = max(0, x - 10), max(0, y - 48)
    region = target[top:min(h, b + 48), left:min(w, x + n + 10)]
    scores = cv2.matchTemplate(cv2.cvtColor(region, cv2.COLOR_BGRA2GRAY), ink, cv2.TM_CCOEFF_NORMED)
    _, score, _, (u, v) = cv2.minMaxLoc(scores)
    if score < 0.94:
        return None
    px, py = left + u, top + v
    line = cv2.cvtColor(target[py:py + b - y, px:px + r - x], cv2.COLOR_BGRA2GRAY)
    # Use a tight end only on simple backgrounds with a clear blank tail.
    active = np.flatnonzero(np.ptp(line, axis=0) > 35)
    if not len(active):
        return None
    end = min(w, px + max(n, int(active[-1]) + 3))
    return Quad(((px, py), (end, py), (end, py + b - y), (px, py + b - y)))


def wide_motion(target, template, x, y):
    """Locate rapid motion cheaply, then verify the translation at native scale."""
    h, w = template.shape
    left, top = max(0, x - 320), max(0, y - 160)
    area = cv2.cvtColor(target[top:y + h + 160, left:x + w + 320], cv2.COLOR_BGRA2GRAY)
    def shrink(image):
        return cv2.resize(image, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)

    scores = cv2.matchTemplate(shrink(area), shrink(template), cv2.TM_CCOEFF_NORMED)
    _, coarse, _, (u, v) = cv2.minMaxLoc(scores)
    if coarse < 0.53:
        return None
    a, b = max(0, 4 * u - 6), max(0, 4 * v - 6)
    crop = area[b:4 * v + h + 7, a:4 * u + w + 7]
    if crop.shape[0] < h or crop.shape[1] < w:
        return None
    _, score, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(crop, template, cv2.TM_CCOEFF_NORMED))
    if score < 0.88:
        # Partial occlusion can hide the middle. Require both ends to agree.
        patch = crop[dy:dy + h, dx:dx + w]
        for section in (slice(0, w // 4), slice(3 * w // 4, w)):
            edge = template[:, section]
            if edge.std() < 10 or cv2.matchTemplate(
                    patch[:, section], edge, cv2.TM_CCOEFF_NORMED)[0, 0] < 0.88:
                return None
    return left + a + dx - x, top + b + dy - y


def follow(source, target, box, *, verified_only=False):
    """Track by translation from an OCR anchor. Never chain pose estimates."""
    height, width = target.shape[:2]
    x, y, right, bottom = box
    x, y = max(x, 0), max(y, 0)
    right, bottom = min(right, width), min(bottom, height)
    patch = source[y:bottom, x:right]
    if not patch.size:
        return box
    if cv2.norm(patch, target[y:bottom, x:right], cv2.NORM_INF) == 0:
        return box
    line_height = bottom - y
    if isinstance(box, Quad):
        line_height = int(np.linalg.norm(np.subtract(box.points[3], box.points[0])))
    radius = min(100, max(36, 3 * line_height))
    left, top = max(x - radius, 0), max(y - radius, 0)
    end, base = min(right + radius, width), min(bottom + radius, height)
    area = target[top:base, left:end]
    template = cv2.cvtColor(patch, cv2.COLOR_BGRA2GRAY)
    if min(template.shape) >= 8 and template.std() > 8:
        search = cv2.cvtColor(area, cv2.COLOR_BGRA2GRAY)
        scores = cv2.matchTemplate(search, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, (dx, dy) = cv2.minMaxLoc(scores)
        if score >= 0.85:
            return moved(box, left + dx - x, top + dy - y, width, height)
        if isinstance(box, Quad) and min(template.shape) >= 14 and template.shape[1] >= 70:
            shift = wide_motion(target, template, x, y)
            if shift is not None:
                return moved(box, *shift, width, height)
    partial = prefix(source, target, box)
    if partial is not None:
        return partial
    if verified_only:
        return None
    # A flat erased field has no visible glyphs. Avoid covering unrelated rows.
    if isinstance(box, Quad) and cv2.cvtColor(target[y:bottom, x:right], cv2.COLOR_BGRA2GRAY).std() < 2:
        return None
    if isinstance(box, Quad):
        return box
    pad = max(3, line_height // 3)
    return max(x - pad, 0), max(y - pad, 0), min(right + pad, width), min(bottom + pad, height)


def covered(candidate, masks) -> bool:
    """Check polygon containment after a cheap bounding rectangle check."""
    if candidate in masks:
        return True
    if not isinstance(candidate, Quad):
        return False
    x, y, right, bottom = candidate
    for mask in masks:
        a, b, c, d = mask
        if isinstance(mask, Quad) and a <= x and b <= y and c >= right and d >= bottom:
            contour = np.float32(mask.points)
            if all(cv2.pointPolygonTest(contour, (float(u), float(v)), False) >= 0
                   for u, v in candidate.points):
                return True
    return False


def backtrack(frame, queue, masks):
    """Look past intermediate empty scans, up to the full buffered interval."""
    tested = set()
    for future in queue:
        if future.scene != frame.scene:
            break
        if not future.inspected or future.sequence <= frame.sequence:
            continue
        for box in future.boxes:
            if box in masks:
                continue
            x, y, right, bottom = box
            # Ignore fields already covered by a longer mask at this location.
            if any(abs(a - x) <= 10 and abs(b - y) <= 10 and c >= right - 5 for a, b, c, d in masks):
                continue
            key = (x // 8, y // 8, (right - x) // 12)
            if key in tested:
                continue
            tested.add(key)
            earlier = prefix(future.pixels, frame.pixels, box)
            if earlier is not None:
                masks.add(earlier)


class VideoTimeline:
    """Smooth playback pairs delayed video with same-scene OCR references."""

    def __init__(self, delay, hz):
        self.delay = delay
        # Use nearby scans for motion and the full delay for prefix lookahead.
        self.horizon = max(1, 2 / hz)
        self.slots = 0
        self.clear()

    def clear(self):
        self.queue = deque()
        self.previous = self.current = self.thumbnail = None
        self.scene = 0

    def push(self, frame):
        self.thumbnail, cut = scene_thumbnail(frame.pixels, self.thumbnail)
        self.scene += int(cut)
        frame.scene = self.scene
        if len(self.queue) >= self.slots:
            # A stalled display may drop old frames, never advance a deadline.
            self.queue.popleft()
        self.queue.append(frame)

    def complete(self, frame):
        # With a very short delay the sampled input may have left the queue
        # before inference finished. Keep its geometry for nearby frames only.
        if self.queue and frame.sequence < self.queue[0].sequence:
            self.previous = frame

    def poll(self, now):
        if not self.queue or self.queue[0].captured + self.delay > now:
            return self.current, "" if self.current else "Buffering"
        frame = self.queue[0]
        prior = self.previous
        if frame.inspected:
            self.previous = frame
        anchors = []
        if self.previous is not None and self.previous.scene == frame.scene:
            if frame.captured - self.previous.captured <= self.horizon:
                anchors.append(self.previous)
        # A later completed scan can protect earlier frames still in the buffer.
        for future in self.queue:
            if future.scene != frame.scene or future.captured - frame.captured > self.horizon:
                break
            if future.inspected and future is not frame:
                anchors.append(future)
                break
        if not anchors:
            if len(self.queue) > 1 and self.queue[1].captured + self.delay <= now:
                self.queue.popleft()
            return self.current, "FROZEN - waiting for scene OCR"
        self.queue.popleft()
        direct = set(frame.boxes)
        boxes = direct.copy()
        # Rescue an occluded value even on an inspected frame when another
        # same-scene scan supplies a visually verified match.
        references = [a for a in anchors if a is not frame]
        if (frame.inspected and prior and prior.scene == frame.scene
                and frame.captured - prior.captured <= self.horizon):
            references.append(prior)
        references.sort(key=lambda a: abs(frame.captured - a.captured))
        for anchor in references:
            for box in anchor.boxes:
                if box in boxes:
                    continue
                estimate = follow(anchor.pixels, frame.pixels, box, verified_only=frame.inspected)
                if estimate is not None and not covered(estimate, boxes):
                    boxes.add(estimate)
        backtrack(frame, self.queue, boxes)
        self.current = Snapshot(frame.sequence, frame.captured, frame.pixels, sorted(boxes, key=tuple),
                                anchors[-1].inference_ms, frame.copy_ms, frame.scene, frame.inspected,
                                len(boxes - direct))
        return self.current, ""
