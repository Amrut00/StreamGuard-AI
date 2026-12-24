# Phase 4.2 · Independent image evaluation

The input is the [refined WebPII manifest](README.md) at revision `cdf0550c6c11b111590a0014295ec7361e734b39`. Its SHA-256 must match the Phase 4.1.1 digest. The scripts use the existing local test shards and application environment. No network access or extra plotting library is required.

## Measured results

All 1,646 images (551 source pages) completed on CUDA for both models. Of 1,776 predictions, 14 were ignored. The remaining 1,762 were matched against 1,925 supported boxes.

| IoU | TP | FP | FN | Micro precision / recall / F1 | Image macro precision / recall / F1 | Mean matched IoU |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| 0.30 | 1,297 | 465 | 628 | 73.61% / 67.38% / 70.36% | 75.87% / 66.56% / 66.96% | 69.80% |
| 0.50 | 1,143 | 619 | 782 | 64.87% / 59.38% / 62.00% | 68.15% / 59.60% / 60.00% | 73.35% |
| 0.75 | 658 | 1,104 | 1,267 | 37.34% / 34.18% / 35.69% | 41.48% / 36.14% / 36.31% | 81.53% |

| Ground truth | Recall at 0.30 | Recall at 0.50 | Recall at 0.75 | At least 95% box coverage | Completely missed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Phone | 57.60% | 54.38% | 42.26% | 752/1,427 | 246 |
| Email | 94.56% | 70.45% | 13.00% | 113/423 | 6 |
| Card | 100.00% | 92.00% | 0.00% | 0/75 | 0 |

Category macro recall was 72.28% at 0.50. Mean coverage was 65.01% across boxes, or 31.21% by target union area. There were 840 fully covered, 833 partially covered and 252 completely uncovered boxes. Of the partial boxes, 25 reached 95%, giving 865/1,925 overall (44.94%). The 2,490,597 masked pixels outside targets included ignored regions. Excluding them left 2,353,217 excess pixels (35.29% of masked pixels and 0.11% of eligible background). No masks occurred on the 52 negative images.

### Failure analysis

Phone inputs accounted for 651 of the 782 localization misses at 0.50. Only 30/681 phone inputs matched, compared with 746/746 standalone phone text boxes. WebPII includes US domestic numbers and large form controls. These results cannot isolate recognition failures from pattern rejection or geometry. All 75 card fields had partial coverage even though 69 met the localization threshold.

In the inspected examples, row 1985 had a mask over the visible digits inside a much wider input. Row 14 had a mask grazing the input edge while the digits remained visible. Row 531 had a covered phone in one location and an uncovered repeat inside an input. These examples explain why neither IoU nor partial coverage measures actual character exposure. Across the dataset 62 boxes had some coverage below 5%.

The run took 972.24 seconds including 2.61 seconds of initialization, a 950.40-second image pass, file checks and 18.47 seconds of scoring and artifact generation. Mean/P95 scan latency was 556.79/941.45 ms. Mean processing time was 560.37 ms. These observations are specific to this run.

## Reproduce from the repository root

The measurements above are the [pre-optimization reference](../BENCHMARKS.md) at `f78c3c2`. To reproduce that code use a separate checkout at that revision with the verified local data and empty output directories. Its original commands use fixed filenames. Re-running inference changes timing data and the predictions file digest even if all polygons match.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe evaluation/run_webpii.py
.\.venv\Scripts\python.exe evaluation/report_webpii.py
```

Timings vary with system load. The inference run checks shard hashes and each selected image's decoded pixels. A manifest or image integrity error stops the run. A model or processing exception records only the exception type and row, with failures excluded from score denominators. The report requires one result per manifest row in order. It reports failed rows separately.

### Matched runs from Phase 4.2.2

The [matched results](../BENCHMARKS.md) retain the original denominators. Primary recall remained 59.38% while F1 fell to 59.53%. See the [paired analysis](FAILURES.md) for the difference between localizing a form control and protecting its visible text.

Use a fresh directory name for each run. The commands below use the current production rules and the original scorer. The first two commands require the verified manifest and shards. The last also needs the exact Phase 4.2 predictions and Phase 4.2.1 geometry in their original local directories.

```powershell
$run = "webpii-4.2.2-repeat"
.\.venv\Scripts\python.exe evaluation/run_webpii.py --run $run
.\.venv\Scripts\python.exe evaluation/report_webpii.py --run $run
.\.venv\Scripts\python.exe evaluation/compare_phones.py --run $run
```

To rescore without scanning, copy only the saved `predictions.json` to a new directory under `outputs/` and use its name with the report command. Inference refuses to replace predictions and reporting refuses to replace a completed summary. The comparison prints aggregate JSON and leaves both runs intact. See [failure diagnostics](FAILURES.md) for the recovery criteria.

### Local files

All generated artifacts live in the ignored directory `outputs/webpii-4.2/`.

- `run_webpii.py` saves `predictions.json` with raw mask geometry, provider information, timing and row identifiers. It does not serialize OCR strings.
- `metrics.py` implements matching and pixel counts. `tests/test_evaluation.py` checks small cases with known outcomes.
- `report_webpii.py` writes `summary.json`, `report.md`, and four CSV tables. `images.csv` lists successful rows and per-image counts, `boxes.csv` lists individual annotated targets (zero matched IoU means unmatched), and `localization.csv` and `categories.csv` aggregate results across thresholds.
- `webpii_charts.py` generates five standalone SVGs for recall, localization, coverage, latency and errors.
- `examples/` holds local native-resolution overlays. Blue shading shows the production mask, green outlines show targets and red outlines show false positives at IoU 0.50. These illustrations contain original synthetic UI content. Keep them local. Each group uses the first and middle qualifying images in test order. A success requires a primary match and at least 95% coverage, a miss has no coverage, and partial examples have some coverage below 95%. A single image can illustrate multiple cases.

## Pipeline and timing

The model is initialized once through the production engine in automatic device mode. The run records the first execution provider of the detection and recognition sessions. Each independent BGR image becomes native BGRA, matching the capture format. Production scan defaults are an OCR side limit of 1,280, confidence 0.5, evidence threshold 4, all built-in categories, no keywords and no fixed regions. Recognition crops can be reused within an image. The cache is cleared between images and editing history, playback, tracking and buffering are disabled. Production censoring uses six pixels of padding.

- Scan latency includes input conversion inside the production scan, detection, recognition and privacy matching. It includes the first call and excludes initialization. P95 uses NumPy's linear percentile.
- Processing time additionally includes BGR-to-BGRA conversion and redaction. It excludes dataset IO, integrity checks, metric computation, playback and display.
- The image pass includes decoding, integrity checks on decoded images and processing. Total evaluation time adds initial file validation, model construction and the scoring and artifact pass. It sums measured durations from both commands, excluding time between commands, interpreter startup, imports, final summary and prediction serialization. These are offline measurements.

## Detection rules

IoU is intersection area divided by union area. Compare each unpadded polygon rasterized by OpenCV at native resolution with each half-open ground-truth rectangle. Matching is category-agnostic because production returns polygons without predicted labels. Never infer a predicted category from a target.

1. Compute IoUs independently for each image. Ignore a prediction only when it has zero overlap with all targets and at least 50% of its area lies in the union of ignore regions. Remove target pixels from the ignore union first. A misplaced prediction touching a target still counts.
2. At each threshold (0.30, **0.50**, 0.75), allow edges with IoU at least the threshold. Use maximum-cardinality one-to-one matching with higher-IoU edges visited first. Reassign earlier matches when needed to maximize pair count. This does not optimize total IoU. The mean matched IoU excludes misses.
3. Matches count as TP. Remaining evaluated predictions count as FP, including duplicates. Unmatched targets count as FN. A poorly localized mask can generate both an FP and an FN.
4. Micro metrics pool counts. Precision is TP / (TP + FP), recall is TP / (TP + FN), and F1 is 2TP / (2TP + FP + FN). Image macro metrics average each image's own ratios separately, omitting zero denominators for that metric. The JSON records contributing counts. An image with targets and no predictions contributes zero recall and F1, with undefined precision. Category macro recall weights the three target categories equally. Per-category precision and F1 are unavailable.

## Privacy rules and limitations

Reapply the production censor to an opaque white canvas so existing black text cannot look redacted. Count the union of padded masks, including ignored predictions, once per pixel. Report mean per-box coverage and aggregate union coverage separately. Zero coverage is missed, coverage strictly between zero and one is partial, and one is full. The 95% measure includes both full boxes and partial boxes reaching the cutoff.

Raw outside area counts every masked pixel outside supported boxes. Excess excludes the union of ignored regions as well. Report excess relative to all masked pixels and to the eligible background. An unexpected negative is a reviewed negative image with any mask. These are **box measurements**. Form controls contain blank space and a fully visible digit can occupy less than 5% of a box. Character-level leakage needs separate glyph annotations or manual inspection.

All 52 negatives are Amazon screenshots (25 carts, 25 cross-sell pages and two payment pages). Their review involved OCR-assisted screening and cannot rule out missed annotations. Similar page variants remain correlated even after exact deduplication. The results do not establish general false-alarm rates, live playback safety or temporal performance.

## Phase 4.2.3 · Sequential comparison

See the [matched table](../BENCHMARKS.md) and [diagnostics](FAILURES.md). Run from Phase 4.2.3 with the verified data, after the tests finish. Use fresh names on each repeat. Loading the previous package from a local Git archive keeps the working tree intact. The inference runner and scoring logic are unchanged from `c48aaee`. Only the comparison tool adds a named reference option.

```powershell
$python = ".\.venv\Scripts\python.exe"
$after = "webpii-4.2.3-repeat"
$before = "webpii-4.2.2-repeat-isolated"
& $python evaluation/run_webpii.py --run $after
& $python evaluation/report_webpii.py --run $after
git archive --format=zip --output=outputs/c48aaee-repeat.zip c48aaee streamguard
$launch = "import sys; sys.path[:0]=['outputs/c48aaee-repeat.zip','evaluation']; import streamguard; assert 'c48aaee-repeat.zip' in streamguard.__file__; import run_webpii; run_webpii.main()"
& $python -c $launch --run $before
& $python evaluation/report_webpii.py --run $before
& $python evaluation/compare_phones.py --run $after --reference $before
```

The final command reads the two named prediction sets and checks manifest identity, row order, image hashes and primary counts. It pairs the same native estimates for each target and reuses measurements when polygons are identical. Without `--reference` the original audit remains the comparison point. The timing runs finished before foreground diagnostics began.
