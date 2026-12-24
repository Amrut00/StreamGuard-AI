# StreamGuard AI usage guide

Run commands from the repository root after [installation](../README.md). Use fictional content only. Both modes are experimental and unsafe for live broadcasting.

## Try privacy detection

Open one blank Notepad window. Use a large font and enter `demo@example.org`, `4111 1111 1111 1111` and an ordinary sentence on separate lines. Leave the window restored.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --device auto --delay 2 --ocr-hz 15 --confidence 0.5 --padding 6
```

Expect a black startup screen, then opaque polygons over detected values. Try slowly typing `E-mail ID: orchid@example.org`, rapidly entering `Mobile no: 9000000001`, deleting and scrolling. Compare the ordinary labels and partial values in both modes. The overlay separates direct detections on this frame from masks tracked from other frames and fixed regions. A frozen indicator means the last processed image is being held. Resizing clears old images and starts the delay again. Focus the preview and press Q or Esc to quit. Restart with a different window title to switch sources.

Copy [the fictional settings](../config/privacy.example.json) to `privacy.json` at the repository root. Keep private keywords out of command arguments and tracked files.

```powershell
if (-not (Test-Path privacy.json)) { Copy-Item config\privacy.example.json privacy.json }
```

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --config privacy.json --resolution 720p
.\.venv\Scripts\python.exe -m benchmarks.evaluate_ocr
```

Each region uses fractions of the captured width and height in left, top, right, bottom order. The example covers the upper-right quarter of the first 12% of the window. Fixed masks apply whenever the file is supplied, even with `--no-privacy`. The config is read once. Omit categories to enable all or remove entries to disable them. Padding uses native pixels around detected boxes. Confidence ranges from 0 to 1. Higher thresholds can miss more text.

The matcher joins nearby boxes on a line and handles common separators and some digit substitutions. International numbers should include + or 00. Cards require 13–19 digits and a valid Luhn checksum. PAN checks the letter/digit pattern only. A whole OCR box may contain both sensitive and ordinary words. Small, rotated, split or misread text can escape detection. Use fixed masks for known private areas.

### Context and editing

The username matcher accepts `User ID: demo_user123`, `Username = demo_user123` and first-person declarations such as `My username is demo_user123`. In conversational declarations plain alphabetic words remain ambiguous and are skipped. The `userid` category controls both forms. Phone cues can end in “number is”.

When the native long side reaches 1.5 times the detector limit, a nearby email cue can trigger one extra recognition batch of at most four isolated words. This uses the existing model and confidence setting. It looks for horizontal text separated by whitespace on a fairly uniform background. A complete email reading can restore missing characters and align the mask vertically to the measured line. Unconfirmed crops leave existing masks alone. Tiny, tilted or textured text can still be missed.

The phone matcher checks numeric OCR boxes against the nearest aligned label on the left or above. Try `Phone number` on one line and `2025550147` just below it, then repeat with `Order ID`. A phone field can qualify from the first recognized digit. A plus sign, parenthesis or help link alone does not qualify as a partial number. The separate first-stroke check beside an isolated label can still hide unrecognized marks.

The smaller text height sets the distance scale. The gap can be up to four heights to the left or 1.5 heights above, with left edges within 1.25 heights for stacked fields. Immediate row labels take priority. Competing identifiers and statistics suppress ambiguous domestic matches. Complete international patterns remain independent. Either phone category enables contextual fields, as the label alone does not identify a country. Disable both to turn off phone matching. Missing labels, unusual spacing, fragmented values and competing headings can still lead to incorrect decisions.

StreamGuard masks separate values even when OCR returns one box for a whole sentence. Each match has its own start and end character. A doubtful boundary expands to nearby reliable characters. Missing or inconsistent character positions can still require covering the whole box. Padding can cover adjacent punctuation or touch a label.

The new `userid` category covers explicitly labelled usernames such as `UserID: demo_user123` and `User ID = demo.user`. Add it to existing category lists or omit the list to enable all categories.

In Notepad, type `Hello. Phone: 9000000001. Mail: demo@example.org. UserID: demo_user123` on one line. Pause, extend the number, then edit and delete the email. Check both modes for three separate masks when all values are present and readable ordinary words after the buffer catches up.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --mode strict --device auto --delay 2
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --mode smooth --device auto --delay 2
```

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

Run the privacy replay with `--stress` for long pauses, phone extensions, fast motion, occlusion, a short email flash and HUD controls. Omit that option for the original scenarios. The profiler uses dense chat in both cases. Use `--device cpu` for CPU execution. See [benchmark history](../evaluation/BENCHMARKS.md) for metrics and limitations.

```powershell
.\.venv\Scripts\python.exe -m benchmarks.benchmark_privacy --mode strict --stress
.\.venv\Scripts\python.exe -m benchmarks.benchmark_privacy --mode smooth --stress
```

`tests/test_context.py` checks contextual scoring, edits, occlusion, scene boundaries and the limits of sampled detection.

`streamguard/geometry.py` keeps the four corners of each line and maps sensitive substrings back to the screen. `benchmarks/benchmark_privacy.py` generates and scores the replay. `tests/test_precision.py` covers angled masks, editing, scene changes, ordinary text and exact-crop caching.

```powershell
.\.venv\Scripts\python.exe -m benchmarks.benchmark_privacy --mode profile
.\.venv\Scripts\python.exe -m benchmarks.benchmark_privacy --mode strict
.\.venv\Scripts\python.exe -m benchmarks.benchmark_privacy --mode smooth
```

Compare modes with a synthetic 720p browser scene, scrolling text, moving phone number, cuts and three-frame flashes. The profiler compares detector limits, batch sizes and recognition caching.

```powershell
.\.venv\Scripts\python.exe -m benchmarks.video_benchmark --mode profile
.\.venv\Scripts\python.exe -m benchmarks.video_benchmark --mode strict
.\.venv\Scripts\python.exe -m benchmarks.video_benchmark --mode smooth
```

```powershell
.\.venv\Scripts\python.exe -m benchmarks.benchmark_ocr --device cpu
.\.venv\Scripts\python.exe -m benchmarks.benchmark_ocr --device cuda
.\.venv\Scripts\python.exe -m benchmarks.benchmark_ocr --device cuda --ocr-hz 15
```

`benchmarks/evaluate_ocr.py` checks fictional rows. `benchmarks/benchmark_ocr.py` runs six identical-input comparisons and a 12-second synthetic scrolling replay at 30 input FPS. It reports fresh rendered frames without a GUI, detected rows, uncovered pixels, timing and resource samples. GPU usage includes other applications. See [measurements and caveats](../evaluation/BENCHMARKS.md).

`streamguard/ocr.py` runs the worker, `streamguard/timeline.py` synchronizes snapshots and `streamguard/privacy.py` matches and masks text. The privacy and timeline tests exercise failure handling and delayed output.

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

See the [evaluation report](../evaluation/RESULTS.md) and [project history](../PROGRESS.md).
