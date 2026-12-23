# StreamGuard AI project plan

**Real-Time Sensitive Information Detection and Redaction Using Computer Vision.**

Build a local Windows preview and learn practical computer vision engineering through a reproducible portfolio project. Keep processing local, use pretrained models and avoid saving captured content or logging recognized text.

## Roadmap

| Stage | Scope | Status |
| --- | --- | --- |
| Phase 0 | Python environment and Git setup | Complete |
| Phase 1 | Window capture, native previews, scaling and frame metrics | Complete |
| Phase 2 through 2.4.1 | Local OCR, sensitive text matching, polygon redaction, delayed playback and tracking | Feature set frozen |
| Phase 3 | Code cleanup and repository organization | Implemented locally |
| Phase 4 | Formal evaluation and benchmarking | Planned |
| Phase 5 | Portfolio documentation and demonstration | Planned |
| Future scope | OBS integration and NSFW detection | Unscheduled |

Earlier plans placed visual classification and streaming before formal evaluation. This roadmap supersedes that sequence. Earlier development measurements remain in [PROGRESS.md](PROGRESS.md).

## Design decisions

- Windows Graphics Capture follows a selected window handle across title changes. Capture retains native BGRA pixels. OpenCV scales the redacted preview on the main thread.
- RapidOCR runs bundled PP-OCRv4 models through ONNX Runtime. Both detection and recognition can use CUDA or CPU. Text rules and user configuration determine which regions receive opaque masks.
- Strict playback releases inspected snapshots only. Smooth playback tracks masks between samples. Both use bounded storage, a configurable delay and blocking output on OCR failure.
- Python's standard unittest runner covers regressions. Synthetic replays stay separate from application code.

The development system used Windows x64, Python 3.13.2, Core i7-12700H, 16 GB RAM, RTX 3060 Laptop GPU with 6 GB VRAM and CUDA Toolkit 12.8. Results depend on hardware, window content and model accuracy. See [setup](README.md) and [usage](docs/USAGE.md).
