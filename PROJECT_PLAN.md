# StreamGuard AI project plan

Build a local Windows prototype that censors sensitive text and inappropriate visuals before OBS Studio broadcasts them. Learn AI engineering through implementation and report reproducible accuracy and performance results for a portfolio. Keep processing local with free pretrained models. No paid APIs, initial training, frontend, authentication, database, cloud service or installer.

## Development machine

Windows x64, Core i7-12700H, RTX 3060 Laptop GPU with 6 GB VRAM, 16 GB RAM, CUDA Toolkit 12.8 and Python 3.13.2. Verify each future package against the interpreter, drivers and GPU runtime before installation.

## Architecture and roadmap

1. **Screen capture.** Windows Graphics Capture delivers a selected window as NumPy BGRA pixels. Resize proportionally, pad to 720p and drop the alpha channel for OpenCV. Keep only the latest pending image in memory. Show uncensored output, FPS and processing time locally.
2. **Privacy detection.** PaddleOCR locates and reads text. Regex and user keywords identify emails, phone numbers and custom matches. Cover matching boxes and permanent user-defined regions with opaque black. Never log recognized sensitive text.
3. **Nudity detection.** Evaluate pretrained NudeNet with ONNX Runtime and CUDA where compatible. Tune confidence thresholds, cover the entire frame on a flag and evaluate game graphics separately.
4. **Unified pipeline.** Feed timestamped frames to parallel detectors using bounded queues. Match results to delayed frames, reduce flicker and handle overload or errors by blocking unsafe output. Never forward raw footage on failure.
5. **Streaming.** Expose only processed output to OBS, add emergency censorship and feature controls, document audio synchronization and test end to end.
6. **Evaluation.** Compare CPU and GPU where applicable. Measure FPS, inference latency, CPU/GPU/RAM use, precision, recall and missed exposures. Publish architecture, methods, limitations, a safe demo and verified resume results.

## Decisions and constraints

[windows-capture](https://pypi.org/project/windows-capture/) provides native event-driven window capture and a compatible Windows wheel. A window handle survives title changes. [MSS](https://pypi.org/project/mss/) is a simple cross-platform alternative for monitor regions, but tracking a moving window and excluding overlapping content would require extra work. No comparative speed claim is made.

Keep OpenCV on the main thread and skip excess updates before resizing. A single replaceable image prevents backlog. Use standard-library unittest for now and reconsider pytest as tests grow.

Initial targets are 1280×720 at 30 FPS with a configurable two-second delay in Phase 4. Later explore 1080p, higher rates and shorter delays. These are goals. Memory, GPU compatibility, model accuracy on games and real-time throughput require measurement. Protected or minimized sources may yield black or stale frames. Phase 1 has no privacy protection. Never persist captured content by default.
