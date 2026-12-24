# Phase 4.2.1 · Local WebPII failure audit

[Phase 4.2](ACCURACY.md) remains the official benchmark. This audit uses its exact IoU 0.50 assignment and its predictions, including padding for privacy coverage. The analysis does not change matching or compute a replacement F1.

## Findings at IoU 0.50

All 854 replayed screenshots reproduced the original polygons, including every one of the 784 pages with an error. The official result remains 1,143 TP, 619 FP and 782 FN (62.00% F1). The categories below describe the primary evidence. Several factors can coexist.

| Unmatched target | Overall | Phone (651) | Email (125) | Card (6) |
| --- | ---: | ---: | ---: | ---: |
| Field whitespace | 430 (55.0%) | 343 (52.7%) | 81 (64.8%) | 6 (100%) |
| Bare number rejected | 308 (39.4%) | 308 (47.3%) | 0 | 0 |
| Position or extent | 38 (4.9%) | 0 | 38 (30.4%) | 0 |
| No aligned OCR region | 6 (0.8%) | 0 | 6 (4.8%) | 0 |

No misses were attributed primarily to low confidence, transcription alone, another pattern rejection or a confirmed annotation error. This does not rule out recognition issues contributing to partial masks. All six completely missed emails had a detected region on the preceding line grazing the address without covering most of it.

| Unmatched prediction | Count | Share |
| --- | ---: | ---: |
| Sensitive strokes touched, insufficient IoU | 432 | 69.8% |
| Ordinary text or punctuation | 150 | 24.2% |
| Oversized over sensitive text | 35 | 5.7% |
| Two fragments over one email | 2 | 0.3% |

No unlinked masks remained after template review. The partial-field expression accepts an opening parenthesis immediately after a phone or card label. A standalone test reproduced this with fictional help and brand wording. The 125 phone help-link and 25 payment-brand examples all matched six reviewed patches. No new missing annotation was confirmed.

### Independent estimates and phone comparison

Estimated contrast pixels were fully covered for 1,607/1,925 targets, partially for four emails and untouched for 314 values (308 phones, six emails). Of 782 official misses, 465 had full estimated coverage, including 343 phones, 116 emails and six cards. Pooled contrast coverage was 87.67%. In 62 fields a mask touched the annotation without touching estimated text. One matched email still had partial coverage.

Reviewed native crops beside contrast maps across all three categories, both element types, matches and misses, including all four partially covered emails and all six completely missed emails. Also reviewed the six ordinary-text patch patterns. These checks were purposive samples, not an independent character-level annotation study.

All 1,427 phones were complete ten-digit strings without prefixes, spaces, hyphens or parentheses. Comparisons by country code, international format and actual partial entry are unavailable. Form state alone cannot establish partial typing. The production standalone pattern accepted 774 strings and rejected 653. Among the latter, 345 still received full estimated coverage. The 308 uncovered phone inputs all had exact accepted OCR readings with minimum confidence 0.99733. None matched the standalone rule. The matcher uses same-line context, so an above-field label may not help. Do not infer a country from the digits.

| Phone group | IoU hits / targets | Estimated completely missed |
| --- | ---: | ---: |
| Input | 30/681 | 308 |
| Ordinary text | 746/746 | 0 |
| Estimated glyph height 9 px | 551/1,202 | 308 |
| Estimated glyph height 10 px | 225/225 | 0 |
| Page below 1,000 px high | 443/662 | 120 |
| Page 1,000–1,499 px high | 333/690 | 152 |
| Page at least 1,500 px high | 0/75 | 36 |

All screenshots were 1,280 pixels wide. Glyph height is a proxy, not a font point size. The 10 px group contains no input fields. Layout, text size, source variants and resolution are confounded.

### Performance and priorities

The original mean was 556.79 ms across all images and 567.12 ms on the same 128-image subset used for profiling. CUDA replay averaged 635.51 ms, including 416.50 ms recognition (65.5%), 107.92 ms detection and cropping, 105.73 ms character geometry, 3.18 ms privacy rules, 0.88 ms preprocessing, 0.27 ms polygon projection and 1.02 ms other overhead. Rendering added 1.60 ms. The higher replay mean cannot be attributed to a single cause.

1. **High impact, medium effort.** Evaluate strong above-field context for domestic phones with negative controls for product IDs and orders. Avoid globally accepting every ten-digit sequence.
2. **High impact, low effort.** Test guarding parenthesis-only matches against help links and brand text while preserving actual partial phone protection.
3. **High measurement impact, medium effort.** Independently annotate glyphs on varied form layouts. Keep the original localization benchmark alongside this measure.
4. **Medium impact, medium effort.** Inspect tightly stacked email rows and merged character spans on separate development pages.
5. **Performance priority, medium effort.** Profile recognition batches and crop reuse before spending time on inexpensive pattern operations.

## Reproduce

This historical audit is pinned to the original predictions file, including its timings. That local artifact is intentionally excluded from Git. A fresh clone can read the published findings and run the diagnostic tests. To reproduce the exact report, use the archived original predictions and CSVs in an isolated workspace. For a different prediction digest, perform a separate review and version the findings. Do not relabel a new run as the original audit.

From the project root, with the original local WebPII shards, manifest and Phase 4.2 files in place, run the following in PowerShell. Do not rerun the baseline to reproduce this audit.

```powershell
.\.venv\Scripts\python.exe evaluation/trace_failures.py
.\.venv\Scripts\python.exe evaluation/inspect_masks.py
.\.venv\Scripts\python.exe evaluation/failure_analysis.py
.\.venv\Scripts\python.exe -m unittest discover -s evaluation
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

The trace can take several minutes. Rerun only the third command to rebuild the reports from existing diagnostics. All new artifacts are under the ignored `outputs/webpii-4.2.1/` folder. Keep screenshots and visualizations local. The original predictions file has SHA-256 `ffe827a8d26ecd1089117dcf2007a4b6990edf141f5bdcfde52e5cf9ad36bb78`.

- `trace_failures.py` observes production calls during an independent replay and writes `trace.jsonl`. The file contains timing, geometry and comparison flags. OCR strings and ground-truth values are compared in memory only.
- `inspect_masks.py` derives foreground pixels from native image crops, verifies matched IoU against each baseline box and writes `geometry.jsonl`.
- `failure_analysis.py` builds the per-target and unmatched-prediction CSVs, stage timings, JSON summary, two SVG distributions, example panels and Markdown report.
- `test_failure_analysis.py` checks foreground estimation and diagnostic decision rules on small artificial examples.

## How evidence is assigned

The audit replays every image with a false positive or false negative plus a simple random sample of 128 manifest images using seed 42. Overlap is replayed once. The production cache is cleared per screenshot. Temporary wrappers in the diagnostic process record native detector coordinates before blank-line and confidence filtering, plus recognition results. No threshold changes are made. Each screenshot is checked against its saved polygons. Replay-dependent attribution is withheld on mismatches.

### Independent text estimate

Within each annotated crop, take the median grayscale background and count pixels differing by at least 45 levels. Input outlines are excluded by cropping three pixels horizontally and two vertically from each side. The comparison uses absolute contrast so light text on a dark background also works. Reject weak or implausible crops (less than 45% near-background pixels, fewer than 25 foreground pixels, foreground below 20 × 5 pixels or a nearly solid horizontal rule). These diagnostics never use mask location to find text.

The tight foreground bounds and glyph-height proxy use only that contrast map. The saved production polygon union with six pixels of padding is intersected with the estimated foreground. Full means every estimated foreground pixel is covered, partial means some but not all, and zero means none. This is not a legibility test. Borders, icons, antialiasing, crop truncation and low contrast can bias estimates. Pixel-weighted coverage weights large values more heavily than the mean of individual coverage fractions.

### One primary reason per missed target

1. If all estimated strokes are covered inside a form field and their tight enclosing rectangle occupies at most half the annotation, classify the miss as field whitespace. Other misses with some estimated coverage are position or extent errors. These describe geometry and can coexist with OCR errors.
2. For zero estimated coverage, retain detector regions bounding at least half the estimated text rectangle. No such region is a detection-stage candidate. A rejected exact reading supports a confidence explanation. A single blank reading or close but incorrect reading (sequence similarity at least 0.60) suggests recognition error. Mixed evidence remains uncertain.
3. For accepted exact readings, compare normalized digits or case-insensitive email strings without spaces. A phone value that the production standalone matcher rejects goes into the unsupported standalone bucket. Explicit context can still trigger detection elsewhere. Other exact rejected readings go into pattern/context. No annotation error is assigned without direct evidence.

### One primary reason per unmatched prediction

Link a prediction to the target whose estimated strokes it covers most. Multiple predictions touching the same strokes are grouped as fragmentation candidates. A single prediction with raw raster area greater than twice the linked target area is oversized. Other predictions touching sensitive strokes are low-IoU detections. These links do not assert predicted classes. For the remaining masks, six manually reviewed, pixel-identical UI patches distinguish ordinary help text and payment-brand wording. Unknown templates are left uncertain. None of these decisions removes a baseline FP. Unsupported card brand text is not a supported number. No missing annotation was inferred from a mask alone.

### Timing interpretation

The random sample is independent of failure status. Stage timings are wall times on a fresh replay, so they should not be added to the old run. Preprocessing includes conversion inside scan and RapidOCR resizing. Detection includes cropping. Recognition includes batch preparation and decoding. Character geometry covers RapidOCR coordinate generation. Privacy rules include line grouping, matching and other detector bookkeeping, excluding timed polygon projection. Other scan overhead includes coordinate mapping, filtering and library work. Mask rendering is timed separately. Wrapper overhead, hardware load and startup effects limit comparisons.

## Phase 4.2.2 paired comparison

[compare_phones.py](compare_phones.py) compares a complete [new run](ACCURACY.md) to the frozen geometry. It verifies the baseline digest, manifest order, decoded images, category, target box, estimated foreground bounds and pixel count. It repeats the same foreground and false-positive checks, including the six reviewed ordinary-text templates. A mask with no known template and no overlap with estimated strokes remains uncertain. A template count cannot measure all possible ordinary-text false alarms.

The original 308 phones with zero estimated coverage form a fixed cohort. Recovery requires covering every estimated foreground pixel. Lost full coverage, any decrease in estimated covered pixels per target, and lost IoU 0.50 matches are separate regression checks. No minimum box IoU is required for foreground recovery. Comparing the archived run to itself reproduced all 1,925 targets, 308 missed phones and 150 ordinary-text masks with zero transitions. These are development-set checks because this audit informed the rules.

In the [matched run](../BENCHMARKS.md), five phone values and six emails had zero estimated coverage. Diagnostic replay of the five phone cases showed an aligned numeric box beside a multiword mobile phone label with extra OCR characters. The spatial matcher returned unknown for each label. Four emails remained partially covered. At 0.50 the unmatched predictions comprised 735 sensitive low-IoU masks, 35 oversized masks and two fragments. None matched the reviewed ordinary-text templates or remained unclassified. Fully covered estimates among localization misses rose from 465 to 768.

## Phase 4.2.3 · Follow-up on remaining misses

On the original 38 position or extent failures, 35 values already had full estimated coverage. Tall polygons often included adjacent line space. Three were partial, and another partial email passed IoU 0.50. Replays showed a space splitting a local part, OCR boxes starting inside the value, and overlapping lines with unreliable character alignment. All six total email misses were on 2,932-pixel-tall pages. The preceding line's OCR box grazed the next line. Recognition of isolated native words succeeded. This supports a detection and segmentation problem, but does not isolate the effect of resolution from line spacing.

[Email recovery](../streamguard/email_recovery.py) checks native rows and columns for whitespace near email cues on substantially downscaled screens. A complete email reading at the configured confidence can supply a missing polygon. With one clear overlapping mask, the measured band sets its vertical extent while retaining the wider horizontal limits. No form bounds or benchmark coordinates enter detection. Missing cues, textured backgrounds, close spacing, tilted lines, the four-crop cap and incorrect recognition can defeat recovery.

All 38 extent cases and six missing regions gained IoU 0.50 matches. Four partial and six missed emails gained full estimated coverage. Five phone labels used a linking verb joined to the preceding word. Accepting this construction restored estimated coverage without a new primary match for these wide inputs. No target lost estimated coverage. Of 739 unmatched predictions, 738 touched sensitive strokes at insufficient IoU and one was a fragment. There were no oversized or reviewed ordinary-text cases under the original diagnostic rules. Four additional ignored predictions were outside the primary count. See [timing and caveats](../BENCHMARKS.md).
