# Using StreamGuard AI

Follow the [Windows setup](README.md#quick-start) first. Run these commands from the repository root in PowerShell.

## Select a window

Choose a unique part of a visible window title. If several windows match, use a longer title fragment. Keep the window restored. Minimized or protected windows can freeze or appear black.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --mode strict
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --mode smooth --resolution 720p --fps 30 --ocr-hz 10 --delay 2
.\.venv\Scripts\python.exe preview.py --help
```

Run one command at a time. Focus the preview and press **Q** or **Esc** to stop. Without `--privacy`, OCR is off. With `--privacy`, playback defaults to Smooth. It targets 30 FPS and can miss brief text between scans. Use `--mode strict` for inspected frames only.

## Choose a device

The tested environment used 64-bit Python 3.13.2. The pinned ONNX Runtime GPU package also supports CPU inference. Install only one ONNX Runtime distribution in the virtual environment.

- `--device auto` attempts CUDA and allows CPU fallback during startup.
- `--device cpu` forces CPU inference.
- `--device cuda` requires CUDA for detection and recognition. The tested setup used an RTX 3060 Laptop GPU, driver 580.88, CUDA Toolkit 12.8 with its DLLs available to Windows, and cuDNN 9.10.2.21 from the requirements file.

If setup fails, run `.\.venv\Scripts\python.exe -m pip check`. Try CPU mode to isolate GPU setup problems.

## Adjust playback and masking

| Option | Default | Effect |
| --- | --- | --- |
| `--resolution` | native | Preview size. Also accepts 720p or 1080p. |
| `--fps` | 30 | Requested frame limit, 30 or 60. Static content can yield zero new frames. |
| `--ocr-hz` | 3 | Requested scans per second. Actual throughput depends on text density and hardware. |
| `--delay` | 2 | Minimum buffer delay in seconds, from 0 to 30. |
| `--buffer-mib` | 1024 | Frame buffer budget in MiB. |
| `--ocr-side` | 1280 | Detector long-side limit in pixels. |
| `--confidence` | 0.5 | Minimum OCR confidence. A higher value can miss text. |
| `--context-threshold` | 4 | Evidence required for ambiguous values, from 3 to 5. |
| `--padding` | 6 | Extra native pixels around detected text. |
| `--benchmark` | Off | Run for 1–600 seconds and report preview measurements. |

## Private settings

Save the example below as `privacy.json` in the project root. Git ignores this file. Keep real keywords out of shared examples.

```json
{
  "keywords": ["Project Orchid", "internal only"],
  "regions": [[0.75, 0.0, 1.0, 0.12]],
  "categories": ["email", "india", "international", "card", "pan", "keywords", "userid"]
}
```

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy --config privacy.json
```

Each rectangle uses fractions of the window width and height in left, top, right, bottom order. This example covers the rightmost quarter of the top 12% of the window. Fixed masks apply even when OCR is off. Omit `categories` to enable all categories. Restart the preview after changing the file.

## Limitations

An OCR worker failure blocks output. Recognition mistakes can still leave sensitive text visible. Slow typing can outlast the delay, and tracked masks can drift during rapid movement. Use the preview only for local demonstrations with fictional data.
