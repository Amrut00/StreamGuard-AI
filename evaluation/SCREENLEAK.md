# Independent screenshot check · Phase 4.2.5

## Protocol frozen before inference

Use all 30 [ScreenLeak public image samples](https://github.com/screenpipe/screenleak/tree/8c531ce9811921266c61e36e75d0f7ae144c5e0e/image/corpus/sample) by Screenpipe, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [source notes](https://github.com/screenpipe/screenleak/blob/8c531ce9811921266c61e36e75d0f7ae144c5e0e/SOURCES.md) describe synthetic data. The full validation corpus and renderer are private. No upstream scripts or models are required. The local adaptation removes text, maps categories and converts coordinates. No images are redistributed.

Run ` .\.venv\Scripts\python.exe evaluation/prepare_screenleak.py` from the root with the [refined WebPII manifest](README.md) present. The script verifies pinned Git blobs, native dimensions, in-bounds positive-area rectangles and unique BGR hashes against the sample and WebPII evaluation manifest. No exact overlaps found. Provenance and pixel checks cannot exclude every near duplicate. Preserve JSONL order, 1366×768 through 4096×2304. Local `data/screenleak/manifest.json` SHA-256 is `35f878c54c17c83f8469cd50625fe3ea51a89c36296727b6e8db88ac57f2b143`.

- 15 positives across Outlook (9), Terminal (4) and Confluence (2). Score all 22 private_email and 6 private_phone spans. No card targets. Native xywh becomes half-open xyxy without applying display scale again. Visual inspection of all 28 crops confirmed alignment, including some surrounding angle brackets.
- 5 empty-annotation negatives across Slack (3), Cursor and 1Password (one each). Reviewed previews show sparse, often empty interfaces.
- 10 additional screens contain only unsupported spans across Slack, Arc, GitHub, Cursor and Terminal. Include these screens in pooled scoring, exclude from clean counts. Ignore all 105 unsupported spans including people, companies, addresses, secrets, repositories, URLs and channels.

Use production 83820cd at native resolution, confidence 0.5, threshold 4, all defaults, no keywords, edits or temporal state. Reset recognition cache per image. Include first scan, exclude initialization. Require all images to succeed. Reuse [WebPII scoring](ACCURACY.md) with maximum one-to-one unpadded polygon matching at IoU 0.30, 0.50 (primary) and 0.75. Ignore predictions with no target overlap and at least half their area inside ignored regions. Pool precision, recall and F1, split recall by target label. Production masks lack class labels, so this differs from the [official label-aware scoring](https://github.com/screenpipe/screenleak/blob/8c531ce9811921266c61e36e75d0f7ae144c5e0e/METHODOLOGY.md).

Measure mean per-box coverage, zero overlap, ≥95% coverage and excess share of all masked pixels outside targets and ignored areas using the actual six-pixel padded mask union. Count any mask on a clean screen. These rectangles cannot establish character protection. Compare separately with Phase 4.2.4 without pooling or tuning.

## Run and reproduce

With the existing evaluation environment and refined WebPII manifest, run from the project root in PowerShell.

```powershell
.\.venv\Scripts\python.exe evaluation/prepare_screenleak.py
.\.venv\Scripts\python.exe evaluation/run_screenleak.py --run screenleak-repeat
```

The first command downloads only the pinned sample and repository tree if absent. The second checks the manifest and decoded pixels before scoring. Choose a fresh run name each time. The recorded run used the default `outputs/screenleak-4.2.5/`. Local `images.json` stores geometry, per-image metrics and timings for replay. `summary.json` records aggregate results and providers. Both are ignored. Timing varies by run.

## Independent results

Protocol commit 24fbb8e. CUDA detector and recognizer on the [test system](RESULTS.md#objectives-and-setup). All 30 images succeeded. P/R/F1 are percentages. Category columns give recall with matched counts.

| IoU | TP / FP / FN | Precision | Recall | F1 | Email | Phone | WebPII P / R / F1 |
|---|---|---:|---:|---:|---|---|---|
| 0.30 | 26 / 11 / 2 | 70.27 | 92.86 | 80.00 | 21/22 (95.45%) | 5/6 (83.33%) | 69.21 / 69.25 / 69.23 |
| 0.50 | 25 / 12 / 3 | 67.57 | 89.29 | 76.92 | 21/22 (95.45%) | 4/6 (66.67%) | 61.63 / 61.66 / 61.65 |
| 0.75 | 10 / 27 / 18 | 27.03 | 35.71 | 30.77 | 9/22 (40.91%) | 1/6 (16.67%) | 35.88 / 35.90 / 35.89 |

| Metric | ScreenLeak public sample | WebPII development set |
|---|---:|---:|
| Mean box coverage | 92.37% | 69.15% |
| At least 95% covered | 26/28 | 875/1,925 |
| Zero overlap | 2/28 | 0/1,925 |
| Excess share of masked area | 53.74% | 29.15% |
| Clean screens with masks | 0/5 | 0/52 |
| Mean / median / P95 scan ms | 207.66 / 190.33 / 274.52 | 405.97 / 360.93 / 698.45 |

Both zero-overlap misses occurred in Outlook, one email and one phone. Of the remaining boxes, 19 had full coverage and seven emails had partial coverage above 95%. One fully covered phone failed IoU 0.50. Eleven other unmatched predictions were in Terminal title and upper text rows across all five Terminal images, including two predictions on the unsupported-only screen. None met the ignore rule. These are localization false positives. Annotations alone cannot establish whether every extra mask hid ordinary text.

WebPII used 1,646 web screenshots with 1,427 phone, 423 email and 75 card boxes, often enclosing fields with whitespace. At 0.50 its phone and email recall were 54.38% and 80.85%. ScreenLeak emphasizes email, with tighter spans in three positive app layouts. A small offset or fixed padding occupies a larger fraction of a tight box. Higher coverage here coexists with more excess area and lower F1 at 0.75. Blank interfaces and sparse text can reduce recognition work even on large screens. The runs do not isolate a speed change.

WebPII informed development, and its negatives cover three Amazon layouts. The five ScreenLeak negatives are too sparse to estimate false alarms on busy apps. A single phone changes sample recall by 16.67 percentage points. No inference about card protection, actual character coverage, live playback or the private benchmark follows from this sample. No production changes were made.
