# StreamGuard AI known issues

All items below were open at the pre-optimization checkpoint. Severity reflects the impact on privacy, usability or evaluation validity. To close an item, record the fix revision and link a passing check and any measured trade-off. Keep the original evidence.

## Detection and redaction

| ID and issue | Severity | Status | Evidence | Proposed response | Verification |
| --- | --- | --- | --- | --- | --- |
| D1 · Domestic phones in forms | High | Mitigated, five remain | [Audit](evaluation/FAILURES.md) found 308 uncovered ten-digit inputs with exact OCR above 0.99 confidence. Aligned labels in `fdd7301` recovered 303 by estimated coverage. Five noisy labels remained unknown. | Check remaining label variants on independent forms alongside order IDs and scores. | [Form tests](tests/test_phone_fields.py) passed. [Matched run](BENCHMARKS.md) found no estimated coverage losses, unchanged primary recall and lower F1. Held-out checks pending. |
| D2 · Parenthesis-only matches | Medium | Fixed for reviewed cases | [Audit](evaluation/FAILURES.md) traced 125 masks to help links and 25 to payment-brand wording. | `fdd7301` requires a digit for partial phone and card matches. Retain independent negative controls. | [Punctuation and first-digit tests](tests/test_phone_fields.py) passed. [Reviewed masks](BENCHMARKS.md) fell from 150 to zero. |
| D3 · Mask position and extent | High | Open | [Audit](evaluation/FAILURES.md) assigned 38 email localization misses to position or extent. Some still had complete estimated coverage. | Inspect line merging, character boundaries and polygon projection. | Compare IoU, exposed strokes and excess area on proportional, tilted and dense layouts. |
| D4 · Missing OCR regions | High | Open | Six email values had no aligned OCR region. Only a neighbouring label grazed them in the [audit](evaluation/FAILURES.md). | Investigate closely spaced lines and detector resolution. | Check region alignment and end-to-end coverage on new stacked email examples, including latency cost. |
| D5 · Natural-language UserID | Medium | Open | The [production rule](streamguard/privacy.py) expects an explicit UserID label and separator. Conversational phrases lack dedicated support. No WebPII ground truth measures this. | Define supported phrases with strong context. | Test fictional phrases such as “my user ID is demo_user123” and ordinary prose controls. |

## Video and performance

| ID and issue | Severity | Status | Evidence | Proposed response | Verification |
| --- | --- | --- | --- | --- | --- |
| V1 · Motion tracking drift | High | Open | [Phase 2.4 observations](PROGRESS.md) reported misplaced masks during rapid motion and occlusion. | Study anchor reliability, occlusion and cut handling. | Measure exposed frames and excess masking during pans, occlusion, scrolling and cuts. |
| V2 · Short-lived values | High | Open | [Phase 2.2 replay](PROGRESS.md) exposed six of twelve displayed flash frames in Smooth mode. | Evaluate sampling and delayed lookahead under transient changes. | Replay flashes at several durations and offsets. Count exposures and dropped frames separately. |
| V3 · Strict throughput | Medium | Open | [Stress replay](BENCHMARKS.md) fell from 5.75 to 4.92 unique FPS. Strict releases only inspected frames. | Profile the worker while preserving inspection guarantees. | Repeat matched native video and live checks, including delay and unique FPS. |
| P1 · Recognition latency | High | Open | [Diagnostic profile](evaluation/FAILURES.md) measured 416.50 ms in recognition per scan on average. | Investigate crop volume, batching and safe exact reuse. | Compare stage times, P95, memory, recall and exposure under matched CPU and CUDA settings. |

## Evaluation validity

| ID and issue | Severity | Status | Evidence | Proposed response | Verification |
| --- | --- | --- | --- | --- | --- |
| E1 · Limited negative diversity | High | Open | All 52 [reviewed negatives](evaluation/README.md) come from three Amazon layouts. | Obtain independently reviewed negatives from documents, games and other interfaces. | Publish per-domain counts and unexpected mask rates separately. |
| E2 · Box IoU versus foreground coverage | High | Open | [Audit](evaluation/FAILURES.md) found 465 IoU misses with full estimated stroke coverage. Conversely, 62 boxes had overlap without estimated stroke coverage. | Add manually validated text boundaries alongside the official benchmark. | Compare both methods on an independent labelled sample. Report disagreements and retain the original denominator. |
