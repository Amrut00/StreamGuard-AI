# Phase 4.2.4 · Reproduce the OCR comparison

Use the pinned project environment, existing local WebPII files and [accuracy protocol](ACCURACY.md). Run each step separately from the repository root. Stop on an error. Choose fresh output names for subsequent runs. Do not run other benchmarks or diagnostics during timing. [Historical results](BENCHMARKS.md) retain the original measurements.

## Fixed experiments

[profile_ocr.py](profile_ocr.py) uses one sparse screen, four repeated interface frames, seven edits, eight moving frames and twelve fixed WebPII rows, including two tall email cases. Inputs are prepared before timing. Web scans clear the cache between independent images. Synthetic segments start with an empty cache and retain exact matches between frames. The script compares web polygons to the saved Phase 4.2.3 predictions under `outputs/webpii-4.2.3/`. Only aggregate diagnostics are printed.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py evaluation/profile_ocr.py --eager --stock-decode
& $py evaluation/profile_ocr.py --stock-decode
& $py evaluation/profile_ocr.py
```

The first command restores eager projection and the library decoder in the profiling process. Add one of `--batch 18`, `--no-cache` or `--threads 1` to that first command for the corresponding control. The rejected `--algo DEFAULT` setting can produce extensive runtime warnings. No experiment changes installed libraries.

Timings use wall time. Preprocessing counts color conversion and RapidOCR resizing. Crop time is removed from detection. The geometry timer includes deferred calls and those calls are subtracted from privacy time. Recognition includes normalization, session calls, transfers and decoding. The session timer cannot distinguish device kernels from synchronization or transfers. Output MiB counts returned arrays. Lookup includes key creation, deduplication, ordering and eviction. Email recovery overlaps recognition, so only `recovery_extra` is additive. The motion probe calls the tracker on previous masks outside scan timing. The replay below measures actual scheduling.

## Full matched run

[measure_run.py](measure_run.py) wraps the original scanner. CPU is process time divided by elapsed time and logical CPU count. Peak working set is the Windows process high-water mark. GPU usage and used VRAM are device-wide NVIDIA samples every 500 ms, including other device activity. These readings span scanner setup through prediction serialization, excluding the separate scorer. The helper drains the monitoring pipe continuously. Raw data stays under ignored outputs.

```powershell
$py = ".\.venv\Scripts\python.exe"
$before = "webpii-4.2.4-before-repeat"
$after = "webpii-4.2.4-repeat"
git archive --format=zip --output=outputs/31fac32-repeat.zip 31fac32 streamguard
$base = "import sys;sys.path.insert(0,'outputs/31fac32-repeat.zip');import streamguard;assert '31fac32-repeat.zip' in streamguard.__file__;"
& $py -c ($base + "sys.path.append('evaluation');import measure_run;measure_run.main()") --run $before
& $py evaluation/report_webpii.py --run $before
& $py evaluation/measure_run.py --run $after
& $py evaluation/report_webpii.py --run $after
& $py evaluation/compare_phones.py --run $after --reference $before
& $py -c "import json,sys,statistics as s; a,b=[json.load(open('outputs/'+n+'/predictions.json'))['results'] for n in sys.argv[1:]];print('median ms',*[s.median(p['scan_ms'] for p in r) for r in (a,b)]);print('changed polygons',sum(x['polygons']!=y['polygons'] for x,y in zip(a,b,strict=True)))" $before $after
```

## Synthetic playback

Use the archive and variables from above. [video_benchmark.py](../benchmarks/video_benchmark.py) produces the same 300 frames per trial, a 10-second active interval, 2-second delay and 0.2 seconds of drain margin. The first scan is cold. Both versions use the same updated harness. Only unique rendered frames count. Strict inspection skips most inputs by design. Scans per second use completions observed during the active interval. Delay runs from submission to unique rendering. Explicit freeze duration sums time in a flagged hold. Exposure transitions count changes in whether any private synthetic ink remains visible. They do not identify the reason for an exposure.

```powershell
foreach ($version in 'before','after','after','before') {
    foreach ($mode in 'strict','smooth') {
        if ($version -eq 'before') {
            & $py -c ($base + "from benchmarks.video_benchmark import main;main()") --mode $mode --device cuda --ocr-hz 10
        } else {
            & $py -m benchmarks.video_benchmark --mode $mode --device cuda --ocr-hz 10
        }
    }
}
```

# Phase 4.4 · Performance and resource benchmarking

## Scope and reproduction

These are headless, real-time synthetic replays. The frozen [production pipeline](../streamguard/ocr.py) at 83820cd performs OCR, buffering, tracking and masking. There is no Windows capture source, display refresh, overlay, encoder or network. Use [Phase 4.3](TEMPORAL.md) for pixel-level temporal privacy and [Phase 4.2.5](SCREENLEAK.md) for independent screenshot results. Neither is repeated or pooled here.

Run from the project root with the existing CUDA virtual environment, NVIDIA driver and NVIDIA System Management Interface available. Choose a new run name to protect earlier measurements.

```powershell
.\.venv\Scripts\python.exe evaluation/run_performance.py --run performance-repeat
.\.venv\Scripts\python.exe evaluation/report_performance.py --run performance-repeat
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s evaluation
```

- `run_performance.py` schedules fresh processes sequentially and writes timing and resource traces under the ignored `outputs/<run>/`. No images, text or OCR predictions are saved. A missing trial can be run with the same name and `--index N`. Existing traces are never overwritten.
- `performance_metrics.py` aligns submissions, scan completions and releases by original input and pools observations within a configuration. `test_performance.py` checks window clipping, duplicate handling, timing, missing data and queue bounds.
- `report_performance.py` requires a complete, matching protocol. The new `report/` folder contains aggregate JSON, Markdown tables, six CSVs (overall, trials, workloads, ranges, cycles, minutes), four resource bar charts and two sustained time-series SVGs. These files remain local.

## Test environment

Windows x64 build 26300, Core i7-12700H (20 logical processors), 16 GB RAM, GeForce RTX 3060 Laptop GPU with 6 GiB VRAM and driver 580.88. Python 3.13.2, NumPy 2.5.5, OpenCV 5.1.0.95, RapidOCR 3.6.0, ONNX Runtime GPU 1.24.4 and cuDNN package 9.10.2.21. Both detector and recognizer must use the requested provider.

## Matched protocol

Each process loads its worker, then plays four seconds of desktop warm-up. Timed inputs begin at zero after warm-up. Another two seconds of ongoing input keep the pipeline active as the last measured frames become eligible. Initialization means worker construction until provider readiness, excluding interpreter startup. Warm-up means scans on preroll frames, including the first inference. First encounters with motion and dense text are included in the measured workload.

- One 12-second cycle is 360 planned inputs. The first four seconds reuse the [moving video scene](../benchmarks/video_benchmark.py). Four seconds of dense project rows and fictional email addresses scroll vertically. A contact settings panel stays still for two seconds, then its email field changes for two seconds. 1080p uses a linear 1.5× enlargement of the 720p source before submission, maintaining the same text and motion. This tests more pixels at constant layout density.
- Three CUDA trials per resolution and mode, one exploratory CPU run per mode at 720p, plus 25 continuous cycles in a single five-minute 720p Smooth CUDA run. Timings exclude report generation. The settings are 30 FPS offered input, 10 Hz requested scans, two-second delay, 1,024 MiB buffer budget, native preview, detector side limit 1280, default categories, confidence 0.5, context threshold 4 and six-pixel padding. No production settings or models were adjusted.
- The replay polls the production worker on the same thread that generates inputs. It catches up on due submissions after a slow call. Synthetic frames can consequently arrive in bursts. Input FPS uses elapsed time between first and last submissions. Released and unique FPS divide observed counts by scheduled seconds. Only a pixel change from the previous rendered image counts as visually unique. A static UI can have zero changes despite regular releases.
- The worker publishes results under its existing lock. A timing observer records the scan after the original timeline method returns. Scan statistics pool completed production scan times for timed inputs, including preprocessing and privacy rules. The scan rate is completed scans per scheduled input second. Whole-run release gaps use consecutive render completions within the same trial. Smaller P95 gaps mean more consistent delivery. Delay runs from submission to completed native render and visual comparison. It excludes source generation and monitor refresh.
- Skipped inputs lack an observed release in the playback window. Unscanned inputs lack an OCR completion. These groups can overlap. Strict intentionally samples inspected inputs. Smooth can release uninspected inputs and can drop old buffered frames under load. Frozen seconds integrate explicit worker freeze flags over delayed playback. A large release gap need not set this flag.
- CPU measures process time as a percentage of total logical processor capacity. RAM is the process working set sampled after each submission. Both include replay overhead, Python traces and rendering. Queue samples count pending timeline frames immediately after submission, before polling. The queue excludes current display and in-flight references. GPU and VRAM are **device-wide** NVIDIA samples approximately every 500 ms. They include other applications even during CPU trials. Peaks are sampled maxima. Resource windows align to timed input, while output measurements follow the corresponding delayed inputs.
- Results pool counts and scan observations over repetitions. Ranges use individual trial estimates. Tail percentiles, especially CPU P99, are descriptive given the small samples. No confidence interval or real broadcast capacity is implied.

## Phase 4.4 findings

**For local demonstrations with fictional data, use 720p30 CUDA Smooth.** It delivered all 30 visually distinct FPS in motion, but only 17.33 FPS on dense scrolling pages. Use Strict when every released image must be inspected. Neither mode is safe for live broadcasting. See the [short-event failures](TEMPORAL.md).

The original polling harness could not finish two 1080p Smooth input streams on schedule and missed a scan timing in the third. Those exploratory runs are excluded. Protocol 2 records completions at publication and catches up on due inputs. All 15 final trials completed sequentially under protocol 2. Trial indices 10–14 completed first, followed by 0–9 in fresh processes. A fresh full reproduction runs 0–14. Machine load, run order and scheduling can affect results. Local traces and reports are in `outputs/performance-4.4-final/`. The first directory remains intact.

### Delivery and latency

CUDA rows pool 1,080 scheduled frames each. CPU rows contain 360 each. Input measured 30.00–30.01 FPS across configurations. Ranges show the three individual CUDA trial rates. Freeze time is cumulative per row.

| Device / mode | Released FPS (range) | Unique FPS | Scans/s | Skipped | Frozen s | Mean delay s | P95 / max release gap ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| CUDA 720 Strict | 7.08 (6.33–7.58) | 5.47 | 7.08 | 825 | 0 | 2.006 | 350 / 495 |
| CUDA 720 Smooth | 25.58 (23.67–26.75) | 18.17 | 6.19 | 159 | 0 | 2.043 | 71 / 131 |
| CUDA 1080 Strict | 6.00 (5.67–6.42) | 4.44 | 6.00 | 864 | 0 | 2.012 | 521 / 701 |
| CUDA 1080 Smooth | 20.06 (19.67–20.83) | 12.28 | 4.36 | 358 | 0 | 2.078 | 150 / 253 |
| CPU 720 Strict | 1.42 | 1.33 | 1.42 | 343 | 6.03 | 2.149 | 2,253 / 3,066 |
| CPU 720 Smooth | 21.00 | 13.08 | 1.75 | 108 | 3.57 | 2.018 | 45 / 3,595 |

| Device / mode | Scans | Mean ms (trial range) | Median ms | P95 ms | P99 ms | Process CPU / device GPU | Peak RAM / VRAM MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| CUDA 720 Strict | 255 | 126.9 (113–149) | 95.6 | 352.1 | 449.5 | 6.6% / 30.3% | 1,112 / 1,327 |
| CUDA 720 Smooth | 223 | 145.0 (123–206) | 99.4 | 364.7 | 648.7 | 9.4% / 30.7% | 1,268 / 1,540 |
| CUDA 1080 Strict | 216 | 159.6 (152–168) | 127.6 | 539.6 | 612.9 | 10.9% / 29.3% | 1,211 / 1,516 |
| CUDA 1080 Smooth | 157 | 213.0 (198–225) | 161.6 | 666.1 | 794.0 | 14.6% / 19.5% | 1,580 / 1,468 |
| CPU 720 Strict | 17 | 707.5 | 284.5 | 3,122.1 | 3,303.9 | 28.4% / 3.3% | 320 / 632 |
| CPU 720 Smooth | 21 | 565.7 | 247.5 | 1,899.1 | 3,092.8 | 30.4% / 5.2% | 515 / 640 |

CUDA short-run initialization ranged from 0.98 to 1.63 seconds, first inference from 452 to 726 ms and warm-up means from 76 to 147 ms. CPU initialization took 0.78–0.83 seconds, first inference 886–924 ms and warm-up means 270–294 ms. CPU Smooth had one gap of nearly 3.6 seconds despite a low P95 gap. Delay describes only delivered frames.

### Workload differences

Cells give released / visually unique FPS. A static panel can change visually at entry or as masks change.

| Device / mode | Motion | Scrolling web | Static panel | Editing |
|---|---:|---:|---:|---:|
| CUDA 720 Strict | 8.83 / 8.83 | 3.08 / 3.08 | 9.17 / 0.50 | 9.50 / 8.50 |
| CUDA 720 Smooth | 30 / 30 | 17.33 / 17.33 | 28.83 / 1.00 | 30 / 13.33 |
| CUDA 1080 Strict | 8 / 8 | 2.08 / 2.08 | 9 / 0.50 | 6.83 / 6.00 |
| CUDA 1080 Smooth | 22.92 / 22.92 | 8.08 / 8.08 | 28.33 / 1.00 | 30 / 10.67 |
| CPU 720 Strict | 1.75 / 1.75 | 0.50 / 0.50 | 0 / 0 | 4 / 3.50 |
| CPU 720 Smooth | 30 / 30 | 3.50 / 3.50 | 29 / 1.50 | 30 / 10 |

The scrolling page accounted for 152 of 159 skipped Smooth inputs at 720p CUDA and 263 of 358 at 1080p CUDA. Smooth mean scan time there was 406 and 687 ms respectively. CPU Strict released no static segment input. Scan workloads vary with sampling, so timings do not isolate hardware speed alone.

### Five-minute 720p CUDA Smooth run

| Minute | Released / unique FPS | Scans/s | Mean scan ms | Mean RAM / VRAM MiB | Mean queue |
|---|---:|---:|---:|---:|---:|
| 1 | 26.78 / 19.12 | 7.00 | 121.3 | 1,238 / 1,297 | 62.06 |
| 2 | 26.87 / 19.23 | 7.03 | 120.9 | 1,243 / 1,308 | 62.02 |
| 3 | 26.78 / 19.17 | 6.98 | 122.8 | 1,246 / 1,311 | 62.04 |
| 4 | 26.87 / 19.32 | 7.05 | 121.2 | 1,248 / 1,308 | 62.04 |
| 5 | 26.87 / 19.30 | 7.02 | 120.8 | 1,248 / 1,307 | 62.02 |

8,050 of 9,000 inputs were released (26.83 FPS), with 5,768 visually distinct changes (19.23 FPS), 950 skips and zero flagged freezes. Mean delay was 2.043 s. P95 and maximum release gaps were 59 and 87 ms. The 2,105 scans averaged 121.4 ms, median 95.8, P95 334.8 and P99 374.7 ms. Process CPU averaged 8.37% and device GPU 30.74%. Sampled peaks reached 1,280 MiB RAM and 1,322 MiB VRAM.

The queue averaged 62.03 frames, reached 64 on 2,796 of 9,000 samples and never exceeded the 64-slot bound (225 MiB of queued BGRA pixels). A full sample does not necessarily imply a drop. Average process RAM rose 10.1 MiB between minutes one and five, including retained timing records, with just 0.6 MiB growth over the final minute. No sustained throughput decline was observed. This verifies the queue limit and describes a five-minute memory trend, without ruling out slower growth in longer sessions.
