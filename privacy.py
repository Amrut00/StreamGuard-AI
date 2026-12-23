"""Match sensitive spans in nearby OCR boxes. All coordinates are native pixels."""

import json
import math
import re
import unicodedata
from pathlib import Path

import cv2
import numpy as np

from geometry import Quad

CATEGORIES = {"email", "india", "international", "card", "pan", "keywords"}
EMAIL = re.compile(r"[\w-]+(?:\s*[.+]\s*[\w-]+)*\s*@\s*[\w-]+(?:\s*\.\s*[\w-]+)*\s*\.\s*[a-z]{2,24}\b", re.I)
PAN = re.compile(r"(?<!\w)[A-Z]{5}[ -]*[0-9OI]{4}[ -]*[A-Z](?!\w)", re.I)
NUMBER = re.compile(r"(?<!\w)\+?\s*\(?[0-9OI](?:[ ().-]*[0-9OI]){7,18}(?!\w)", re.I)
FIELD = re.compile(
    r"\b(?:my\s+)?((?:e[\s-]?)?mail|whats\s*app|call|contact|phone|mobile|cell(?:phone)?|telephone|tel|mob|ph|card|pan)\b"
    r"\.?\s*(?:(?:(?:address|id|number|no|num)\b\.?|#)\s*(?:is\b\s*|[:=–-]\s*)?|"
    r"is\b\s*|[:=]\s*|[-–]\s+|(?:me\s+)?(?:on|at)\s+|(?=[+(\d]))", re.I)
HUD = r"(?:score|xp|level|coins?|damage|health|fps|ping|resolution|views?|subscribers?|price|total|usd|inr|eur|timestamp)"
BEFORE = re.compile(rf"(?:\b{HUD}\b\s*[:=+-]?|[$₹€£])\s*$", re.I)
AFTER = re.compile(rf"^\s*(?:%|{HUD}\b|[$₹€£])", re.I)
LABEL = re.compile(r"(e[ -]?mail|phone|ph|contact|whatsapp|mobile|call)", re.I)


def evidence(text, start, end, *, field=False, pattern=False, nearby=False):
    """Rule points, not a probability. Only directly attached units count against a token."""
    score = 5 * field + 4 * pattern + int(nearby)
    if BEFORE.search(text[:start]) or AFTER.match(text[end:]):
        score -= 3
    return score


def field_kind(label, categories):
    if label.lower().endswith("mail"):
        return "email" if "email" in categories else None
    if label.lower() in ("card", "pan"):
        return label.lower() if label.lower() in categories else None
    return "phone" if categories & {"international", "india"} else None


def settings(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig")) if path else {}
    if not isinstance(data, dict) or data.keys() - {"keywords", "regions", "categories"}:
        raise ValueError
    words = data.get("keywords", [])
    regions = data.get("regions", [])
    categories = data.get("categories", sorted(CATEGORIES))
    if not all(isinstance(v, list) for v in (words, regions, categories)):
        raise ValueError
    if not all(isinstance(w, str) and w.strip() for w in words) or not set(categories) <= CATEGORIES:
        raise ValueError
    for box in regions:
        if (not isinstance(box, list) or len(box) != 4 or
                not all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
                or box[0] >= box[2] or box[1] >= box[3]):
            raise ValueError
    return words, regions, set(categories)


def luhn(number):
    total = 0
    for index, digit in enumerate(reversed(number)):
        value = int(digit) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def spans(text, words=(), categories=CATEGORIES, threshold=4, boundaries=()):
    # An @ after a plausible local part or a dialling prefix gives evidence
    # before a complete domain or subscriber number is available.
    if "email" in categories:
        for match in re.finditer(r"(?<![\w.+-])[\w+-]+(?:\.[\w+-]+)*@[\w.-]*", text):
            if match.group().split("@")[1].strip().lower() != "localhost":
                yield match.span()
    if "international" in categories or "india" in categories:
        for match in re.finditer(r"(?<!\w)\+[1-9](?:[ ()-]*\d){3,14}(?!\d)", text):
            if ("international" in categories or match.group().startswith("+91")) and (
                    len(match.group()) >= 7 or " " in match.group() or match.group().startswith("+91")) and (
                    evidence(text, *match.span(), pattern=True) >= threshold):
                yield match.span()
    # Protect partial entries while a clearly labelled field is being edited.
    for match in FIELD.finditer(text):
        label = field_kind(match.group(1), categories)
        value = text[match.end():]
        if label == "email":
            partial = re.match(r"[\w@.+-]+", value)
        elif label == "pan":
            partial = re.match(r"[a-zA-Z0-9]+", value)
        elif label in ("phone", "card"):
            partial = re.match(r"[+(\d][\d ().-]*", value)
        else:
            continue
        if partial:
            start, end = match.end(), match.end() + len(partial.group().rstrip())
            # Avoid treating "email is useful for ..." as an address field.
            if (label == "email" and text[start:end].isalpha() and
                    not match.group().lower().startswith("my ") and
                    re.match(r"\s+[a-zA-Z]", value[partial.end():])):
                continue
            if label == "phone" and re.match(r"\d{1,2}:\d{2}\b|\d{4}-\d{2}-\d{2}\b", value):
                continue
            if evidence(text, start, end, field=True, nearby=start in boundaries) >= threshold:
                yield start, end
    for name, pattern in (("email", EMAIL), ("pan", PAN)):
        if name in categories:
            for match in pattern.finditer(text):
                yield match.span()
    if "keywords" in categories:
        for word in words:
            pattern = r"\s+".join(map(re.escape, word.split()))
            for match in re.finditer(r"(?<!\w)" + pattern + r"(?!\w)", text, re.I):
                yield match.span()
    for match in NUMBER.finditer(text):
        raw = match.group().strip().upper()
        if raw.count("O") + raw.count("I") > 2:
            continue
        digits = re.sub(r"\D", "", raw.replace("O", "0").replace("I", "1"))
        if len(set(digits)) == 1:
            continue
        if raw.startswith(("+", "00")):
            code = digits if raw.startswith("+") else digits[2:]
            if "international" in categories and re.fullmatch(r"[1-9]\d{7,14}", code):
                yield match.span()
            elif "india" in categories and re.fullmatch(r"91[6-9]\d{9}", code):
                yield match.span()
        elif "india" in categories and re.fullmatch(r"91[6-9]\d{9}", digits):
            yield match.span()
        elif "india" in categories and re.fullmatch(r"0?[6-9]\d{9,10}", digits):
            if evidence(text, *match.span(), pattern=True, nearby=match.start() in boundaries) >= threshold:
                yield match.span()
        elif "card" in categories and 13 <= len(digits) <= 19 and luhn(digits):
            yield match.span()


def precise_box(box, text, start, end, characters, image=None):
    if isinstance(box, Quad):
        return box.substring(text, start, end, characters, image)
    x, y, r, b = box
    quad = Quad(((x, y), (r, y), (r, b), (x, b)))
    return quad.substring(text, start, end, characters).bounds


def early_ink(image, box):
    """Detect one or two unrecognized glyphs beside a standalone form label."""
    x, y, right, bottom = box
    h = bottom - y
    if h < 10 or not isinstance(box, Quad) or abs(box.points[0][1]-box.points[1][1]) > h*.15:
        return None
    x = right + max(2, h//6)
    y = max(0, y-h//4)
    strip = image[y:bottom+h//4, x:x+5*h]
    if strip.shape[1] < h:
        return None
    gray = cv2.cvtColor(strip, cv2.COLOR_BGRA2GRAY)
    background = np.median(gray)
    ink = (np.abs(gray.astype(np.int16) - int(background)) > 55).astype(np.uint8)
    left, top, width, height = cv2.boundingRect(ink)
    if height < h*.28 or width > 2.4*h or left > 3.5*h or ink.mean() > .25:
        return None
    a, b = x+left, y+top
    return Quad(((a,b), (a+width,b), (a+width,b+height), (a,b+height)))


class Edits:
    """One-scan numeric continuity using transient fingerprints, never stored text."""

    def __init__(self):
        self.previous = []

    def update(self, rows, found):
        current = []
        for box, text in rows:
            if not re.fullmatch(r"[\d +().-]+", text):
                continue
            digits = re.sub(r"\D", "", text)
            if not 4 <= len(digits) <= 20:
                continue
            x, y, _, b = box
            # Match insertion, substitution or deletion anywhere within the field.
            variants = {hash(digits)}
            variants.update(hash(digits[:i]+digits[i+1:]) for i in range(len(digits)))
            if box in found or any(abs(x-px) <= b-y and abs(y-py) < (b-y)/2
                                   and not variants.isdisjoint(old) for px, py, old in self.previous):
                found.add(box)
                current.append((x, y, variants))
        self.previous = current[:64]


def detect(rows, words=(), categories=CATEGORIES, characters=None, image=None,
           threshold=4, edits=None):
    """Join adjacent same-line boxes and mask only boxes overlapping a match."""
    rows = list(rows)
    lines = []
    for box, text in sorted(rows, key=lambda item: tuple(item[0])[1]):
        x, y, right, bottom = box
        center = (y + bottom) / 2
        for line in reversed(lines):
            prior = line[0][0]
            _, top, _, base = prior
            if isinstance(prior, Quad) and isinstance(box, Quad):
                a, b, c, d = prior.points
                dx, dy = b[0]-a[0], b[1]-a[1]
                length = max(1, math.hypot(dx, dy))
                distance = abs(dx*(center-(top+base)/2) - dy*((x+right)/2-(a[0]+c[0])/2))/length
                aligned = distance <= .5*math.dist(a, d)
            else:
                aligned = abs(center - (top + base) / 2) <= .5 * (bottom-y)
            if aligned:
                line.append((box, text))
                break
        else:
            lines.append([(box, text)])

    found = set()
    for line in lines:
        text = ""
        offsets = []
        last = None
        for box, part in sorted(line, key=lambda item: tuple(item[0])):
            if last:
                x, y, _, bottom = box
                gap = x - tuple(last)[2]
                field = FIELD.fullmatch(text.strip())
                simple = LABEL.fullmatch(text)
                if gap > (4 if field or simple else 2) * (bottom-y):
                    text += "|"
                elif simple and (not text.lower().endswith("mail") or gap > (bottom-y)*.5):
                    text += ": "
                else:
                    text += " "
            part = unicodedata.normalize("NFKC", part).strip()
            offsets.append((len(text), len(text) + len(part), box))
            text += part
            last = box
        field = FIELD.fullmatch(text) or LABEL.fullmatch(text)
        if image is not None and field and field_kind(field.group(1), categories) in ("email", "phone"):
            patch = early_ink(image, last)
            if patch:
                found.add(patch)
        matches = []
        boundaries = {left for left, _, _ in offsets[1:]}
        for start, end in sorted(spans(text, words, categories, threshold, boundaries)):
            if matches and start < matches[-1][1]:
                matches[-1] = matches[-1][0], max(end, matches[-1][1])
            else:
                matches.append((start, end))
        # A single line may contain two separate numbers with no label between.
        for left, right, box in offsets:
            if not any(left < end and right > start for start, end in matches):
                if (not BEFORE.search(text[:left]) and not AFTER.match(text[right:])
                        and any(spans(text[left:right], words, categories, threshold))):
                    found.add(box)
        for start, end in matches:
            for left, right, box in offsets:
                if left < end and right > start:
                    found.add(precise_box(box, text[left:right], max(0, start-left),
                                          min(end, right)-left, (characters or {}).get(box), image))
    if edits is not None and categories & {"india", "international"}:
        edits.update(rows, found)
    return sorted(found, key=tuple)


def censor(native, boxes, regions, padding):
    """Mask before preview scaling so OpenCV applies exactly the same transform."""
    output = native.copy()
    h, w = native.shape[:2]
    for box in boxes:
        if isinstance(box, Quad):
            points = np.rint(box.points).astype(np.int32)
            cv2.fillPoly(output, [points], (0, 0, 0, 255), lineType=cv2.LINE_8)
            if padding:
                cv2.polylines(output, [points], True, (0, 0, 0, 255), 2*padding, cv2.LINE_8)
            continue
        x, y, right, bottom = box
        output[max(0, y-padding):min(h, bottom+padding),
               max(0, x-padding):min(w, right+padding)] = (0, 0, 0, 255)
    for x, y, right, bottom in regions:
        output[int(y*h):math.ceil(bottom*h), int(x*w):math.ceil(right*w)] = (0, 0, 0, 255)
    return output
