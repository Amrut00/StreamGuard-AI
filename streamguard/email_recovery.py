"""Check isolated native text near email cues when detection was downscaled."""

import re

import cv2
import numpy as np

from streamguard.geometry import Quad
from streamguard.privacy import EMAIL

MAX_CROPS = 4


def runs(active):
    """Half-open bounds of consecutive occupied rows or columns."""
    return np.flatnonzero(np.diff(np.r_[False, active, False])).reshape(-1, 2)


def tokens(image, box):
    """Find long words on flat backgrounds in the cue row and directly below."""
    x, y, r, b = map(int, box)
    h = b - y
    if h < 10 or abs(box.points[0][1] - box.points[1][1]) > 0.1 * h:
        return
    left, top = max(0, x - 3 * h), max(0, y - h // 3)
    patch = image[top:b + h, left:r + 8 * h]
    if not patch.size:
        return
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    diff = np.abs(gray.astype(np.int16) - int(np.median(gray)))
    if np.mean(diff < 20) < 0.65:
        return
    ink = diff > 40
    for a, z in runs(ink.any(axis=1)):
        height = z - a
        if not 0.25 * h <= height <= h or a == 0 or z == len(ink):
            continue
        # Bridge small inter-character gaps, leaving spaces between words.
        gap = max(2, round(height * 0.3))
        occupied = ink[a:z].any(axis=0)
        start = 0
        for lo, hi in runs(~occupied):
            if hi - lo < gap:
                continue
            if start and 5 * height <= lo - start <= 30 * height:
                yield tuple(map(int, (left + start, top + a, left + lo, top + z)))
            start = hi


def recover_emails(image, rows, masks, recognizer, confidence):
    """Batch a few ambiguous words through the existing recognizer, no detector."""
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    candidates = {}
    for box, text in rows:
        if not re.search(r"@|e[ -]?mail", text, re.I):
            continue
        for rect in tokens(image, box):
            x, y, r, b = rect
            candidates[rect] = image[max(0, y - 2):b + 2, max(0, x - 2):r + 2]
            if len(candidates) == MAX_CROPS:
                break
        if len(candidates) == MAX_CROPS:
            break
    if not candidates:
        return masks
    result = recognizer(TextRecInput(list(candidates.values()), True))
    refined = list(masks)
    for rect, text, score in zip(candidates, result.txts, result.scores, strict=True):
        if score < confidence or not EMAIL.fullmatch(text.strip()):
            continue
        x, y, r, b = rect
        # Only replace an unambiguous same-line mask. Keep its horizontal
        # extent if the first reading could contain a longer local part.
        overlapping = []
        for old in masks:
            l, t, right, bottom = map(int, old)
            overlap = min(right, r) - max(l, x)
            if (abs(old.points[0][1] - old.points[1][1]) <= 0.1 * (bottom - t)
                    and bottom - t <= 3.5 * (b - y)
                    and y <= (t + bottom) / 2 <= b and t <= y and bottom >= b
                    and overlap >= 0.6 * max(r - x, right - l)):
                overlapping.append(old)
        if len(overlapping) == 1 and overlapping[0] in refined:
            old = overlapping[0]
            l, _, right, _ = map(int, old)
            x, r = min(x, l), max(r, right)
            refined.remove(old)
        refined.append(Quad(((x, y), (r, y), (r, b), (x, b))))
    return sorted(set(refined), key=tuple)
