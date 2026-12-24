# StreamGuard AI known issues

All items below were open at the pre-optimization checkpoint. Severity reflects the impact on privacy, usability or evaluation validity. To close an item, record the fix revision and link a passing check and any measured trade-off. Keep the original evidence.

## Detection and redaction

| ID and issue | Severity | Status | Evidence | Proposed response | Verification |
| --- | --- | --- | --- | --- | --- |
| D1 · Domestic phones in forms | High | Reviewed cases recovered | [Audit](evaluation/FAILURES.md) found 308 uncovered ten-digit inputs with exact OCR above 0.99 confidence. Aligned labels in `fdd7301` recovered 303 by estimated coverage. | `99b0e31` accepts a linking verb in explicit phone labels. Check independent forms alongside order IDs and scores. | [Paired run](BENCHMARKS.md) recovered all five remaining values by estimated coverage. Primary phone recall stayed at 54.38%. |
| D2 · Parenthesis-only matches | Medium | Fixed for reviewed cases | [Audit](evaluation/FAILURES.md) traced 125 masks to help links and 25 to payment-brand wording. | `fdd7301` requires a digit for partial phone and card matches. Retain independent negative controls. | [Punctuation and first-digit tests](tests/test_phone_fields.py) passed. [Reviewed masks](BENCHMARKS.md) fell from 150 to zero. |
| D3 · Mask position and extent | High | Mitigated on reviewed layouts | Of 38 [extent misses](evaluation/FAILURES.md), 35 had full estimated coverage. Three and one matched email were partial. | `99b0e31` checks native line and word boundaries. Validate independent tilted and dense layouts. | [Paired run](BENCHMARKS.md) gained all 38 matches and recovered all four partial values. Excess area fell. |
| D4 · Missing OCR regions | High | Reviewed cases recovered | Six emails below neighbouring labels had no aligned region in the [audit](evaluation/FAILURES.md). | `99b0e31` selectively recognizes native crops. Check textured backgrounds, absent cues and latency. | All six gained full estimated coverage and primary matches. [Latency rose](BENCHMARKS.md). |
| D5 · Natural-language UserID | Medium | Implemented for explicit forms | Original [rule](streamguard/privacy.py) required a separator. WebPII has no supported UserID ground truth. | `99b0e31` accepts assignments and first-person handle declarations. Alphabetic conversational handles remain ambiguous. | [Synthetic tests](tests/test_email_recovery.py) cover declarations, mentions, ordinary names and category controls. Real-layout validation pending. |

## Video and performance

| ID and issue | Severity | Status | Evidence | Proposed response | Verification |
| --- | --- | --- | --- | --- | --- |
| V1 · Motion tracking drift | High | Open | [Phase 2.4 observations](PROGRESS.md) reported misplaced masks during rapid motion and occlusion. | Study anchor reliability, occlusion and cut handling. | Measure exposed frames and excess masking during pans, occlusion, scrolling and cuts. |
| V2 · Short-lived values | High | Open | [Phase 2.2 replay](PROGRESS.md) exposed six of twelve displayed flash frames in Smooth mode. | Evaluate sampling and delayed lookahead under transient changes. | Replay flashes at several durations and offsets. Count exposures and dropped frames separately. |
| V3 · Strict throughput | Medium | Open | [Stress replay](BENCHMARKS.md) fell from 5.75 to 4.92 unique FPS. Strict releases only inspected frames. | Profile the worker while preserving inspection guarantees. | Repeat matched native video and live checks, including delay and unique FPS. |
| P1 · Recognition latency | High | Partially mitigated | [Earlier profile](evaluation/FAILURES.md) measured 416.50 ms in recognition. After `021eef9`, recognition still averaged 359.58 ms on a different 12-page profile. | Preserve exact reuse and batching. Validate the RapidOCR 3.6 projection and decoder hooks again before any library upgrade. | [Matched CUDA results](BENCHMARKS.md) show identical polygons, 405.97 ms mean and 698.45 ms P95. Both latency goals remain open. CPU smoke only. |

## Evaluation validity

| ID and issue | Severity | Status | Evidence | Proposed response | Verification |
| --- | --- | --- | --- | --- | --- |
| E1 · Limited negative diversity | High | Open | All 52 [reviewed negatives](evaluation/README.md) come from three Amazon layouts. | Obtain independently reviewed negatives from documents, games and other interfaces. | Publish per-domain counts and unexpected mask rates separately. |
| E2 · Box IoU versus foreground coverage | High | Open | [Audit](evaluation/FAILURES.md) found 465 IoU misses with full estimated stroke coverage. Conversely, 62 boxes had overlap without estimated stroke coverage. | Add manually validated text boundaries alongside the official benchmark. | Compare both methods on an independent labelled sample. Report disagreements and retain the original denominator. |

## Phase 4.2.5 · Independent evidence

E1 and E2 remain open. [ScreenLeak](evaluation/SCREENLEAK.md) adds five sparse clean screens and tight rectangles without glyph labels.

| Issue | Severity | Status | Evidence | Proposed action | Verification |
|---|---|---|---|---|---|
| Independent screenshot misses | High | Open | One Outlook email and one phone had zero overlap. | Investigate on separate synthetic mail fixtures after the freeze. | Check both box and visible text coverage on fresh data. |
| Terminal excess masks | Medium | Open | 11 unmatched predictions across five Terminal screens at IoU 0.50. | Review title and prompt annotations independently. | Count false alarms on new clean terminal fixtures. |

## Phase 4.3 · Temporal evidence

[V1–V3 remain open](evaluation/TEMPORAL.md). Three Smooth rotation releases lost foreground pixels under propagated masks. All three single-frame flashes escaped Smooth OCR, while Strict omitted two. Strict averaged 9.85 releases/s with 3.97 visual changes/s. No live throughput or general safety claim follows from this synthetic replay.

## Phase 4.4 · Performance limits

[P1 and V3 remain open](evaluation/PERFORMANCE.md#phase-44--performance-and-resource-benchmarking). Dense scrolling reduced 720p CUDA Strict delivery to 3.08 FPS and Smooth to 17.33 FPS. Smooth hit its queue limit on 2,796 of 9,000 sustained samples. CPU Strict and Smooth recorded 6.03 and 3.57 seconds of freezes in separate 12-second trials. Verify real Windows capture separately before drawing live performance conclusions.

## Phase 4.5 · Interpretation

The [consolidated report](evaluation/RESULTS.md) retains the open privacy, throughput and validation risks. P1’s earlier CPU smoke check is supplemented by two short Phase 4.4 CPU trials. Those single runs do not establish sustained CPU performance. No issue was closed by consolidation.
