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
