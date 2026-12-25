# How StreamGuard AI evolved

## From a window preview to text redaction

The first prototype captured one Windows application and displayed it with OpenCV. Scaling every window to 720p blurred small text, so the capture pipeline now keeps the original pixels and resizes only the preview when requested.

RapidOCR added local text recognition. Rules identify sensitive values such as phone numbers, email addresses and card numbers. The renderer covers those values with opaque polygons. Character coordinates help preserve adjacent labels, even when a line contains several sensitive fields.

## Balancing privacy and playback

Running OCR on every frame slowed the preview. Strict mode displays only inspected frames. Smooth mode samples frames for OCR and tracks masks between them. A bounded delay buffer lets later detections protect earlier frames that are still waiting for display.

Testing exposed two weaknesses. A briefly visible value can disappear between scans, and a moving mask can drift away from its text. In the [synthetic video trials](https://github.com/Amrut00/StreamGuard-AI/blob/f733555b424aaf0eea974fac7e65baad2577936e/evaluation/TEMPORAL.md), Smooth mode exposed all three single-frame flashes. Strict mode omitted two of them.

## Learning from missed detections

On WebPII, OCR read hundreds of phone numbers correctly while the rules missed the labels above their fields. Spatial matching recovered 303 of 308 previously uncovered phone values in the first revision. Later changes improved closely spaced email lines and support for explicit username declarations.

These examples informed development. The [independent ScreenLeak sample](https://github.com/Amrut00/StreamGuard-AI/blob/f733555b424aaf0eea974fac7e65baad2577936e/evaluation/SCREENLEAK.md) provided a separate check. StreamGuard matched 25 of 28 annotated targets at an overlap threshold of 0.50. Two values received no masking at all.

## Reducing scan time

Calculating character coordinates only when needed and reusing recognition indices reduced mean CUDA scan time from 487 to 406 ms on the same 1,646 WebPII screenshots. All output polygons were unchanged. In [synthetic 720p playback tests](https://github.com/Amrut00/StreamGuard-AI/blob/f733555b424aaf0eea974fac7e65baad2577936e/evaluation/PERFORMANCE.md), Smooth mode reached 30 unique frames per second during continuous motion and 17.33 on dense scrolling pages.

The [evaluation report](https://github.com/Amrut00/StreamGuard-AI/blob/f733555b424aaf0eea974fac7e65baad2577936e/evaluation/RESULTS.md) from the evaluation revision includes detailed results, limitations and reproduction steps.

