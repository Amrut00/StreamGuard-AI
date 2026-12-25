# StreamGuard AI

StreamGuard AI captures one Windows application and hides sensitive text in a delayed local preview. It uses RapidOCR and ONNX Runtime to read text, then applies opaque masks with OpenCV. Processing runs locally on CPU or NVIDIA CUDA.

**Use fictional data for demos.** This experimental preview can miss brief or moving text. It does not change the original window or protect other capture software.

## Quick start

On Windows x64 with Python 3.13, open PowerShell in the project folder. Open a visible Notepad window and type `Email: demo@example.org`. Then run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe preview.py --window "Notepad" --privacy
```

Press **Q** or **Esc** in the preview to exit. Keep `--privacy` enabled for OCR redaction.

## How it works

The capture thread supplies native-resolution frames. A background worker reads text and checks patterns and nearby labels for emails, phone numbers, payment cards, Indian PANs, usernames and custom keywords. Character positions let the renderer mask individual values on the same line.

| Playback mode | What you see |
| --- | --- |
| Strict (`--mode strict`) | Only OCR-inspected frames. Slow scans can make the preview choppy. |
| Smooth (default with `--privacy`) | More frequent updates with masks tracked between scans. Short-lived values can slip through. |

Both modes use a two-second delay by default. The buffer lets later detections protect earlier frames before display.

[Usage and configuration](USAGE.md) · [Project history and measured results](PROGRESS.md)
