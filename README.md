# StreamGuard AI

StreamGuard AI is a Python computer vision project that aims to detect and censor sensitive information and inappropriate visual content in real time during screen sharing and live streaming.

**Phase 2.4 — Experimental and unsafe for live broadcasting.** Use fictional data. OCR is opt-in. Strict is the default privacy mode. Smooth can expose short-lived text between scans. Neither mode guarantees detection. There is no recording, nudity detection or OBS integration.

## Local setup on Windows

Use 64-bit Windows with an interactive desktop and Python 3.13.2. From the repository root in PowerShell, use the existing virtual environment. On a fresh clone only, create it first with `python -m venv .venv`.

For an existing Phase 2 installation, remove the old wrapper and CPU-only package once before upgrading. Skip this command on a fresh install. The two ONNX Runtime packages share files.

```powershell
.\.venv\Scripts\python.exe -m pip uninstall -y rapidocr-onnxruntime onnxruntime
```

Install the single GPU-capable package with CPU support and the local cuDNN libraries. This is a large download. Leave system CUDA unchanged.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Try privacy detection

Open one blank Notepad window. Use a large font and enter `demo@example.org`, `4111 1111 1111 1111` and an ordinary sentence on separate lines. Leave the window restored.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --device auto --delay 2 --ocr-hz 15 --confidence 0.5 --padding 6
```

Expect a black startup screen, then opaque polygons over detected values. Try slowly typing `E-mail ID: orchid@example.org`, rapidly entering `Mobile no: 9000000001`, deleting and scrolling. Compare the ordinary labels and partial values in both modes. The overlay separates direct detections on this frame from masks tracked from other frames and fixed regions. A frozen indicator means the last processed image is being held. Resizing clears old images and starts the delay again. Focus the preview and press Q or Esc to quit. Restart with a different window title to switch sources.

To use keywords and permanent regions, save this example as `privacy.json` in the project root. Git ignores `privacy*.json` and `*.local.json`. Keep real keywords out of command arguments and tracked files.

```json
{
  "keywords": ["Project Orchid", "internal only"],
  "regions": [[0.75, 0.0, 1.0, 0.12]],
  "categories": ["email", "india", "international", "card", "pan", "keywords"]
}
```

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --config privacy.json --resolution 720p
.\.venv\Scripts\python.exe evaluate_ocr.py
```

Each region uses fractions of the captured width and height in left, top, right, bottom order. The example covers the upper-right quarter of the first 12% of the window. Fixed masks apply whenever the file is supplied, even with `--no-privacy`. The config is read once. Omit categories to enable all or remove entries to disable them. Padding uses native pixels around detected boxes. Confidence ranges from 0 to 1. Higher thresholds can miss more text.

The matcher joins nearby boxes on a line and handles common separators and some digit substitutions. International numbers should include + or 00. Cards require 13–19 digits and a valid Luhn checksum. PAN checks the letter/digit pattern only. A whole OCR box may contain both sensitive and ordinary words. Small, rotated, split or misread text can escape detection. Use fixed masks for known private areas.

### Context and editing

The context score is a small rule system. It estimates whether a candidate looks like a private value. It is separate from `--confidence`, which filters OCR recognition quality.

- A phone-like domestic number or plausible partial international number earns 4 points. A compatible field label earns 5 for a partial value. These are independent ways to qualify. A nearby value starting in another aligned box can add 1 point. A directly attached game statistic, price, percentage, timestamp label or audience unit subtracts 3.
- Use `--context-threshold 4` by default. The accepted range is 3–5. Increasing it can miss unlabelled numbers. Complete international patterns, validated cards, PAN patterns, email matches and configured phrases have separate rules. A negative word elsewhere on the screen cannot veto them.
- The matcher recognizes phrases such as `My phone no is`, `WhatsApp:`, `Mail ID:` and `My mail is`. When OCR sees only a clear label, a small check for visible strokes beside it can catch the first character. A field can stay protected through a long pause because the label remains visible. For standalone numeric edits, the worker compares temporary fingerprints of the current and previous digits at the same location, including variants with one digit removed. It clears history on detected cuts and source changes.
- Test with a single blank Notepad window. Slowly type `My mail is orchid@example.org` and pause before the @. Enter `WhatsApp: 9`, wait three seconds, finish `9000000001`, append a digit and backspace. Compare with `Score 9000000001` and `XP +15000`. Also test a quick pan, a brief occlusion and a hard cut on fictional footage.

### Strict and smooth playback

Use a single window containing fictional content. These examples keep the two-second minimum delay and select CUDA explicitly.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --mode strict --device cuda --ocr-hz 6 --delay 2
.\.venv\Scripts\python.exe preview.py --window "YouTube" --privacy --mode smooth --device cuda --ocr-hz 6 --fps 30 --delay 2
```

- **Strict** releases only inspected frames. It can look choppy when OCR is slow.
- **Smooth** delays native video independently of OCR. It first matches nearby image patches. When a large patch moves quickly, it searches farther at quarter scale, then verifies the result at native resolution. Both visible ends can confirm a partially hidden line. Fully contained duplicates are suppressed. A weak match can retain the last known shape. Detected cuts invalidate tracking. With no usable scan, output holds or skips frames. OCR failures block both modes.
- **Both modes** check later completed scans in the same buffered scene for matching leading characters. This can cover earlier partial entries even when an intermediate scan missed them. The program cannot retract a released frame. Text typed more slowly than the configured delay can still appear, particularly without a label.
- **Risk:** A new value can appear and disappear between samples. Motion beyond the search window, similar-looking text, undetected cuts, missed OCR and unlabelled partial entries can leak. Conservative masks can also cover unrelated text. The delay gives time for lookahead, with no guarantee of coverage. Use fixed regions for predictable fields.
- **Memory:** The queue reserves capacity for `ceil(delay × rate) + 4` frames. Rate is capture FPS for smooth, or the smaller of capture and scan limits for strict. Multiply by native width × height × 4 bytes. At two seconds and 30 FPS, smooth needs 64 slots, or 225 MiB at 720p, 506.25 MiB at 1080p and 2025 MiB at 4K. Preview resizing does not change queue memory. The default `--buffer-mib 1024` rejects oversized settings. Increase explicitly up to 4096 MiB if RAM permits. Model, cache, working frames and display memory are extra. Overload can drop frames without shortening the delay.

### How OCR works

- RapidOCR 3.6 runs bundled PP-OCRv4 mobile models locally. The detector uses `--ocr-side 1280` by default (640–3840). Lower limits can miss small text. Recognition uses native crops, batches of six and a process-local cache of up to 256 recent exact matches with an 8 MiB pixel budget. Angle classification stays off. No OCR text or images are written to disk.
- The program preserves the four corners of each detected line. It maps character positions into a straightened view of the line, finds the sensitive part and maps its corners back. If alignment is unreliable, the entire detected polygon may be covered. Padding is measured in native pixels.
- Explicit labels such as `Phone:` and `Card:` can trigger masking while typing, even before a value is complete or passes Luhn. Unlabelled fragments, low-confidence OCR, incorrect character boundaries and missed text remain exposure risks. Use fixed regions where disclosure is unacceptable.
- `--device auto` prefers CUDA and falls back to CPU during initialization. `--device cuda` requires both sessions on CUDA. `--device cpu` forces CPU. The overlay identifies the provider. The tested Windows system has CUDA 12.8 and cuDNN 9 in the virtual environment. Runtime failure clears playback and blocks output. Restart after fixing the problem.
- Set `--delay` from 0 to 30 seconds and `--ocr-hz` from 0.1 to 30 (default 3). A static source needs no extra scans. A shorter delay reduces available lookahead. Consecutive identical rendered pixels and overlay-only changes receive no FPS credit.
- Preview FPS counts fresh releases. Delay measures capture callback to preview preparation, excluding physical display. OCR time includes conversion, detection, recognition and matching. OCR scans/s counts completions. Frame processing time excludes asynchronous inference. No personal text or screen images are written to disk.

### Test local inference and replay

Run the Phase 2.4 replay with `--stress` for long pauses, phone extensions, fast motion, occlusion, a short email flash and HUD controls. Omit that option for the original Phase 2.3 scenarios. The profiler uses dense chat in both cases. Use `--device cpu` for CPU execution. See [the progress log](PROGRESS.md) for metrics and limitations.

```powershell
.\.venv\Scripts\python.exe benchmark_privacy.py --mode strict --stress
.\.venv\Scripts\python.exe benchmark_privacy.py --mode smooth --stress
```

`tests/test_context.py` checks contextual scoring, edits, occlusion, scene boundaries and the limits of sampled detection.

`geometry.py` keeps the four corners of each line and maps sensitive substrings back to the screen. `benchmark_privacy.py` generates and scores the replay. `tests/test_precision.py` covers angled masks, editing, scene changes, ordinary text and exact-crop caching.

```powershell
.\.venv\Scripts\python.exe benchmark_privacy.py --mode profile
.\.venv\Scripts\python.exe benchmark_privacy.py --mode strict
.\.venv\Scripts\python.exe benchmark_privacy.py --mode smooth
```

Compare modes with a synthetic 720p browser scene, scrolling text, moving phone number, cuts and three-frame flashes. The profiler compares detector limits, batch sizes and recognition caching.

```powershell
.\.venv\Scripts\python.exe video_benchmark.py --mode profile
.\.venv\Scripts\python.exe video_benchmark.py --mode strict
.\.venv\Scripts\python.exe video_benchmark.py --mode smooth
```

```powershell
.\.venv\Scripts\python.exe benchmark_ocr.py --device cpu
.\.venv\Scripts\python.exe benchmark_ocr.py --device cuda
.\.venv\Scripts\python.exe benchmark_ocr.py --device cuda --ocr-hz 15
```

`evaluate_ocr.py` checks fictional rows. `benchmark_ocr.py` runs six identical-input comparisons and a 12-second synthetic scrolling replay at 30 input FPS. It reports fresh rendered frames without a GUI, detected rows, uncovered pixels, timing and resource samples. GPU usage includes other applications. See [measurements and caveats](PROGRESS.md).

`ocr.py` runs the worker, `timeline.py` synchronizes snapshots and `privacy.py` matches and masks text. The privacy and timeline tests exercise failure handling and delayed output.

## Try the original preview without OCR

Open one blank Notepad window and leave it restored. Run this command in PowerShell.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad"
```

Replace `Notepad` with a unique, non-sensitive part of a visible window title if needed. Matching ignores case. Shell history may retain the argument. Zero or multiple matches stop capture. The selected window stays selected after title changes.

1. Type harmless text into the source and resize it. The default preview uses native pixels and a 30 FPS limit.
2. Focus the preview and press **Q** or **Esc**. Run again and close the source to check automatic shutdown.
3. Try a nonexistent title. Expect an error without a fallback to desktop capture.

## Compare preview modes

Play the same moving clip in one Chrome window at a fixed size. Use a unique title fragment if multiple windows match. Run each command separately.

```powershell
.\.venv\Scripts\python.exe preview.py --window "YouTube" --resolution native --fps 60 --benchmark 30
.\.venv\Scripts\python.exe preview.py --window "YouTube" --resolution 1080p --fps 60 --benchmark 30
.\.venv\Scripts\python.exe preview.py --window "YouTube" --resolution 720p --fps 60 --benchmark 30
```

Use `--fps 30` to compare limits. Omit `--benchmark` for continuous preview. Benchmarks run for 1–600 seconds from the first frame, then print averages and exit. Quitting early cancels the report.

Capture keeps the most recent original BGRA pixels in memory. Only the separate preview receives overlays. Native mode skips resizing and can extend beyond the desktop. Fixed modes center the image on 1920×1080 or 1280×720 canvases, shrinking once with area interpolation when needed. Smaller images keep their original size with black padding. Downscaling can still reduce text detail.

- Capture FPS counts accepted native updates after rate limiting and exact consecutive pixel duplicate rejection. Static windows may show zero. Short intervals can vary around the limit.
- Preview FPS counts fresh frames sent to OpenCV. A slower preview skips superseded frames. Overlay redraws never increment either counter.
- Processing milliseconds cover duplicate checking and copying for the displayed frame plus preview preparation. They exclude OS capture, waiting, overlay and display. P95 is the time at or below which 95% of measured samples fall.

Capturing one window keeps the preview out of ordinary overlapping windows. A source that already mirrors the desktop can still recurse. Minimized or protected apps may freeze or appear black. Restore the app or choose another window. If no first frame arrives within five seconds of starting capture, the preview exits.

See [project plan](PROJECT_PLAN.md) and [progress](PROGRESS.md).
