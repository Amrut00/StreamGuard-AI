# StreamGuard AI · Evaluation results

**Phase 4.5** · Frozen production `83820cd` · [Benchmark history](../BENCHMARKS.md) · [Open issues](../KNOWN_ISSUES.md)

## Executive summary

StreamGuard AI masked most labelled foreground in the synthetic video tests, but **Smooth exposed all three one-frame flashes**. Strict exposed no labelled ink in the releases tested and omitted two entire flashes. A two-second delay gave the system time to use nearby OCR results, but could not guarantee a usable result for every transient value.

On independent ScreenLeak samples, one phone and one email received no coverage. For a local demonstration with fictional data, 720p CUDA Smooth offered the best playback on the tested laptop. Strict is the default when every released frame must be inspected. **Neither mode is safe for unsupervised live broadcasting.**

## Objectives and setup

The evaluation asked three questions. Do detected regions align with annotations? Does the rendered mask hide the sensitive foreground over time? How consistently can the application release frames within its resource budget?

| Component | Configuration |
|---|---|
| Host | Windows x64 build 26300, Core i7-12700H, 16 GB RAM, RTX 3060 Laptop GPU, 6 GiB VRAM |
| Runtime | Python 3.13.2, RapidOCR 3.6.0, PP-OCRv4, ONNX Runtime GPU 1.24.4, CUDA Toolkit 12.8, cuDNN 9.10.2.21 |
| Images | NumPy 2.5.5, OpenCV 5.1.0.95, native inputs, 1,280 px detector side limit, native recognition crops |
| Privacy | Confidence 0.5, context threshold 4, default categories, six-pixel padding, no custom words or fixed regions |
| Video | Synthetic 30 FPS source, two-second delay, 10 Hz requested OCR, native render, 1,024 MiB buffer budget |

Both OCR sessions used CUDA except in designated CPU trials. Screenshot scans reset recognition reuse between images and carried no tracking or edit history. Video runs kept production state within a replay. Headless measurements exclude Windows capture, monitor refresh, encoding and network transport.

## Screenshot evidence

**Development set.** [WebPII](https://huggingface.co/datasets/WebPII/webpii) provides synthetic e-commerce pages. Of 4,481 test rows, removing 372 exact repeats and 2,463 ignore-only images left 1,594 positives and 52 reviewed negatives from three Amazon layouts. The 1,646 images represent 551 related source pages. Failure analysis informed rule changes. The test split therefore measures development performance. See [selection, attribution and licensing](README.md#source-and-attribution) for Apache-2.0 and third-party content terms.

**Independent check.** All 30 images in [Screenpipe’s public ScreenLeak sample](https://github.com/screenpipe/screenleak/tree/8c531ce9811921266c61e36e75d0f7ae144c5e0e/image/corpus/sample) were included under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [protocol](SCREENLEAK.md) was committed before inference. It maps email and phone labels, converts native rectangles and ignores 105 unsupported spans. Fifteen images had targets, ten had only unsupported annotations and five were clean. There were no exact WebPII image matches. The full benchmark and renderer are private.

### Detection accuracy

Intersection over union (IoU) divides overlap by the combined area of a prediction and a target. [Scoring](ACCURACY.md#detection-rules) pairs unpadded polygons with boxes one-to-one, maximizing match count at each threshold. Predictions with no target overlap and at least half their area in ignored regions are excluded. Precision, recall and F1 pool counts across images. Masks carry no predicted class, so category results describe recall by annotated label. This differs from ScreenLeak’s label-aware leaderboard protocol.

| Dataset | IoU | TP / FP / FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| WebPII | 0.30 | 1,333 / 593 / 592 | 69.21% | 69.25% | 69.23% |
| WebPII | **0.50** | 1,187 / 739 / 738 | 61.63% | 61.66% | **61.65%** |
| WebPII | 0.75 | 691 / 1,235 / 1,234 | 35.88% | 35.90% | 35.89% |
| ScreenLeak | 0.30 | 26 / 11 / 2 | 70.27% | 92.86% | 80.00% |
| ScreenLeak | **0.50** | 25 / 12 / 3 | 67.57% | 89.29% | **76.92%** |
| ScreenLeak | 0.75 | 10 / 27 / 18 | 27.03% | 35.71% | 30.77% |

![Precision, recall and F1 at IoU 0.50 for each dataset](../docs/assets/detection.svg)

![Recall at IoU 0.50 by target category, with hits and denominators](../docs/assets/recall.svg)

ScreenLeak has tighter text spans, mostly emails, and just six phones. A single phone changes its phone recall by 16.67 percentage points. Its higher primary F1 and lower F1 at 0.75 illustrate sensitivity to layout, category mix and alignment. The small sample cannot establish generalization to new apps.

### Redaction effectiveness and failures

Coverage measures the fraction of each target rectangle under the union of **padded** masks. Excess is masked area outside both target and ignored regions divided by all masked area.

| Measure | WebPII | ScreenLeak |
|---|---:|---:|
| Mean box coverage | 69.15% | 92.37% |
| At least 95% covered | 875/1,925 | 26/28 |
| Full / partial / zero coverage | 850 / 1,075 / 0 | 19 / 7 / 2 |
| Excess masked area | 29.15% | 53.74% |
| Clean screenshots with masks | 0/52 | 0/5 |
| Mean / P95 scan time | 405.97 / 698.45 ms | 207.66 / 274.52 ms |

The two zero-overlap ScreenLeak misses were Outlook values. A third target failed the primary IoU test despite full phone coverage. Eleven of twelve unmatched predictions occurred on Terminal screens. Some extra masks may reflect incomplete annotations or positioning. Zero masks on five sparse clean screens provides little evidence about false alarms on busy interfaces.

WebPII fields contain whitespace. The [original audit](FAILURES.md) found 465 localization misses with full estimated stroke coverage, yet 62 boxes had mask overlap without covering any estimated strokes. Its contrast test compares grayscale pixels with the local background inside each annotation. It can miss faint letters or count non-text detail. The chart pools contrast pixels but averages box coverage per target.

![Estimated foreground coverage rose from 87.67% to 100% on WebPII while mean box coverage reached 69.15%](../docs/assets/foreground.svg)

### Optimization history and audit notes

- **4.2 baseline.** The [original 62.00% F1](ACCURACY.md) predates the fixes. Of 782 misses, 430 were attributed to field whitespace, 308 to rejected domestic phone patterns, 38 to mask extent and six to missing aligned OCR regions.
- **4.2.2–4.2.3.** Context rules recovered 303 of those 308 phone estimates and removed 150 reviewed punctuation masks. None of the 303 gained an IoU 0.50 match. F1 fell to 59.53%. Geometry, contextual and selective email fixes then restored the remaining 11 uncovered and four partial estimates. F1 reached 61.65%, still 0.35 percentage points below baseline. Full contrast coverage on these 1,925 development targets cannot prove character-level privacy.
- **4.2.4.** Deferred character projection and streamlined confidence decoding reduced matched mean scan time by 16.6% and P95 by 15.7%. All 1,646 output polygon sets were identical before and after. The 350 ms mean and 650 ms P95 targets remained unmet.

![Matched WebPII latency fell from 486.99 to 405.97 ms mean and 828.99 to 698.45 ms P95](../docs/assets/latency.svg)

The first 4.2.2 timing (644.26 ms) overlapped diagnostics. Its isolated replay averaged 500.46 ms with identical polygons. The chart uses the fresh 4.2.4 comparison of `31fac32` and `021eef9`, one pass each. Production code was unchanged by the subsequent `83820cd` evaluation checkpoint. The lower ScreenLeak latency reflects a different workload.

## Temporal privacy

[Phase 4.3](TEMPORAL.md) ran 16 labelled 720p scenarios three times per mode with varied onset timing. One visible private pixel constitutes a leak. Frame exposure rates use released source frames, including identical images. An event counts once if it leaks at any point. Holding an exposed frame extends its measured duration.

![Exposure rates on sensitive releases, all releases and displayed events](../docs/assets/exposure.svg)

| Three trials per mode | Strict | Smooth |
|---|---:|---:|
| Released / submitted inputs | 1,040/3,168 | 3,168/3,168 |
| Exposed / sensitive releases | 0/529 | 6/1,605 (0.374%) |
| Exposed / displayed events | 0/52 | 5/54 (9.26%) |
| Sensitive inputs omitted | 1,076/1,605 | 0/1,605 |
| Events never displayed | 2/54 | 0/54 |
| Foreground pixels covered on releases | 100% | 99.817% |
| Exposure episodes / total time | 0 / 0 ms | 6 / 196.01 ms |
| Mean / longest exposure | No episodes | 32.67 / 35.45 ms |
| Protection changes within events | 0/573 | 3/1,839 |

Three Smooth leaks were complete one-frame flashes between scans. Three more occurred at the edges of rotating text despite propagated masks. No displayed flashes lasting 3, 6, 15 or 30 input frames leaked in these trials. Strict sampled only one of the three single-frame flashes. Unshown events receive no protection credit. Neither mode hid labelled ordinary ink on these fixtures. The fixed font and high contrast limit transfer to real screens.

## Performance and resources

[Phase 4.4](PERFORMANCE.md#phase-44--performance-and-resource-benchmarking) used motion, dense scrolling, static UI and editing. Each CUDA configuration had three 12-second trials. CPU results are one trial per mode. The 1080p source enlarged the same layout. Initialization and four seconds of warm-up were excluded. Released FPS counts delivered source sequences. Unique FPS requires a visual change from the previous render.

![Released versus visually unique FPS for Strict and Smooth at 720p and 1080p](../docs/assets/throughput.svg)

| Configuration | Released / unique FPS | Scans/s | Mean / P95 scan ms | Mean delay s | CPU / GPU |
|---|---:|---:|---:|---:|---:|
| CUDA 720p Strict | 7.08 / 5.47 | 7.08 | 127 / 352 | 2.006 | 6.6% / 30.3% |
| CUDA 720p Smooth | 25.58 / 18.17 | 6.19 | 145 / 365 | 2.043 | 9.4% / 30.7% |
| CUDA 1080p Strict | 6.00 / 4.44 | 6.00 | 160 / 540 | 2.012 | 10.9% / 29.3% |
| CUDA 1080p Smooth | 20.06 / 12.28 | 4.36 | 213 / 666 | 2.078 | 14.6% / 19.5% |
| CPU 720p Strict | 1.42 / 1.33 | 1.42 | 707 / 3,122 | 2.149 | 28.4% / 3.3% |
| CPU 720p Smooth | 21.00 / 13.08 | 1.75 | 566 / 1,899 | 2.018 | 30.4% / 5.2% |

CPU and RAM cover the replay process including generation. GPU and VRAM cover the entire device, including unrelated activity during CPU runs. CPU Strict and Smooth reported 6.03 and 3.57 seconds frozen respectively. The initial 1080p Smooth harness failed three attempts. The [final protocol](PERFORMANCE.md#phase-44-findings) captured completions at publication and caught up on overdue submissions. Only the 15 matched final traces contribute here.

![Sampled process RAM and device VRAM peaks in MiB across CUDA configurations](../docs/assets/resources.svg)

The more static Phase 4.3 Smooth replay released 30 FPS but changed visually only 8.98 times/s. Phase 4.4 Smooth at 720p reached 30 unique FPS on motion and 17.33 on dense scrolling. The two workloads answer different questions. These figures cannot predict live capture speed.

### Five-minute stability

720p CUDA Smooth released 8,050 of 9,000 inputs, averaging 26.83 released FPS, 19.23 unique FPS and 7.02 scans/s. The first and last minutes averaged 26.78 and 26.87 released FPS. No freeze flag appeared, yet 950 inputs were skipped. The queue hit its 64-frame limit on 2,796 samples without exceeding it. Process RAM averaged 10.1 MiB more in minute five than minute one. Peak RAM was 1,280 MiB and device VRAM 1,322 MiB. The observed queue bound and stable throughput do not exclude longer-term memory growth.

## Reproduction

Use the [Windows setup](../README.md) and the existing virtual environment. These checks require no inference.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s evaluation
```

To reproduce measurements separately, use fresh output names and run one protocol at a time.

1. Prepare [WebPII](README.md) and use the [matched image commands](PERFORMANCE.md#full-matched-run). The default 4.2 paths belong to the historical baseline.
2. Verify the [ScreenLeak manifest and run the independent scorer](SCREENLEAK.md#run-and-reproduce).
3. Follow the [temporal replay](TEMPORAL.md#reproduction) and [resource benchmark](PERFORMANCE.md#scope-and-reproduction) commands. Their report scripts can process saved traces without repeating inference. Use a fresh copy of the traces if a report directory already exists.

## Conclusions and priorities

The main privacy risks are unsampled transitions, motion at mask boundaries and missing OCR regions. Prioritize independent glyph annotations and harder negative screens, then test fast motion, occlusion and dense interfaces on live Windows capture. Investigate recognition cost and queue pressure while preserving inspection guarantees. The [issue register](../KNOWN_ISSUES.md) tracks remaining evidence gaps, including natural-language usernames and longer sessions.
