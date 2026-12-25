# StreamGuard AI · Development history

StreamGuard started with a simple question. Could a Windows preview hide a phone number as someone typed it, while keeping the surrounding text readable? The project grew from a window capture prototype into a local OCR pipeline with two playback modes.

[Run the app](README.md) · [Usage guide](USAGE.md) · [Full evaluation report](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/RESULTS.md)

| Milestone | Engineering question |
| --- | --- |
| [0 · Setup](#phase-0) | How can the project run in an isolated Windows environment? |
| [1 · Capture](#phase-1) | How can small text stay sharp? |
| [2 · Redaction](#phase-2) | How can masks follow sensitive text as it changes? |
| [3 · Organization](#phase-3) | How can capture, recognition and playback be tested separately? |
| [4 · Evaluation](#phase-4) | How well does the system work, and where does it fail? |

The measurements below belong to the versions and workloads shown. Expand a section for the original test conditions and trade-offs. Links to retired scripts and reports point to the archived evaluation revision.

## Phase 0

**Windows setup.** Initialized Git and GitHub, created a Python 3.13.2 virtual environment and excluded local settings, captures, datasets and model weights from version control.

## Phase 1

**Window capture and preview.** Windows Graphics Capture supplied frames from a selected window. NumPy exposed the pixels to OpenCV for display. The initial 720p resize blurred small text, so the pipeline kept a native frame for OCR and resized only the preview. Separate capture and preview counters made it easier to identify skipped updates.

Early manual tests showed 2–22 FPS and 3–5 ms in Notepad, about 22.8 FPS and 4.72 ms on YouTube, with blurry text and video. The old counter measured preview only. After the change, YouTube ran at about 30 FPS with 1.93 ms of processing per frame. Notepad ranged from 0 to 40 FPS as typing started and stopped. Native resolution resolved the visible blur. Fullscreen capture was unverified.

<details>
<summary>Capture timing, Windows smoke tests and limitations</summary>

- Keep the newest native BGRA frame independent of preview scaling and overlays. Replace pending frames instead of queueing. Only timed runs collect latency samples, for at most 600 seconds.
- Replaced the drifting 30 FPS deadline and fixed 15 ms UI wait with scheduled 30/60 FPS sampling, event wakeups and nonblocking key polling. Reject identical consecutive frames. Use area downsampling once and skip enlargement.
- Python 3.13.2 Windows wheels installed in .venv. Imports and pip check passed.
- Twelve unit tests cover padding, scaling, native ownership, invalid inputs, duplicates, timing jitter, latest-frame replacement, statistics, empty titles and simulated quit keys.
- Live Windows smoke tests verified changing synthetic pixels, source closure, simulated Q and rejection of a missing title. No frames saved.

Windows smoke benchmarks used a changing solid-color OpenCV window (1400×800 client image), four seconds per run. These short runs exercise the pipeline. They cannot establish improvements for Chrome or Notepad. The 1080p canvas included padding.

| Preview | Limit | Capture FPS | Preview FPS | Mean ms | P95 ms |
|---|---:|---:|---:|---:|---:|
| Native | 60 | 58.28 | 58.03 | 3.96 | 4.30 |
| 1080p | 60 | 59.23 | 58.98 | 5.87 | 6.45 |
| 720p | 30 | 30.17 | 29.92 | 5.53 | 6.28 |

- Static sources may report zero FPS. Minimized or protected windows may freeze or turn black. A desktop mirror inside the source can recurse.

- At that point, outstanding checks included live resizing with OCR, fullscreen, games, small fonts, PAN and Indian phone recognition on synthetic images, and sustained CPU throughput. Pattern tests alone do not measure OCR accuracy.

</details>

## Phase 2

**Local OCR and sensitive text detection.** A background worker read the latest frame. Pattern matching identified emails, Indian and international phone numbers, payment cards with a valid Luhn checksum, Indian PANs and configured keywords. The renderer applied opaque masks and fixed privacy regions before resizing.

On an 860×400 test image, CPU scans averaged **620.6 ms**. The worker could not reach the initial three scans per second. Reusing a previous result on a newer frame also let newly typed characters appear before the next scan.

<details>
<summary>Dependency choices, initial OCR results and 26 regression tests</summary>

- Python 3.13.2, NumPy 2.5.5 and GUI OpenCV 5.1.0.95 were preserved. The full PaddleOCR dry run proposed OpenCV contrib 4.10 and the newer RapidOCR package proposed headless OpenCV. RapidOCR ONNX Runtime 1.2.3 with CPU ONNX Runtime 1.32.0 passed pip check and real inference. Bundled multilingual PP-OCRv3 weights support English without separate downloads.
- A single background worker takes the latest frame, retains static masks, invalidates results on resize and blocks output on errors or stale scans. Matching includes email, Indian and international phones, Luhn-validated cards, PAN and custom phrases. Native masks and normalized fixed regions are applied before scaling.
- All 26 automated tests passed, including 12 Phase 1 regressions. A live seven-second Windows test on a static synthetic source showed startup blocking followed by three detected boxes with no custom keyword configured. No second capture was required.
- On an 860×400 fictional fixture, three local CPU calls averaged 620.6 ms in the second evaluation (653.7 ms in the first). The final scan matched the email, international number, test card and configured phrase, leaving the ordinary row clear. This is a smoke test. It does not establish general accuracy. The three scans/s target was not achieved.

- A second live 720p test with a temporary keyword and permanent region verified four detected boxes and black pixels inside the fixed region with white pixels outside. Windows scaled the 860×400 fixture to a 1077×540 captured window including chrome. Use the reported source size and preview padding when checking coordinates.

</details>

### Phase 2.1 · GPU inference and delayed playback

Manual testing showed 1000–1300 ms OCR, roughly one scan per second, whole-line masks, repeated blackouts and about two seconds of exposed typing. Previously the preview reused the last boxes on newer pixels. The timeout was measured from the start of the previous scan. Two slow consecutive scans could cross that deadline and trigger a blackout.

At this stage the preview released only inspected snapshots with their own timestamps and masks. It held the last processed output when behind. Errors block playback. Resize and source changes invalidate pending results. Delay defaults to two seconds. The initial queue limits were 90 snapshots and 256 MiB of pixels with room for at least one image. Newer unscanned inputs overwrite the pending slot.

On the small CUDA replay, the worker completed **13.03 scans/s** at a 15 Hz target. It released 129 inspected frames with no exposed test pixels. A later YouTube trial showed why the small fixture alone was insufficient.

<details>
<summary>CUDA verification, CPU comparison and delayed playback measurements</summary>

Verified on Windows, Python 3.13.2, RTX 3060 Laptop 6 GB, driver 580.88, toolkit 12.8 and virtual-environment cuDNN 9.10.2.21. RapidOCR 3.6 and ONNX Runtime GPU 1.24.4 replace the CPU-only pair. CPU remains selectable. ONNX profiling on a synthetic image counted 328 CUDA provider events for detection and 344 for recognition. The live CUDA preview also passed startup, fixed mask and custom keyword checks.

Six calls including first inference on an 860×400 synthetic image alternating between two vertical positions. Model construction excluded. Stage times are mean milliseconds. Other includes crop preparation, coordinate decoding, matching and remaining wrapper overhead.

| Runtime | Mean | P95 | Warm mean | Input conversion | Detection | Recognition | Other |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous CPU v3 | 616.19 | 954.01 | — | — | — | — | — |
| CPU v4 | 311.63 | 616.12 | 249.12 | 1.11 | 77.21 | 226.11 | 7.19 |
| CUDA v4 | 130.53 | 357.59 | 65.86 | 1.01 | 81.34 | 41.94 | 6.24 |

The old timer excluded conversion and matching. Both new providers scored 30/30 row decisions (four sensitive rows and one ordinary row repeated six times). The previous version returned four matching boxes on each input. A separate GPU check preserved the body of each Email, Contact and Card label while hiding the values. Padding can cover punctuation. These small synthetic checks do not estimate real-world accuracy.

12-second replay of 360 synthetic inputs with a moving test pixel and a 32-pixel vertical shift every half second. Fresh preview FPS includes startup and delay, excluding held images. Delays run from synthetic submission to rendered array, excluding OS capture and display. CPU is process use normalized across 20 logical CPUs. GPU readings are device-wide samples every 500 ms, including other applications.

| Runtime / target Hz | Scans/s | Preview FPS | Mean delay s | Exposed probes / shown | Black transitions after startup | CPU % | GPU % | Peak GPU MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Previous CPU / 3 | 1.92 | 26.44 | 0.002 | 148/317 | 0 | 95.9 | — | — |
| CPU / 3 | 2.76 | 2.34 | 2.013 | 0/28 | 0 | 32.88 | 4.1 | 1065 |
| CUDA / 3 | 2.92 | 2.42 | 2.014 | 0/29 | 0 | 2.94 | 15.9 | 1423 |
| CUDA / 15 | 13.03 | 10.78 | 2.013 | 0/129 | 0 | 6.10 | 31.0 | 1479 |

The previous version showed newer, uninspected frames. The same horizontal probes found gaps on 148 releases. The new runs additionally checked all sensitive glyph pixels with zero uncovered releases. The original blackout did not reproduce on this smaller fixture. Delayed and failed scans are covered by automated tests. 32 tests passed including Phase 1 regressions.

An isolated 1100×75 line took about 28 ms in two warm CUDA trials. Cropping at changed pixels can split text or lose context after scrolling. Full-frame scans remain enabled, with exact duplicate suppression. The targets of 30 fresh FPS and sub-200 ms P95 were still unmet on that replay. Short unlabelled fragments and OCR mistakes can still escape.

</details>

### Phase 2.2 · Strict and Smooth playback

Larger windows made the cost of inspecting every displayed frame clear.

- YouTube captured around 30 FPS and displayed 1–3 FPS with CUDA OCR at 350–626 ms and about two seconds of delay. Phone masking worked. No black flicker was seen in the sample.
- Notepad OCR took 194–197 ms. Completed emails and phones were censored. Some partially typed emails appeared.

The strict release rate is limited by completed OCR. Smooth queues native frames, tracks masks forward and backward within the same scene and rejects stale references. Exact matches need no motion search. Uncertain motion expands the mask. Scans from after a scene change cannot cross a detected cut. Short flashes can entirely evade sampling.

The first 720p replay reached **30 unique FPS in Smooth** and **5.9 in Strict**. Smooth exposed six of the twelve displayed flash frames. Strict displayed only two flash frames, both protected.

<details>
<summary>Matched 720p replay and live Windows checks</summary>

`video_benchmark.py` supplied 300 distinct 1280×720 frames over ten seconds with a two-second drain. Each mode ran separately on CUDA, 6 Hz target, 1280 detector limit, six pixels of padding and two seconds minimum delay. The producer started after model initialization, including first inference. The scene combined moving shapes, static browser controls, small and scrolling emails, a moving number, two cuts and four three-frame email flashes.

| Metric | Strict | Smooth |
|---|---:|---:|
| Synthetic input FPS | 30 | 30 |
| Unique rendered FPS over playback | 5.9 | 30.0 |
| Completed scans per input second | 5.9 | 4.9 |
| Mean / P95 scan ms | 115.8 / 143.9 | 204.5 / 250.4 |
| Mean submission to rendered output | 2.003 s | 2.015 s |
| Mean / P95 queue poll including tracking ms | 0.012 / 0.037 | 1.22 / 8.11 |
| Process CPU / peak sampled working set | 4.52% / 1080 MiB | 9.64% / 1255 MiB |
| Device GPU utilization / peak memory | 28.0% / 1466 MiB | 12.2% / 1558 MiB |
| Releases with uncovered sensitive ink | 0/59 (0%) | 6/300 (2%) |
| Releases with any ordinary glyph masked | 0/59 (0%) | 0/300 (0%) |
| Flash frames exposed / shown | 0/2 | 6/12 |

Every input included sensitive text. Rates use unique rendered frames, so strict's dropped inputs are excluded. Incorrect masking tests ordinary text, excluding extra coverage of empty background. Adjacent identical outputs before overlays receive no credit. CPU includes synthetic generation and checking. GPU samples are device-wide. Timing varies with scheduling and load. Other smooth trials masked ordinary glyphs on some frames. These results do not establish general privacy accuracy.

Separate live Windows tests used a generated 60 Hz target window. Each nine-second run included startup and delay. Strict measured 28.79 capture and 3.88 preview FPS. Smooth measured 28.63 capture and 21.97 preview FPS. Thirty unique FPS was achieved only in the headless replay.

</details>

<details>
<summary>Recognition cache, batch sizes and tracking experiments</summary>

Ten warm synthetic frames per setting. Mean stage times in milliseconds. Conversion is BGRA to BGR. Detection and recognition include their own internal preprocessing, transfers and decoding.

| Detector limit / batch | Cache | Conversion | Detection | Recognition | Other | Total | P95 |
|---|---|---:|---:|---:|---:|---:|---:|
| 1280 / 6 | off | 0.48 | 48.51 | 73.20 | 11.12 | 133.31 | 142.22 |
| 960 / 6 | off | 0.52 | 29.19 | 73.13 | 10.91 | 113.75 | 120.81 |
| 1280 / 12 | off | 0.49 | 51.24 | 306.76 | 11.29 | 369.78 | 978.60 |
| 1280 / 6 | on | 0.46 | 49.26 | 45.16 | 10.74 | 105.62 | 137.44 |

- Each detected the small header email on 10/10 trials. Retained 1280 by default for small text. The detector alone uses the chosen limit. The angle classifier remains off. Keep six-crop batches and cache exact native recognition crops from the last scan with an 8 MiB key budget.
- A separate six-repeat ONNX tensor copy probe on matching shapes measured approximately 4.53 ms host to GPU and 4.79 ms back per scene, including allocation. These are isolated estimates and are not added to stage latency.
- A bounding rectangle around changes five frames apart averaged 58.8% of frame area and cost 1.69 ms. It could exclude static private fields and cut words. Retained full-scene detection. Local tracking uses full-resolution templates because half-scale sampling lost thin strokes during odd-pixel motion.
- `tracking.py` handles sampled playback, scene boundaries and local search. `recognition.py` caches recognition results. `video_benchmark.py` runs synthetic comparisons. `tests/test_smooth.py` covers timing, motion, scene cuts, cache invalidation, duplicate counting, partial text and memory limits. All 41 automated tests passed.

</details>

### Phase 2.3 · Polygon masks and typing protection

Manual testing showed smooth YouTube playback, oversized masks on tilted screens and dense text, unintended censorship and partial Notepad entries showing through. YouTube strict mode sometimes dropped to 1–2 FPS with OCR above 600 ms. These are manual Phase 2.2 observations. The tests below use generated data.

The previous pipeline discarded the four corners of each line, masked full search areas after failed matches and stopped looking ahead at the first inspected frame. The updated pipeline preserves the corners, projects reliable character boundaries along the line, and fills each polygon individually. Uncertain character positions can still produce a whole-line mask. Tracking uses original detections as references and checks for a matching prefix across later scans before release. Strong form labels allow masking to start before the complete pattern is recognizable. A matching prefix is evidence, not proof of identity.

On the matched replay, Smooth went from 40 exposed releases out of 359 sensitive releases to zero out of 359. The separate flash test still exposed six frames.

<details>
<summary>Matched rotation, perspective, typing and scrolling trials</summary>

The same `benchmark_privacy.py` ran against the previous local implementation before editing the pipeline and again after the changes. Each row is one run on the RTX 3060 Laptop GPU. Each mode received the same 360 generated 1280×720 frames at 30 FPS over 12 seconds, with 6 Hz OCR target, two seconds of delay, 1280 detector limit and six pixels of padding. Tests included slow email typing, rapid phone entry and deletion, moving text at +14° and −21°, a perspective transformation, hard scene cuts and dense scrolling chat with ordinary subtitles, scores, prices, dates and times.

| Version and mode | Unique FPS | Mean / P95 OCR ms | Exposed / sensitive | Partial exposures | Ordinary text hit / released | Excess screen area | Delay s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2.2 strict | 5.67 | 135.4 / 204.0 | 8/67 (11.94%) | 8/22 | 24/68 (35.29%) | 3.13% | 2.004 |
| 2.3 strict | 5.75 | 120.0 / 223.7 | 0/69 | 0/23 | 0/69 | 1.10% | 2.004 |
| 2.2 smooth | 30.00 | 138.0 / 238.8 | 40/359 (11.14%) | 40/119 | 122/360 (33.89%) | 3.77% | 2.009 |
| 2.3 smooth | 30.00 | 125.3 / 250.8 | 0/359 | 0/119 | 8/360 (2.22%) | 1.16% | 2.008 |

| Version and mode | Process CPU | Peak sampled RAM MiB | Device GPU | Peak sampled VRAM MiB | P95 queue poll ms |
|---|---:|---:|---:|---:|---:|
| 2.2 strict | 6.65% | 1083 | 15.3% | 1490 | 0.042 |
| 2.3 strict | 5.93% | 1091 | 26.5% | 1491 | 0.049 |
| 2.2 smooth | 7.85% | 1253 | 20.4% | 1486 | 1.656 |
| 2.3 smooth | 8.87% | 1261 | 15.7% | 1490 | 2.369 |

FPS counts consecutive distinct rendered images before overlays per second of input, allowing the queue to drain. The benchmark excludes model construction, physical display and Windows capture. Delay measures synthetic submission through rendering. An exposure means at least one marked sensitive pixel was visible. A false positive means at least one marked public pixel was covered, including a clipped label. Excess area is the mean percentage of screen pixels masked outside the transformed value bounds, including intentional padding. The typing segment contains both fields, so a frame counts as partial if either value is incomplete. Strict samples different subsets according to completion timing. Unreleased frames are excluded. CPU includes generation and evaluation. GPU and VRAM include other apps. All eight smooth false positives occurred in the tilted-screen segment.

Mean scan time improved, but P95 latency increased in both modes. Strict throughput changed by only one release and remains limited by OCR. Smooth CPU use and queue work increased. In the separate earlier video workload rerun, smooth exposed 6 of 12 briefly flashed email frames (6/300 releases). Strict exposed 0/59 releases and displayed only two flash frames. No claim of zero leakage applies outside the matched run. Unlabelled prefixes, edits longer than the delay, wrong matches and abrupt motion remain risks.

</details>

<details>
<summary>Dense chat profiling and 48 regression tests</summary>

Twelve warm samples per version. Mean times in milliseconds.

| Version | Input conversion | Detection | Recognition | Remaining work | Total | Exact crop hits/scan |
|---|---:|---:|---:|---:|---:|---:|
| 2.2 | 0.51 | 52.34 | 121.18 | 23.89 | 197.92 | 8.58 |
| 2.3 | 0.47 | 52.76 | 93.84 | 24.41 | 171.48 | 16.50 |

Recognition remained the largest stage. Batches of 2, 3 and 4 did not improve on 6 in the comparison. The cache now reuses recent pixel-identical crops and removes duplicates within each batch. Its limits are 256 entries and 8 MiB of pixel keys. Full-scene detection remains active to retain context. No new dependencies.

All 48 automated tests passed. CPU and CUDA synthetic label checks preserved the label bodies and covered the three values. The separate three-call CUDA smoke check varied from 157.1 ms mean to 554.4 ms mean on a later run. The cause was not isolated.

</details>

### Phase 2.4 · Context, editing and motion

Manual tests showed roughly 30 FPS in smooth mode and 2–3 FPS in strict mode on YouTube, with some OCR calls above 500 ms. Other observations included drift on a fast or occluded phone, exposed email usernames and initial digits, and a lost mask after appending an eleventh digit. These are pre-change manual observations. No real YouTube or Notepad content was used in the following measurements.

The CLI context threshold controls points for ambiguous patterns and local evidence. Nearby field labels, aligned value boxes and directly attached HUD or currency units affect decisions. Complete high-confidence patterns have independent checks. Previous-scan numeric fingerprints support edits without writing recognized strings to disk.

A harder stress test added long pauses, rapid movement and occlusion. Smooth exposure fell from **37.2% to 5.3%** of releases. Throughput fell from 30 to 28.08 unique FPS. This workload also explains why the Phase 2.3 baseline here differs from the previous table.

<details>
<summary>Stress replay, resource use and remaining leaks</summary>

The same `benchmark_privacy.py --stress` workload ran against the local 2.3 pipeline before modification and the final 2.4 pipeline. Each mode received 360 generated 1280×720 inputs at 30 FPS, a 6 Hz scan target, CUDA, a two-second minimum delay, six pixels of padding and a 1280 detector limit. Three four-second segments tested editing with long pauses and extensions, moving rotated and distorted screens with brief occlusion, and scrolling chat with game counters, currency, timestamps and a three-frame email flash. The replay starts after initialization, includes first inference and allows 2.25 seconds for delayed playback after input ends.

| Version / mode | Unique FPS | Mean / P95 scan ms | Exposed releases | Public text hit | Excess area | Mean delay s |
|---|---:|---:|---:|---:|---:|---:|
| 2.3 strict | 5.75 | 124.7 / 214.1 | 22/69 (31.9%) | 23/69 (33.3%) | 1.39% | 2.004 |
| 2.4 strict | 4.92 | 181.2 / 343.0 | 1/59 (1.7%) | 0/59 (0%) | 1.33% | 2.006 |
| 2.3 smooth | 30.00 | 128.1 / 235.8 | 134/360 (37.2%) | 143/360 (39.7%) | 1.56% | 2.008 |
| 2.4 smooth | 28.08 | 200.5 / 425.6 | 18/337 (5.3%) | 28/337 (8.3%) | 1.40% | 2.139 |

| Version / mode | Process CPU | Peak sampled RAM MiB | Device GPU | Peak sampled VRAM MiB | P95 poll ms |
|---|---:|---:|---:|---:|---:|
| 2.3 strict | 5.46% | 1089 | 23.3% | 1480 | 0.046 |
| 2.4 strict | 6.96% | 1090 | 17.3% | 1422 | 0.037 |
| 2.3 smooth | 7.77% | 1261 | 17.5% | 1480 | 2.151 |
| 2.4 smooth | 11.60% | 1268 | 21.7% | 1413 | 10.339 |

Unique FPS is distinct rendered releases divided by 12 seconds of input. The replay excludes physical capture and display. Exposure means any marked sensitive pixel was visible. A public hit means any ordinary glyph was masked. Excess area is the average percentage of screen pixels masked outside the intended value bounds, including padding. Counts exclude skipped frames. Strict and smooth release different subsets, and 2.4 smooth did not release 23 input frames. CPU includes replay and scoring. GPU samples are device-wide. Single runs vary with load and scan timing.

Partial-value exposures fell from 5/22 to 0/21 strict and 38/120 to 7/120 smooth. The remaining strict exposure and 11 other smooth exposures occurred during motion. All 28 smooth public hits occurred in that motion segment. The last segment combined several values, so these totals cannot establish detection of every flash. Sampled OCR can still miss brief content.

</details>

<details>
<summary>Optical flow comparison, profiling and 55 regression tests</summary>

- A probe of 60 synthetic translations compared forward/backward optical flow with quarter-scale template matching. Optical flow follows distinctive points across images. It found 48 shifts within six pixels at 5.18 ms per attempt versus 44 at 1.04 ms for the coarse search. The fallback uses a wide coarse search plus native verification, including separate end checks for partial occlusion. This probe compared candidate locations before refinement. Tracking can still drift or cover unrelated pixels.
- Dense chat profiling used 12 warm scans. Mean input conversion, detection, recognition and remaining work changed from 0.49 / 53.48 / 90.23 / 23.35 ms to 0.61 / 72.66 / 145.57 / 67.86 ms. Total rose from 167.55 to 286.70 ms. Recognition remained the largest stage. Exact crop reuse averaged 16.5 hits in both versions. Removed a redundant copy of recognition metadata and retained six-crop batches. No measured throughput improvement. Extra adaptive scans were deferred because dense scans already exceeded the 167 ms target interval and a tracking failure discovered at release is too late for that frame.
- All 55 automated tests passed, including the new synthetic cases in `tests/test_context.py`. CUDA ran both replay modes and the CPU label check passed.

</details>

### Phase 2.4.1 · Multiple values on one line

Synthetic edits reproduced the whole-line bug. A weak character at just one match boundary returned the full OCR polygon. That polygon covered the other masks, and lookahead could copy it into earlier frames. The matcher could also read the next label as another part of an email domain. The fix separates field boundaries, recognizes explicitly labelled UserIDs, retains local match offsets on retries and expands doubtful cuts outward. Tracking still receives conservative masks when character alignment fails.

Matched local CUDA replay against `28fde8d` used 36 fictional lines (Consolas and Segoe UI, 18/24/28 px, including +6° and −5°) and 11 editing states at 6 scans/s. Smooth also included 11 intervening uninspected frames with a caret change. Both timelines used a simulated two-second delay and six pixels of padding. This measures the masks on synthetic images, not live Notepad playback.

| Mode | Frames with any exposed sensitive ink | Ordinary ink preserved | Mean excess masked pixels/frame |
| --- | --- | --- | --- |
| Strict | 30/47 → 1/47 | 61.9% → 96.5% | 16,761 → 10,014 |
| Smooth | 37/58 → 1/58 | 50.5% → 95.0% | 19,476 → 10,137 |

Ink was measured with binary font masks. Excess counts black pixels outside sensitive ink expanded six pixels in each direction. Baseline exposure includes the previously unsupported UserID. In the remaining miss OCR returned only the UserID box for a long 18 px Segoe UI line. It omitted the phone and email. Close punctuation can still be covered and sampling can miss edits.

Mean/P95 scan time over 108 warmed 1800×280 scans was 21.85/24.40 ms before and 20.89/22.80 ms after. This short run shows no obvious scan slowdown and does not establish a live FPS gain. All 58 unit tests passed. The new [multi-value test suite](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/tests/test_multivalue.py) checks value boundaries, tilted and proportional glyphs, uncertain edges and buffered edits using fictional inputs.

## Phase 3

**Package organization.** The application moved into `streamguard/`. The root `preview.py` remained the entry point. Capture, OCR, privacy rules, geometry and playback became easier to inspect independently. All 58 tests passed before and after the move.

<details>
<summary>Package layout and compatibility checks at this revision</summary>

- Moved application modules into `streamguard/` and synthetic workloads into `benchmarks/`. Each package has an `__init__.py` to identify it to Python. At this stage, five root launchers preserved the original PowerShell commands. Tests import the application package directly.
- Shared Windows memory and GPU sampling was consolidated in `benchmarks/resources.py`. Named existing constants, clarified timing and coordinate calculations, and added type hints. Detection rules, thresholds, playback and redaction behavior were kept intact.
- Moved the fictional JSON example to `config/privacy.example.json` and detailed instructions to [the usage guide](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/docs/USAGE.md). Expanded ignore rules for local data, credentials and generated files. Retained the six direct dependency versions.
- All 58 tests passed before and after. The four argument parsers produced identical help output. Verified package imports, private settings loading with the public fixture, both mocked preview launch paths, pip dependency consistency, and actual CPU and CUDA inference. No new installation or live window test was performed.
- All four synthetic launchers completed. The CPU OCR check reported 30/30 row decisions. The CUDA Strict privacy replay exposed marked ink on 1/54 releases. The separate CUDA Smooth video replay exposed ink on 6/233 releases. These were execution checks on different workloads, not a comparison or formal evaluation.

</details>

## Phase 4

**Evaluation and optimization.** WebPII supplied labelled screenshots for diagnosing the detector. A separate ScreenLeak sample checked the frozen pipeline. Synthetic video then tested what a viewer could see between OCR scans.

### Phase 4.1 · First WebPII sample

- [WebPII preparation and attribution](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/README.md) documents the pinned test split, separate evaluation dependencies and reproduction commands. Both test shards passed checksum verification. No train data or model weights were downloaded.
- Seed 42 selected 500 rows with 483 distinct images. The subset contains 165 phone, 38 email and 26 card number target boxes. There are eight negative candidates, six distinct. Unsupported PII and uncertain fields are excluded. Counts describe annotations, not detector performance.
- Checked all ten labelled examples and the six distinct negative thumbnails. Repeated preparation produced identical hashes for all 12 output files. All 58 application tests passed. No model scoring, training or application changes.

### Phase 4.1.1 · Deduplication and annotation review

Processed the existing 4,481 test rows offline. Removing 372 repeats left 4,109 unique images. Ten duplicate groups differed only in stored values on ignored pages. The separate full manifest includes 1,594 positives and 52 reviewed negatives with 1,427 phone, 423 email and 75 card boxes. The other 2,463 unique images are ignore-only. Visual inspection identified 127 truncated fields beyond the dataset flags. Generated 15 examples and preserved the original 500-row manifest. See [reproduction and limitations](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/README.md). No detector scoring or training.

### Phase 4.2 · Baseline accuracy

Both CUDA sessions processed all 1,646 eligible images without failures. At IoU 0.50, micro precision was 64.87%, recall 59.38% and F1 62.00%. Of 1,925 annotated boxes, 865 reached 95% coverage and 252 had none. The 52 reviewed negatives came from just three Amazon layouts. See [results, limitations and reproduction](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/ACCURACY.md). All 58 application regressions and 12 metric tests passed. No application changes or training.

The localization score uses intersection over union (IoU), the fraction of the combined area shared by a prediction and its target. A mask can cover the digits inside a wide input field and still miss the 0.50 threshold. The following analysis therefore also estimates coverage of the visible strokes from image contrast. This estimate can miss characters.

### Phase 4.2.1 · Diagnosing the misses

Replayed 854 screenshots on CUDA with exact baseline polygons. All 782 misses and 619 unmatched predictions were reviewed by the diagnostic pipeline. Of the misses, 465 had full estimated foreground coverage. All 308 completely uncovered phones had exact high-confidence OCR but failed standalone matching. The 150 masks on ordinary wording were concentrated around parenthesized links and payment brands. Recognition consumed 65.5% of diagnostic scan time. See [measurements and limitations](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/FAILURES.md). Production code and baseline outputs remain unchanged.

| Primary reason for an unmatched target | Count |
| --- | ---: |
| Whitespace in annotated fields | 430 |
| Phone rule rejected the recognized value | 308 |
| Misplaced or incorrectly sized mask | 38 |
| Missing OCR region | 6 |
| **Total** | **782** |

The [baseline measurements](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/BENCHMARKS.md) were recorded before changing the rules. The two suites passed 76 tests at this checkpoint.

### Phase 4.2.2 · Phone labels and punctuation

The matcher checks the nearest aligned labels above and to the left of numeric boxes. An order ID starting with 9 in a neighbouring field exposed a conflict with standalone Indian mobile matching during development. The competing field now suppresses that ambiguous match. Partial phone and card expressions require a digit. OCR settings, padding, thresholds and playback logic are unchanged.

Spatial context recovered all estimated strokes for **303 of the 308 missed phones**. Requiring a digit eliminated 150 reviewed masks on ordinary text. None of those 303 recovered masks reached IoU 0.50 against the larger form fields, so localization F1 fell from 62.00% to 59.53%.

<details>
<summary>Form tests and paired comparison</summary>

Eight new [form tests](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/tests/test_phone_fields.py) cover geometry, competing fields, international formats, first digits, edits, punctuation, negative controls and category settings. All 78 application tests and the original six evaluation tests passed. See the [context rules](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/docs/USAGE.md).

The final [comparison](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/BENCHMARKS.md) ran all 1,646 images on CUDA after the rules were finalized in `fdd7301`. An earlier exploratory pass stopped before completion when a competing-ID test exposed a gap. Only the complete restart contributes results. The [paired diagnostic](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/compare_phones.py) checks each target against archived estimates. The seventh evaluation test verifies that foreground recovery can occur without localization success. All 85 tests passed.

</details>

### Phase 4.2.3 · Email recovery and username declarations

The 38 extent failures included 35 already protected estimates and three partial emails. A fourth partial email passed IoU 0.50. Replaying the affected layouts showed merged and split OCR lines, shifted character starts and six missing second lines. Recognition of isolated native crops succeeded where whole-line readings failed. The [email recovery module](streamguard/email_recovery.py) reuses the configured recognizer with at most four candidate crops in one batch. The detector, thresholds, padding and playback modes remain unchanged.

The five remaining phones shared an explicit linking verb after the field label. The rule now accepts it even when OCR joins it to “number”. UserID matching includes explicit username assignments and first-person declarations with handle-like values. [Fictional regression tests](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/tests/test_email_recovery.py) check geometry, gating, ambiguous readings, field wording and category controls.

The update recovered the remaining five phones, six missed emails and four partially covered emails by the foreground estimate. Email recall at IoU 0.50 rose from 70.45% to 80.85%. A total of 93 tests passed.

<details>
<summary>Paired comparison and verification</summary>

The [sequential comparison](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/BENCHMARKS.md) ran `99b0e31` and then the archived application from `c48aaee`. The replay reproduced all 1,646 saved polygon sets. [Paired checks](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/ACCURACY.md) against both references found 15 newly fully covered foreground estimates and no coverage losses. Mean and P95 scan latency increased.

Final verification passed 93 tests (85 project and eight evaluation), including a new check separating missed and partially covered email recoveries. The original audit comparison still reproduces the Phase 4.2.2 results.

</details>

### Phase 4.2.4 · OCR performance

Profiling the original engine found that recognition and unconditional projection of every character dominated dense pages. [Recognition helpers](streamguard/recognition.py) now read the confidence of the winning class directly and defer RapidOCR's original coordinate calculation until a substring needs it. Multiple matches on one line share that calculation for one scan. The existing exact-pixel cache, input dimensions, six-crop batches, models, thresholds, timeline and tracking remain unchanged.

Mean CUDA scan time fell **16.6%**, from 486.99 to 405.97 ms. All 1,646 screenshots produced identical polygons before and after optimization.

<details>
<summary>Latency, playback and test synchronization</summary>

The [matched comparison](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/BENCHMARKS.md) measured 486.99 → 405.97 ms mean and 828.99 → 698.45 ms P95 with unchanged foreground and localization results. The mean and P95 targets of 350 and 650 ms were still out of reach. The [replay protocol](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/PERFORMANCE.md) uses identical counters on both revisions. Smooth released all 600 inputs per version with three exposed frames each. Strict increased from 185 to 192 unique releases with no observed exposure. These results cover synthetic video only.

During final verification the source-switch test once read an empty queue between the worker's counter increment and queue append. The test now reads both under the worker's existing lock. Its assertions passed 40 consecutive repetitions and the full suites passed again. No scheduling code changed.

[Regression tests](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/tests/test_recognition.py) compare decoded text, confidence and word metadata on blanks, ties and repeated characters. They verify isolated per-line metadata, shared projection and the conservative fallback. All 88 project tests and eight evaluation tests passed. A CPU smoke test returned three masks on each of two synthetic video frames. Both full CUDA passes completed with identical polygons on all 1,646 inputs.

</details>

#### WebPII results across revisions

| Revision | F1 at IoU 0.50 | Estimated foreground coverage | Values with zero estimated coverage |
| --- | ---: | ---: | ---: |
| 4.2 baseline | 62.00% | 87.67% | 314 |
| 4.2.2 | 59.53% | 99.30% | 11 |
| 4.2.3 and 4.2.4 | 61.65% | 100.00% | 0 |

The same screenshots informed the changes. Full coverage of the estimated strokes on these examples does not establish perfect redaction on unseen screens.

### Phase 4.2.5 · Independent ScreenLeak sample

The frozen pipeline processed all 30 public screenshots on CUDA. The 28 supported targets included 22 emails and six phones. At IoU 0.50, it matched 21 emails and four phones.

| Precision | Recall | F1 | Mean box coverage |
| ---: | ---: | ---: | ---: |
| 67.57% | 89.29% | 76.92% | 92.37% |

Two Outlook values received no masking. A third unmatched value was fully masked but fell below the localization threshold. Terminal screens accounted for 11 of the 12 unmatched predictions. No mask appeared on the five clean screens. The small sample contained no card targets.

The [ScreenLeak protocol](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/SCREENLEAK.md) fixed the selection before inference. Rescoring saved polygons reproduced the summary. All 98 tests passed.

### Phase 4.3 · Temporal privacy

Six [CUDA replays](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/TEMPORAL.md) covered 16 scenarios with three different event timings per mode. The source supplied 720p video at 30 FPS with a two-second delay and a 10 Hz OCR target.

| What reached the viewer | Strict | Smooth |
| --- | ---: | ---: |
| Frames released / submitted | 1,040 / 3,168 | 3,168 / 3,168 |
| Exposed / sensitive releases | 0 / 529 | 6 / 1,605 |
| Exposed / displayed sensitive events | 0 / 52 | 5 / 54 |
| Sensitive events never displayed | 2 | 0 |
| Longest continuous exposure | 0 ms | 35.45 ms |

Smooth exposed only **0.374% of sensitive releases**, yet **9.26% of displayed sensitive events** had at least one exposed frame. All three single-frame flashes leaked. Strict skipped two of those flashes and masked the one it displayed.

<details>
<summary>Replay verification and trace corrections</summary>

The first export failed on NumPy coordinates. Converting them to native numbers allowed a clean restart. The final offline evaluation scored 4,208 releases and checked exposure timing against the traces. Three charts were verified and 103 tests passed.

</details>

### Phase 4.4 · Performance under sustained load

The [performance study](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/PERFORMANCE.md#phase-44--performance-and-resource-benchmarking) compared 12 CUDA trials, two CPU trials and a five-minute stability run. The reported rates measure synthetic playback. A released frame counts even when it looks identical to its predecessor.

| Mixed workload | Released FPS | Visually unique FPS | Mean scan time |
| --- | ---: | ---: | ---: |
| 720p CUDA Strict | 7.08 | 5.47 | 127 ms |
| 720p CUDA Smooth | 25.58 | 18.17 | 145 ms |
| 1080p CUDA Strict | 6.00 | 4.44 | 160 ms |
| 1080p CUDA Smooth | 20.06 | 12.28 | 213 ms |
| 720p CPU Strict | 1.42 | 1.33 | 707 ms |
| 720p CPU Smooth | 21.00 | 13.08 | 566 ms |

In 720p CUDA Smooth mode, continuous motion reached **30 unique FPS**. Dense scrolling pages reached **17.33**. Over five minutes, the system released 8,050 of 9,000 inputs, averaging 26.83 released FPS and 19.23 unique FPS with 2.043 seconds of delay. It skipped 950 inputs without triggering a freeze flag.

<details>
<summary>Benchmark corrections and memory measurements</summary>

The first harness missed one scan timing and twice fell behind input submission at 1080p Smooth. Preserved exploratory traces separately. Protocol 2 records completions at timeline publication and submits due inputs before another playback poll. Verified all 15 final traces, six SVG files and 107 tests without production changes.

The queue stayed within its 64-frame limit. Mean process RAM rose by 10.1 MiB between minutes one and five. A five-minute run cannot rule out slower memory growth over longer sessions.

</details>

### Phase 4.5 · Consolidated evaluation

The [final evaluation report](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/evaluation/RESULTS.md) brought together the screenshot, video and resource measurements for production revision `83820cd`. The audit checked dataset identities, category totals, polygon matches, timings and all 15 performance traces. It matched trials by configuration and repetition because the report order differed from execution order.

The final revision included seven charts and **107 passing tests** across the application and evaluation suites. The [archived benchmark history](https://github.com/Amrut00/StreamGuard-AI/blob/6b7949717f17f9154be649b62c88daeade79f5ef/BENCHMARKS.md) preserves the earlier comparisons and reproduction instructions.

## Public release

The repository was simplified to the Windows application, dependencies and three guides. The [archived evaluation revision](https://github.com/Amrut00/StreamGuard-AI/tree/6b7949717f17f9154be649b62c88daeade79f5ef) retains the test suites, scripts, reports and charts.

**Playback default.** The command-line preview now selects Smooth when `--privacy` is used without a mode. `--mode strict` keeps inspected-only playback available. The 30 FPS setting is a cap. Actual throughput depends on the workload.

**Current limitation.** Brief appearances, rapid motion and OCR errors can still expose sensitive information. Use fictional data for local demonstrations.
