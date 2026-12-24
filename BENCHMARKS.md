# StreamGuard AI benchmark history

Append new measurements in run order. Preserve previous entries and linked reports. Record the code revision, dataset revision and selection, hardware, environment, configuration, timing boundaries, sample counts, failures, results and limitations. Compare matched workloads only. Record regressions and identify any correction as a new entry.

## Historical development runs

| Phase | Workload and method | Recorded result | Interpretation |
| --- | --- | --- | --- |
| 1 | Manual YouTube window preview, native resolution | About 30 FPS, 1.93 ms processing | User observation before OCR. Fullscreen unverified. |
| 2.2 | Synthetic 720p video, CUDA, 30 FPS input, 6 Hz target, 2 s delay | Strict 5.9 and Smooth 30.0 unique FPS | Headless playback. Six of twelve displayed flash frames leaked in Smooth. |
| 2.3 → 2.4 | Matched 360-frame stress replay on CUDA at 720p, 6 Hz, 2 s delay | Strict 5.75 → 4.92 FPS, Smooth 30.00 → 28.08 FPS | Throughput regressed. Exposed releases fell from 22/69 to 1/59 and 134/360 to 18/337 respectively. |
| 2.4 → 2.4.1 | Matched 1,800 × 280 synthetic line replay, CUDA, six-pixel padding | Exposed releases fell from 30/47 to 1/47 Strict and 37/58 to 1/58 Smooth | The earlier version lacked UserID support. These brief runs do not establish live FPS. |

[Original development log](PROGRESS.md) retains the hardware notes, exact protocols, earlier comparisons and negative findings.

## Frozen reference before Phase 4.2.2

The application baseline is `3513e87`. Dataset tooling is `4f0ed44`, scoring is `087abf8` and diagnostics are `cc1fbc3`. The combined checkpoint contains the same application code. These IDs identify the committed implementations of the earlier local experiments.

- **Environment.** Windows x64, Python 3.13.2, Core i7-12700H, 16 GB RAM, RTX 3060 Laptop GPU with 6 GB VRAM, CUDA Toolkit 12.8 and cuDNN 9.10.2.21. RapidOCR 3.6.0 with ONNX Runtime GPU 1.24.4. Both OCR sessions used CUDA.
- **Dataset.** [WebPII preparation](evaluation/README.md) at revision `cdf0550c6c11b111590a0014295ec7361e734b39`. Full eligible test manifest SHA-256 `79e4d01a8aa58d3b5abbfa0887a3924e805defc9eb5fcb6a1a566179945b4ea0`. There are 1,646 independent scans from 551 related source pages, 1,925 supported boxes and 52 reviewed negatives from three Amazon layouts.
- **Settings.** Native screenshots, 1,280 detector limit, confidence 0.5, context threshold 4, default categories, no custom keywords or fixed regions, six pixels of mask padding. No cross-image cache, tracking or editing history. Independent images cannot measure temporal safety.

### Phase 4.2 · Official localization and coverage

| Metric | Reference |
| --- | ---: |
| Successful / failed images | 1,646 / 0 |
| TP / FP / FN at IoU 0.50 | 1,143 / 619 / 782 |
| Micro precision / recall / F1 | 64.87% / 59.38% / 62.00% |
| Mean matched IoU | 73.35% |
| Mean box coverage / boxes at least 95% covered | 65.01% / 865 of 1,925 |
| Zero box coverage / negative images with masks | 252 / 0 of 52 |
| Mean / P95 scan latency | 556.79 / 941.45 ms |
| Mean processing per image / total evaluation | 560.37 ms / 972.24 s |

[Official protocol and full threshold tables](evaluation/ACCURACY.md) use one-to-one unpadded polygon matching and padded mask unions. Model construction is excluded from scan latency. Predictions do not carry category labels.

### Phase 4.2.1 · Diagnostic study

[Failure report](evaluation/FAILURES.md) reproduced all 854 replayed polygon sets. Contrast-based foreground estimates found 1,607 fully covered, four partially covered and 314 completely uncovered values. Pooled foreground coverage was 87.67%. These estimates use an independent contrast map inside annotated boxes and cannot prove privacy or replace official IoU scores.

A seeded 128-image subset averaged 567.12 ms in the original run and 635.51 ms during instrumented replay. Recognition consumed 416.50 ms (65.5%) of replay scan time. Different runtime load and instrumentation prevent attributing this difference to an application change.

### Preserving the reference

The original predictions SHA-256 is `ffe827a8d26ecd1089117dcf2007a4b6990edf141f5bdcfde52e5cf9ad36bb78`. The audit requires those exact predictions and the original CSVs. On the development machine, verified copies of the non-image results are under `outputs/baselines/cc1fbc3/`. Local data and reports stay outside Git. Keep new runs separate because the current scripts use fixed output paths. Append future comparisons here and identify any independent validation set separately.

## 2026-12-23 · Phase 4.2.2 matched development run

Baseline `f78c3c2` → production rules `fdd7301`. The WebPII failures informed these changes. This comparison measures development-set behavior only. Same pinned manifest, hardware, CUDA providers, production defaults, six-pixel padding, [matching protocol](evaluation/ACCURACY.md) and [foreground estimate](evaluation/FAILURES.md) as above. Both runs processed all 1,646 images without errors. New outputs are local under `outputs/webpii-4.2.2/`. Predictions SHA-256 `ffeee5c0aed5cdb7ffa7058ee32f309748508a298e7f3088e5218b0ce8c8f2e5`.

| IoU | TP / FP / FN after | Micro precision before → after | Recall | F1 | Phone recall | Email recall | Card recall |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.30 | 1,322 / 593 / 603 | 73.61 → 69.03% | 67.38 → 68.68% | 70.36 → 68.85% | 57.60 → 59.36% | 94.56 → 94.56% | 100 → 100% |
| 0.50 | 1,143 / 772 / 782 | 64.87 → 59.69% | 59.38 → 59.38% | 62.00 → 59.53% | 54.38 → 54.38% | 70.45 → 70.45% | 92 → 92% |
| 0.75 | 658 / 1,257 / 1,267 | 37.34 → 34.36% | 34.18 → 34.18% | 35.69 → 34.27% | 42.26 → 42.26% | 13 → 13% | 0 → 0% |

| Metric | Before | After |
| --- | ---: | ---: |
| Estimated foreground full / partial / zero | 1,607 / 4 / 314 | 1,910 / 4 / 11 |
| Pooled estimated foreground coverage | 87.67% | 99.30% |
| Reviewed ordinary-text masks | 150 | 0 |
| Mean box coverage | 65.01% | 68.62% |
| Boxes at least 95% covered | 865 | 865 |
| Outside target pixels including ignored areas | 2,490,597 | 2,509,974 |
| Excess pixels excluding ignored areas | 2,353,217 | 2,307,649 |
| Excess share of masked pixels | 35.29% | 30.63% |
| Ignored predictions | 14 | 60 |
| Reviewed negatives with masks | 0/52 | 0/52 |
| Mean / P95 scan latency (ms) | 556.79 / 941.45 | 644.26 / 1,252.21 |
| Mean processing (ms) / total time (s) | 560.37 / 972.24 | 648.22 / 1,121.23 |

All estimated strokes were covered for 303/308 previously missed phones (98.38%). No target lost estimated coverage or an IoU 0.50 match. Only 25 recovered masks met IoU 0.30 and none met 0.50 against the surrounding input fields. At 0.50 the 303 additional low-IoU predictions outweighed 150 removed ordinary masks, increasing FP by 153. No masks were enlarged to fit fields. The additional ignored predictions are excluded by the original rules and have no confirmed correctness label.

Both latency figures worsened. A CPU baseline self-check overlapped the early part of the new run, and machine load was uncontrolled. The timing difference cannot be attributed to the matcher alone. Estimated strokes, correlated pages and the 52 negatives from three layouts limit interpretation. No temporal or independent generalization claim follows.

## 2026-12-24 · Phase 4.2.3 matched development run

Compared production `99b0e31` with `c48aaee` on the pinned WebPII selection, Windows hardware, CUDA detection and recognition, default settings and scorer described above. Both processed 1,646/1,646 images with no failures. The candidate ran first, followed by the baseline in a new process, without concurrent diagnostic workloads. The replay reproduced the archived polygons for all 1,646 images. Use the fresh replay for latency because the historical run overlapped diagnostics. One run per version cannot isolate causes of timing changes.

| IoU | TP / FP / FN after | Micro precision before → after | Recall | F1 |
| --- | --- | --- | --- | --- |
| 0.30 | 1,333 / 593 / 592 | 69.03 → 69.21% | 68.68 → 69.25% | 68.85 → 69.23% |
| 0.50 | 1,187 / 739 / 738 | 59.69 → 61.63% | 59.38 → 61.66% | 59.53 → 61.65% |
| 0.75 | 691 / 1,235 / 1,234 | 34.36 → 35.88% | 34.18 → 35.90% | 34.27 → 35.89% |

| Metric | 4.2.2 replay | 4.2.3 |
| --- | ---: | ---: |
| Phone / email / card recall at 0.50 | 54.38 / 70.45 / 92.00% | 54.38 / 80.85 / 92.00% |
| Estimated foreground full / partial / zero | 1,910 / 4 / 11 | 1,925 / 0 / 0 |
| Pooled estimated foreground coverage | 99.30% | 100.00% |
| Reviewed ordinary-text false positives | 0 | 0 |
| Mean box coverage / boxes reaching 95% | 68.62% / 865 | 69.15% / 875 |
| Excess pixels / share of masked area | 2,307,649 / 30.63% | 2,165,018 / 29.15% |
| Ignored predictions / negative images masked | 60 / 0 of 52 | 64 / 0 of 52 |
| Mean / P95 scan latency | 500.46 / 847.17 ms | 506.39 / 901.91 ms |
| Mean processing / total evaluation | 503.69 ms / 871.20 s | 509.67 ms / 884.25 s |

The [paired check](evaluation/FAILURES.md) found 15 newly fully covered estimates, zero coverage regressions, 44 new primary matches and none lost. Mean scan time rose by 5.93 ms and P95 rose by 54.74 ms. Contrast estimates can omit real glyphs. The same correlated pages informed development, with only 52 reviewed negatives from three layouts. Independent testing, username data and video validation remain outstanding.

[Reproduction](evaluation/ACCURACY.md) uses isolated output directories. Prediction SHA-256 for `webpii-4.2.2-isolated` is `f5cdf63c486cc88d15e884cc991d3610893a99d26491a3bd463d2c69e6c4ebca`. For `webpii-4.2.3` it is `83f8a627b49887b604ab837a7292c5b5a3c0c74c8e1aaf632cfaa464e9c3e1d1`.
