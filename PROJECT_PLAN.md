# StreamGuard AI project plan

**Real-Time Sensitive Information Detection and Redaction Using Computer Vision.**

Build a local Windows preview and learn practical computer vision engineering through a reproducible portfolio project. Keep processing local, use pretrained models and avoid saving captured content or logging recognized text.

## Roadmap

| Stage | Scope | Status |
| --- | --- | --- |
| Phase 0 | Python environment and Git setup | Complete |
| Phase 1 | Window capture, native previews, scaling and frame metrics | Complete |
| Phase 2 through 2.4.1 | Local OCR, sensitive text matching, polygon redaction, delayed playback and tracking | Frozen baseline |
| Phase 3 | Code cleanup and repository organization | Complete |
| Phase 4.1–4.1.1 | [WebPII preparation and refinement](evaluation/README.md) | Complete |
| Phase 4.2 | [Formal detection and redaction evaluation](evaluation/ACCURACY.md) | Baseline recorded |
| Phase 4.2.1 | [Detailed failure analysis](evaluation/FAILURES.md) | Baseline recorded |
| Phase 4.2.2 | Contextual phone detection and false positive reduction | [Development comparison complete](BENCHMARKS.md) |
| Phase 4.2.3 | Mask positioning and remaining detection issues | [Development comparison complete](BENCHMARKS.md) |
| Phase 4.2.4 | OCR performance optimization | [Measured on CUDA](BENCHMARKS.md) |
| Phase 4.2.5 | Re-evaluation and independent validation | [Public sample complete](evaluation/SCREENLEAK.md) |
| Phase 4.3 | Video and temporal evaluation | [Matched replays complete](evaluation/TEMPORAL.md) |
| Phase 4.4 | Performance benchmarking | [Mixed and sustained runs complete](evaluation/PERFORMANCE.md#phase-44--performance-and-resource-benchmarking) |
| Phase 4.5 | Consolidated evaluation report | [Complete](evaluation/RESULTS.md) |
| Phase 5 | Portfolio documentation and demonstration | Next |
| Future scope | OBS integration and NSFW detection | Unscheduled |

Use the [issue register](KNOWN_ISSUES.md) to select work and the [benchmark history](BENCHMARKS.md) for comparisons. Develop changes on separate fixtures. Keep WebPII development results separate from independent validation.

## Design decisions

- Windows Graphics Capture follows a selected window handle across title changes. Capture retains native BGRA pixels. OpenCV scales the redacted preview on the main thread.
- RapidOCR runs bundled PP-OCRv4 models through ONNX Runtime. Both detection and recognition can use CUDA or CPU. Text rules and user configuration determine which regions receive opaque masks.
- Strict playback releases inspected snapshots only. Smooth playback tracks masks between samples. Both use bounded storage, a configurable delay and blocking output on OCR failure.
- Python's standard unittest runner covers regressions. Synthetic replays stay separate from application code.

The development system used Windows x64, Python 3.13.2, Core i7-12700H, 16 GB RAM, RTX 3060 Laptop GPU with 6 GB VRAM and CUDA Toolkit 12.8. Results depend on hardware, window content and model accuracy. See [setup](README.md) and [usage](docs/USAGE.md).
