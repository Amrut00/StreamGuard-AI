# StreamGuard AI progress

## Completed

- Phase 0 set up Git, GitHub, Python 3.13.2 and the local virtual environment.
- Phase 1 implemented selected-window capture, native/1080p/720p preview, separate FPS metrics, timed benchmarks, validation and shutdown.

## Current milestone

Phase 1 is complete locally. The preview is uncensored. No later phase has started.

## Decisions and checks

- Keep the newest native BGRA frame independent of preview scaling and overlays. Replace pending frames instead of queueing. Only timed runs collect latency samples, for at most 600 seconds.
- Replaced the drifting 30 FPS deadline and fixed 15 ms UI wait with scheduled 30/60 FPS sampling, event wakeups and nonblocking key polling. Reject identical consecutive frames. Use area downsampling once and skip enlargement.
- Python 3.13.2 Windows wheels installed in .venv. Imports and pip check passed.
- Twelve unit tests cover padding, scaling, native ownership, invalid inputs, duplicates, timing jitter, latest-frame replacement, statistics, empty titles and simulated quit keys.
- Live Windows smoke tests verified changing synthetic pixels, source closure, simulated Q and rejection of a missing title. No frames saved.

## Known issues and pending work

- Static sources may report zero FPS. Minimized or protected windows may freeze or turn black. A desktop mirror inside the source can recurse.
- Manual keyboard focus, live resizing, protected content, prolonged use and games remain unverified.
- Next requested milestone would be Phase 2 privacy detection. Later phases cover nudity detection, delayed processing, OBS and evaluation. See [project plan](PROJECT_PLAN.md).

## Benchmarks

Earlier user observations were 2–22 FPS and 3–5 ms in Notepad, about 22.8 FPS and 4.72 ms on YouTube, with blurry text and video. The old counter measured preview only.

Windows smoke benchmarks used a changing solid-color OpenCV window (1400×800 client image), four seconds per run. These short runs exercise the pipeline. They cannot establish improvements for Chrome or Notepad. The 1080p canvas included padding.

| Preview | Limit | Capture FPS | Preview FPS | Mean ms | P95 ms |
|---|---:|---:|---:|---:|---:|
| Native | 60 | 58.28 | 58.03 | 3.96 | 4.30 |
| 1080p | 60 | 59.23 | 58.98 | 5.87 | 6.45 |
| 720p | 30 | 30.17 | 29.92 | 5.53 | 6.28 |

Pending follow-up includes longer matched runs with real video and visual checks of text clarity. See README for metric definitions.
