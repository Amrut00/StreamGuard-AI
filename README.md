# StreamGuard AI

StreamGuard AI is a Python computer vision project that aims to detect and censor sensitive information and inappropriate visual content in real time during screen sharing and live streaming.

**Phase 1 — UNCENSORED development preview.** Use a harmless test window. Everything visible in the captured window may appear in the preview. Keep it off stream. No detection, censorship, recording or OBS integration is active.

## Local setup on Windows

Use 64-bit Windows with an interactive desktop and Python 3.13.2. From the repository root in PowerShell, use the existing virtual environment. On a fresh clone only, create it first with `python -m venv .venv`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Try the preview

Open one blank Notepad window and leave it restored. Run this command in PowerShell.

```powershell
.\.venv\Scripts\python.exe preview.py --window "Notepad"
```

Replace `Notepad` with a unique, non-sensitive part of a visible window title if needed. Matching ignores case. Shell history may retain the argument. Zero or multiple matches stop capture. The selected window stays selected after title changes.

1. Type harmless text into the source and resize it. The default preview uses native pixels and a 30 FPS limit.
2. Focus the preview and press **Q** or **Esc**. Run again and close the source to check automatic shutdown.
3. Try a nonexistent title. Expect an error without a fallback to desktop capture.

## Compare preview modes

Play the same moving clip in one Chrome window at a fixed size. Use a unique title fragment if multiple windows match. Run each command separately.

```powershell
.\.venv\Scripts\python.exe preview.py --window "YouTube" --resolution native --fps 60 --benchmark 30
.\.venv\Scripts\python.exe preview.py --window "YouTube" --resolution 1080p --fps 60 --benchmark 30
.\.venv\Scripts\python.exe preview.py --window "YouTube" --resolution 720p --fps 60 --benchmark 30
```

Use `--fps 30` to compare limits. Omit `--benchmark` for continuous preview. Benchmarks run for 1–600 seconds from the first frame, then print averages and exit. Quitting early cancels the report.

Capture keeps the most recent original BGRA pixels in memory. Only the separate preview receives overlays. Native mode skips resizing and can extend beyond the desktop. Fixed modes center the image on 1920×1080 or 1280×720 canvases, shrinking once with area interpolation when needed. Smaller images keep their original size with black padding. Downscaling can still reduce text detail.

- Capture FPS counts accepted native updates after rate limiting and exact consecutive pixel duplicate rejection. Static windows may show zero. Short intervals can vary around the limit.
- Preview FPS counts fresh frames sent to OpenCV. A slower preview skips superseded frames. Overlay redraws never increment either counter.
- Processing milliseconds cover duplicate checking and copying for the displayed frame plus preview preparation. They exclude OS capture, waiting, overlay and display. P95 is the time at or below which 95% of measured samples fall.

Capturing one window keeps the preview out of ordinary overlapping windows. A source that already mirrors the desktop can still recurse. Minimized or protected apps may freeze or appear black. Restore the app or choose another window. If no first frame arrives within five seconds of starting capture, the preview exits.

See [project plan](PROJECT_PLAN.md) and [progress](PROGRESS.md).
