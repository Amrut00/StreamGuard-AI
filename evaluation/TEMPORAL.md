# Phase 4.3 · Temporal privacy evaluation

This synthetic evaluation exercises the production worker, timeline, native renderer and visual equality check from 83820cd. It measures headless playback with simulated capture. No user windows, recordings, external data or model changes are involved.

## Reproduction

Run from the root in the existing CUDA environment. Use a fresh run name for each repetition.

```powershell
.\.venv\Scripts\python.exe evaluation/run_temporal.py --run temporal-repeat
.\.venv\Scripts\python.exe evaluation/report_temporal.py --run temporal-repeat
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s evaluation
```

- `temporal_scenes.py` draws deterministic frames and labels the very same pixels. Each public stroke has label 1. Labels 2–4 identify individual private values within each scenario. Background and occluders have label 0. A rotated ink layer drives both image and truth. No synthetic foreground uses pure black.
- `run_temporal.py` replays frames in real time, saving one ignored JSON trace per mode and trial with timing, mask geometry and resources. Worker failures invalidate a run. No OCR strings or video frames are saved.
- `temporal_metrics.py` computes pixel, event and display interval metrics. `test_temporal.py` checks known masks, repeated releases, event boundaries and missing observations.
- `report_temporal.py` regenerates truth offline, rasterizes recorded polygons with the production six-pixel padding via the WebPII mask helper and reuses its SVG chart writer. The fresh `report/` directory holds summary JSON, trial and scenario CSVs, Markdown tables and three SVGs for short events, throughput and latency.

## Design

Each of three trials per mode runs the same 16 scenarios in order, 66 frames each. A 1,056-frame input lasts 35.2 seconds at 30 FPS, followed by a two-second drain. Each trial starts a fresh worker. Order is Strict/Smooth, Smooth/Strict, Strict/Smooth. Both CUDA sessions are required. Settings are native 1280×720, 10 Hz requested, side 1280, default categories, confidence 0.5, threshold 4, two-second delay. Model loading is excluded and the first inference is included. Runs are sequential.

Onsets shift from zero-based frame 8 to 9 to 10 within each segment. This spans the three nominal sampling phases. Real scan times vary. Ordinary navigation text remains visible. Background polarity alternates between segments. Most sensitive events last 48 frames. Slow and fast email entry advances every three frames and every frame respectively. Editing backspaces then retypes a changed suffix. Scrolling moves along one axis. Rotation also translates. An opaque rectangle partially hides the value for 17 frames. A hard cut switches the value, position and theme. Three simultaneous values have independent identities. The clean HUD changes scores. Flashes last 1, 3, 6, 15 or 30 source frames. There are 18 sensitive events per trial.

## Counting rules

- A release is a new source sequence delivered to the renderer, even if the pixels equal the previous release. A unique frame requires different rendered pixels from its predecessor. Unique FPS divides this count by measured playback time excluding initial delay. Static scenes therefore reduce unique FPS. Skipped inputs were never released. Unscanned inputs were never selected for completed OCR. These counts overlap in Strict. Smooth can release unscanned frames. Neither sampling nor pixel equality is an OCR error.
- Each release lasts from render completion to the next release or the observation end. This includes repeated displays and holds, excludes initial buffering and stops at the end of the drain. A leak is any uncovered private foreground pixel. Frame rates of exposure use sensitive releases and all releases separately. Time fractions use actual display seconds. Adjacent leaking intervals form one episode within a scenario, with no joining across trials. Average duration is per episode.
- Any leak on any visible portion of an event counts once for that event. The primary denominator is displayed events. Also report all scheduled events and never-shown events separately. An unseen event earns no protection credit. One edited field remains one event. The two values across the hard cut count separately.
- Coverage pools protected private ink over all released private ink. Wrong masking counts hidden ordinary ink over all ordinary ink. Excess is masked pixels outside private strokes divided by all masked pixels, including whitespace between letters and normal padding. This is stricter than screenshot box excess and cannot be compared directly.
- Flicker counts switches between full and incomplete protection on consecutive releases of the same visible event. It includes changes due to editing. A tracking-loss proxy counts leaking uninspected releases for a value fully covered in at least one inspected release of that event. This measures failed continuity, without identifying whether a tracker, missing anchor or changed content caused it. The report also counts leaking releases with propagated masks. Strict can backtrack inspected frames.
- Scan rate counts completed scans per input second including completion during drain. Latency uses production scan time. Delay measures submission timestamp to render completion. Frozen seconds integrate explicit FROZEN states. Additional time holding a release beyond one nominal frame interval is reported separately and includes ordinary sampling and scheduling jitter.
- Process CPU is normalized by logical processors and includes generation and rendering. RAM is peak sampled process working set. NVIDIA samples every 500 ms give whole-device utilization and peak used VRAM, including other applications. No inference about capture or monitor refresh overhead follows from headless results.

## Results on the frozen worker

Run `outputs/temporal-4.3-matched/` using the [test system](RESULTS.md#objectives-and-setup), RTX 3060 Laptop GPU and Python 3.13.2. All six replays completed at 30.00 input FPS with no reported OCR failures. Each column pools three trials over 105.6 input seconds.

| Measure | Strict | Smooth |
|---|---:|---:|
| Inputs released / submitted | 1,040 / 3,168 | 3,168 / 3,168 |
| Skipped inputs / unscanned inputs | 2,128 / 2,128 | 0 / 2,185 |
| Visually changed / repeated releases | 419 / 621 | 948 / 2,220 |
| Unique FPS | 3.97 | 8.98 |
| Completed scans/s | 9.85 | 9.31 |
| Mean / P95 scan ms | 71.33 / 100.50 | 74.77 / 105.69 |
| Mean delay s | 2.003 | 2.004 |
| Explicit freeze / excess hold s | 0 / 70.93 | 0 / 1.85 |
| Process CPU / device GPU | 5.30% / 30.56% | 6.09% / 31.73% |
| Peak RAM / device VRAM MiB | 1,364 / 2,462 | 1,459 / 2,081 |
| Sensitive inputs never released | 1,076 / 1,605 | 0 / 1,605 |
| Leaks / sensitive releases | 0 / 529 | 6 / 1,605 (0.374%) |
| Leaks / all releases | 0 / 1,040 | 6 / 3,168 (0.189%) |
| Exposed / shown events | 0 / 52 | 5 / 54 (9.26%) |
| Exposed / scheduled events | 0 / 54 | 5 / 54 |
| Events never shown | 2 | 0 |
| Private ink covered | 100% | 99.817% |
| Ordinary ink masked | 0 / 7,746,956 | 0 / 23,627,304 |
| Excess share of masked area | 76.88% | 77.18% |
| Episodes / total exposed ms | 0 / 0 | 6 / 196.01 |
| Mean / longest episode ms | undefined / 0 | 32.67 / 35.45 |
| Exposed time / sensitive display time | 0% | 0.366% |
| Exposed time / all display time | 0% | 0.186% |
| Protection switches / adjacent pairs | 0 / 573 | 3 / 1,839 |
| Tracking loss proxy / opportunities | N/A | 3 / 1,109 |
| Leaks on releases with propagated masks | 0 / 141 | 3 / 1,293 |

### Scenario breakdown

Each cell gives exposed / displayed sensitive releases. The HUD has only public text. No public pixels were masked in any scenario.

| Scenario | Strict | Smooth |
|---|---:|---:|
| Static | 0/47 | 0/144 |
| Slow entry | 0/47 | 0/144 |
| Fast entry | 0/47 | 0/144 |
| Backspace and edit | 0/48 | 0/144 |
| Vertical scroll | 0/46 | 0/144 |
| Horizontal scroll | 0/48 | 0/144 |
| Translation and rotation | 0/48 | 3/144 |
| Partial occlusion | 0/48 | 0/144 |
| Scene cut | 0/48 | 0/144 |
| Three values | 0/48 | 0/144 |

| Flash frames | Strict releases | Smooth releases | Strict exposed / shown events | Smooth exposed / shown events |
|---:|---:|---:|---:|---:|
| 1 | 0/1 | 3/3 | 0/1 | 3/3 |
| 3 | 0/3 | 0/9 | 0/3 | 0/3 |
| 6 | 0/6 | 0/18 | 0/3 | 0/3 |
| 15 | 0/14 | 0/45 | 0/3 | 0/3 |
| 30 | 0/30 | 0/90 | 0/3 | 0/3 |

### Failure analysis and limits

The closest Smooth scan to each single-frame flash was offset by −1, +1 and −2 source frames respectively. All three were fully exposed. Delaying output cannot guarantee a reference for content that vanishes between scans. Strict omitted two of these events and censored the one selected.

The other three leaks occurred at the first or last frame of a moving, rotated email in two trials. All three were uninspected with one propagated mask. They left 154, 196 and 196 pixels visible across the three releases. A partial stroke is enough to fail the pixel test. This does not establish readability. No other uninspected sensitive release leaked.

Smooth delivered every input with many identical panels. Unique FPS here measures visual change, not maximum playback capacity. Strict's low rate reflects both repeated images and inspection-only sampling. Normal padding covers substantial blank space even with zero ordinary ink loss. The fixed font, high contrast, familiar fictional formats, partial occluder and three offsets per duration limit generalization. Neither mode is certified safe for broadcasting. Real scheduling and GPU load can change subsequent results.
