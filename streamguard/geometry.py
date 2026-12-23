"""Native OCR quadrilaterals ordered top left, top right, bottom right, bottom left."""

from dataclasses import dataclass
from functools import cached_property

import cv2
import numpy as np


MIN_EDGE_CONFIDENCE = 0.75
MIN_LABEL_CONFIDENCE = 0.85


@dataclass(frozen=True)
class Quad:
    points: tuple

    @classmethod
    def from_points(cls, points):
        return cls(tuple((float(x), float(y)) for x, y in points))

    @cached_property
    def bounds(self):
        p = np.asarray(self.points)
        return tuple(np.floor(p.min(axis=0)).astype(int)) + tuple(np.ceil(p.max(axis=0)).astype(int))

    def __iter__(self):
        # A search window for tracking and diagnostics only.
        return iter(self.bounds)

    def shifted(self, dx, dy):
        return Quad(tuple((x + dx, y + dy) for x, y in self.points))

    def substring(self, text, start, end, characters, image=None):
        """Map character edges into the rectified line, then project back."""
        if not characters or start == 0 and end == len(text):
            return self
        indices = [i for i, char in enumerate(text) if not char.isspace()]
        chars = [item for item in characters if item[0].strip()]
        if len(indices) != len(chars) or any(text[i] != c[0] for i, c in zip(indices, chars)):
            return self
        selected = [j for j, i in enumerate(indices) if start <= i < end]
        if not selected:
            return self
        first, last = selected[0], selected[-1]
        src = np.float32(self.points)
        width = np.linalg.norm(src[1] - src[0])
        height = np.linalg.norm(src[3] - src[0])
        if width < height or height < 2 or not cv2.isContourConvex(src):
            return self
        dst = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
        matrix = cv2.getPerspectiveTransform(src, dst)
        polygons = np.float32([c[2] for c in chars])
        rectified = cv2.perspectiveTransform(polygons, matrix)
        left = rectified[:, :, 0].min(axis=1)
        right = rectified[:, :, 0].max(axis=1)
        if (not np.isfinite(rectified).all() or min(left) < -3 or max(right) > width + 3
                or np.any(right <= left) or np.any(np.diff(left) <= 0)
                or np.any(rectified[:, :, 1] < -height * 0.3)
                or np.any(rectified[:, :, 1] > height * 1.3)):
            return self
        margin = np.ceil(height * 0.2)
        # If a cut is uncertain, include any doubtful neighbours and stop
        # at the inner edge of the first reliable *outside* glyph.
        stop = width
        if last + 1 < len(chars):
            edge = right[last]
            if min(chars[last][1], chars[last + 1][1]) < MIN_EDGE_CONFIDENCE:
                after = next(
                    (i for i in range(last + 1, len(chars)) if chars[i][1] >= MIN_EDGE_CONFIDENCE),
                    None,
                )
                edge = max(edge, left[after]) if after is not None else width
            stop = min(width, edge + margin)
        boundary = None
        if (first and image is not None and text[:start].rstrip().endswith((":", "="))
                and chars[first - 1][1] >= MIN_LABEL_CONFIDENCE):
            # Anchor the edge in the measured blank gap after a form label.
            # If the background is textured or the gap is unclear, keep extra coverage.
            line = cv2.warpPerspective(image, matrix, (round(width), round(height)))
            gray = cv2.cvtColor(line, cv2.COLOR_BGRA2GRAY)
            blank = np.ptp(gray, axis=0) < 35
            edge = int(round(left[first]))
            lo, hi = max(0, edge - int(height * 0.5)), min(len(blank), edge + int(height * 0.25))
            gaps = np.flatnonzero(np.diff(np.r_[False, blank[lo:hi], False])).reshape(-1, 2)
            for a, b in gaps:
                if b - a >= 6 and lo + a <= edge <= lo + b + 3 and b < hi - lo:
                    boundary = lo + b - 1
                    break
        if boundary is None and first:
            edge = left[first]
            if min(chars[first - 1][1], chars[first][1]) < MIN_EDGE_CONFIDENCE:
                before = next(
                    (i for i in range(first - 1, -1, -1) if chars[i][1] >= MIN_EDGE_CONFIDENCE),
                    None,
                )
                edge = min(edge, right[before]) if before is not None else 0
            boundary = max(0, edge - margin)
        dst[[0, 3], 0] = boundary or 0
        dst[[1, 2], 0] = stop
        return Quad.from_points(cv2.perspectiveTransform(dst[None], np.linalg.inv(matrix))[0])
