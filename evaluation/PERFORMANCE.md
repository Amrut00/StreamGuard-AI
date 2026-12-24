# Phase 4.2.4 · Reproduce the OCR comparison

Use the pinned project environment, existing local WebPII files and [accuracy protocol](ACCURACY.md). Run each step separately from the repository root. Stop on an error. Choose fresh output names for subsequent runs. Do not run other benchmarks or diagnostics during timing. [Historical results](../BENCHMARKS.md) retain the original measurements.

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
            & $py video_benchmark.py --mode $mode --device cuda --ocr-hz 10
        }
    }
}
```
