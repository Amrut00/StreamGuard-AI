# StreamGuard AI

**Real-Time Sensitive Information Detection and Redaction Using Computer Vision.**

StreamGuard AI previews a selected Windows application and hides sensitive text locally. It combines Windows Graphics Capture, RapidOCR, ONNX Runtime and OpenCV. No cloud OCR service or recording is required.

**Phase 4.4 · [Performance and resource benchmarks](evaluation/PERFORMANCE.md#phase-44--performance-and-resource-benchmarking). Experimental and unsafe for live broadcasting.** OCR can miss text in either mode. Use fictional data for testing.

For local playback demos, 720p CUDA Smooth delivered 30 FPS on synthetic motion and 17.33 FPS on dense scrolling pages. In [temporal testing](evaluation/TEMPORAL.md), Smooth exposed all three single-frame flashes. Strict displayed only one of those flashes and masked it. See also the [independent screenshot validation](evaluation/SCREENLEAK.md).

## Run on Windows

Use a 64-bit Windows desktop with Python 3.13.2. Run PowerShell from the repository root. On a fresh clone, create the virtual environment once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

The six direct dependencies are pinned to the tested versions. Transitive dependencies can vary. Use the GUI OpenCV package and only one ONNX Runtime distribution. The pinned GPU build also runs on CPU. Avoid installing CPU-only `onnxruntime` alongside it. If migrating from an older environment, use a fresh virtual environment.

For GPU inference, the tested setup used an RTX 3060 Laptop GPU, NVIDIA driver 580.88, CUDA Toolkit 12.8 with DLLs available to Windows, and virtual-environment cuDNN 9.10.2.21. The requirements include cuDNN. Use `--device cpu` to force CPU, `--device cuda` to require CUDA for both models, or `--device auto` to allow CPU fallback during startup.

Open one restored Notepad window. Type `Phone: 9000000001. Mail: demo@example.org. UserID: demo_user123`. Run one command at a time. Focus the preview and press **Q** or **Esc** to exit.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --mode strict
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --mode smooth
.\.venv\Scripts\python.exe preview.py --help
```

Omitting `--privacy` disables OCR. Both privacy modes default to a two-second delay and three scans per second.

| Mode | Playback | Main limitation |
| --- | --- | --- |
| Strict (default) | Releases only inspected frames and holds the last processed image when needed | Slow OCR makes playback choppy. Inspection can still miss a value. |
| Smooth | Tracks masks across buffered frames between OCR samples | Brief values, movement and scene changes can escape masking. |

The matcher handles email, Indian and international phone patterns, payment cards, Indian PAN, labelled UserIDs and custom phrases. Character positions guide opaque polygon masks. Uncertain alignment can hide whole lines. Fixed regions can protect predictable fields. A failed OCR worker blocks playback. Minimized and protected windows may freeze or appear black.

Use [fictional settings](config/privacy.example.json) with `--config config/privacy.example.json`. For private settings, use an ignored `privacy.json`. See the [usage guide](docs/USAGE.md) for configuration, tracking, memory limits, resolutions and all benchmark commands.

## Repository map

| Path | Purpose |
| --- | --- |
| `preview.py` | Launch the application from the repository root. |
| `streamguard/capture.py`, `preview.py` | Select a window, copy native frames, scale the preview and display metrics. |
| `streamguard/ocr.py`, `recognition.py` | Run the background OCR worker and reuse exact recognition crops in memory. |
| `streamguard/privacy.py`, `geometry.py` | Validate settings, match sensitive spans and project masks onto original pixels. |
| `streamguard/timeline.py`, `tracking.py` | Bound delayed playback, match moving regions and check later scans for earlier partial entries. |
| `benchmarks/` | Synthetic OCR checks, privacy and video replays, and shared resource sampling. The four root scripts keep existing commands working. |
| `tests/` | Automated regression tests using fictional inputs. |
| `evaluation/` | [Prepare WebPII](evaluation/README.md), [evaluate redaction](evaluation/ACCURACY.md) and [inspect failures](evaluation/FAILURES.md). |
| `config/`, `docs/` | Public example configuration and detailed usage instructions. |

## Verify locally

Install the [evaluation requirements](evaluation/requirements.txt) in the project environment for diagnostic tests and WebPII scripts. The test suites do not download WebPII.

```powershell
.\.venv\Scripts\python.exe -m pip install -r evaluation/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m unittest discover -s evaluation -v
.\.venv\Scripts\python.exe evaluate_ocr.py
.\.venv\Scripts\python.exe benchmark_ocr.py --device cpu
.\.venv\Scripts\python.exe benchmark_privacy.py --mode strict --device cuda
.\.venv\Scripts\python.exe video_benchmark.py --mode smooth --device cuda
```

The replays use generated images. Their results do not establish live privacy accuracy. See [historical results and limitations](PROGRESS.md).

## Project tracking

The [WebPII development comparison](BENCHMARKS.md) found full estimated foreground coverage for the remaining six missed emails, four partial emails and five missed phones. Localization F1 at IoU 0.50 rose from 59.53% to 61.65%. Scan latency increased. The foreground estimate measures contrast inside annotated boxes. It cannot establish legibility, independent accuracy or live privacy. Explicit username declarations have synthetic tests only.

The [matched performance comparison](evaluation/PERFORMANCE.md) measured a mean CUDA scan time of 405.97 ms versus 486.99 ms with identical polygons on 1,646 images. Short flashes still escaped masking in Smooth mode. The [roadmap](PROJECT_PLAN.md) continues with the consolidated evaluation report. See [known issues](KNOWN_ISSUES.md) for unresolved risks and the [changelog](CHANGELOG.md) for completed milestones.
