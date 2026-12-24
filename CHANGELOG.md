# StreamGuard AI changelog

Milestones are listed in implementation order. Append new entries with the date, phase, user-visible change and a link to evidence. See [progress](PROGRESS.md) for detailed engineering notes.

| Phase | Change | Checkpoint |
| --- | --- | --- |
| 0 | Set up the Python workspace and Git repository. | Initial setup |
| 1 | Added selected-window capture, native and scaled previews, frame limits and benchmark mode. | `9488299` |
| 2–2.4 | Added local OCR and redaction, CUDA support, delayed Strict and Smooth playback, polygon tracking and contextual detection. | `28fde8d` |
| 2.4.1 and 3 | Separated multiple sensitive values on a line and organized the application, benchmarks and tests into packages. | `3513e87` |
| 4.1–4.1.1 | Integrated WebPII and prepared a reproducible subset and deduplicated [full manifest](evaluation/README.md). | `4f0ed44` |
| 4.2 | Added one-to-one matching, mask coverage metrics, timing and [accuracy reports](evaluation/ACCURACY.md). | `087abf8` |
| 4.2.1 | Added [failure analysis](evaluation/FAILURES.md), foreground estimates and stage profiling. | `cc1fbc3` |

The post-4.2.1 checkpoint establishes the [milestone workflow](AGENTS.md), [issue register](KNOWN_ISSUES.md) and [benchmark register](BENCHMARKS.md). No detection or performance changes are included.

## 2026-12-23 · Phase 4.2.2

Added [aligned phone field detection](docs/USAGE.md) and competing identifier checks. Partial phone and card entries now require at least one recognized digit. Added [fictional form regressions](tests/test_phone_fields.py).

Added [named evaluation runs](evaluation/ACCURACY.md) and [paired foreground checks](evaluation/FAILURES.md). The [matched comparison](BENCHMARKS.md) records the gains in estimated protection and regressions in localization F1 and latency for `fdd7301` versus `f78c3c2`.

## 2026-12-23 · Phase 4.2.3

Added [selective email recovery](streamguard/email_recovery.py) for small text, explicit username declarations and phone fields with a linking verb. Added [regressions](tests/test_email_recovery.py) for separated values, missed lines and false alarms.

2026-12-24 · [Sequential CUDA comparison](BENCHMARKS.md) against `c48aaee` verified all 15 remaining estimated recoveries and recorded higher scan latency. The comparison tool now accepts a named baseline.

## 2026-12-24 · Phase 4.2.4

Deferred character projection until a partial mask needs it. Reused the winning recognition indices for confidence lookup. Added [equivalence tests](tests/test_recognition.py) for the pinned RapidOCR integration.

Added [stage and resource measurements](evaluation/PERFORMANCE.md) and playback counters. The [matched results](BENCHMARKS.md) preserve identical WebPII polygons, remaining latency limits and Smooth flash exposures.

## Phase 4.2.5 · Independent validation

Added a pinned, text-free [ScreenLeak manifest workflow](evaluation/SCREENLEAK.md) and annotation conversion tests.

Evaluated frozen production on the full public sample. Added a local scoring runner and a separate comparison with the WebPII development results.

## Phase 4.3 · Video and temporal privacy

Added a [matched synthetic replay and offline scorer](evaluation/TEMPORAL.md) for the frozen worker. Separates unique video, display holds, unshown events and pixel-level exposures.

Recorded six matched CUDA runs, including missed short events, tracking losses, held exposure and resource use. Production remains frozen.

## Phase 4.4 · Performance and resources

Added [sequential replay, resource sampling and offline reporting](evaluation/PERFORMANCE.md#phase-44--performance-and-resource-benchmarking) with separate warm-up, scan and playback measurements.

Recorded 720p and 1080p CUDA delivery, CPU comparisons and the five-minute Smooth stability run. No changes to the frozen pipeline.

## Phase 4.5 · Evaluation consolidation

Added seven publication charts in `docs/assets/` for detection, recall, estimated foreground, matched latency, throughput, resources and exposure. Only aggregate measurements are included.

Published the [consolidated evaluation report](evaluation/RESULTS.md) and linked it from the project overview. Preserved earlier measurements and documented differences between protocols.
