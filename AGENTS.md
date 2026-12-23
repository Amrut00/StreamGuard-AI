# StreamGuard AI development instructions

- Implement only the requested development phase.
- Explain new concepts in beginner-friendly language.
- Explain the purpose of every new file.
- Prefer simple, readable, modular Python code.
- Avoid unnecessary abstractions and dependencies.
- Explain dependencies before installing them.
- Provide testing instructions after implementation.
- Never commit private or generated artifacts, including screenshots, recordings, datasets, raw OCR, local settings, credentials, virtual environments, model weights or sensitive visualizations.
- The developer knows MERN and is learning AI engineering. Prioritize practical implementation, introduce AI concepts concisely and skip lengthy explanations of basic commands.
- Complete related work without unnecessary pauses. Avoid premature abstractions.
- Use the existing .venv exclusively. Check compatibility, add dependencies only when needed and maintain requirements.txt.
- Test wherever possible. Clearly distinguish tested and untested behavior.
- Never store captured screen content by default or log recognized sensitive information. Never commit private footage.

## Milestone workflow

1. Before starting, inspect the branch, status, staged and unstaged diffs, recent history and configured remote. Read the current milestone and relevant issues. Preserve unrelated work.
2. Before optimizing, identify a tested Git baseline and preserve its inputs, configuration, metrics and local artifacts. Use a separate run directory or a separate checkout for fixed-path scripts. Never overwrite historical results. If correcting a measurement, append a dated explanation and link it to the original.
3. Before each commit, update the relevant records. Use PROGRESS.md for verification and decisions, CHANGELOG.md for meaningful changes, KNOWN_ISSUES.md for evidence and issue status, BENCHMARKS.md for measured comparisons and PROJECT_PLAN.md for roadmap status. Update usage and evaluation instructions when they change. Link detailed reports instead of duplicating them.
4. Verify the milestone. Run both test commands below and relevant integration checks. Report actual measurements, limitations and regressions honestly. Keep manual observations, synthetic data, public datasets and estimates distinct.
5. Stage only the intended files. Inspect the staged diff for private content and run `git diff --cached --check`. Never commit broken implementations. Commit each completed, verified logical milestone with a small Conventional Commit such as `fix: handle labelled phone inputs`.
6. At the end of each phase, push verified commits to `origin main` unless explicitly instructed otherwise. Confirm the destination is Amrut00/StreamGuard-AI and the intended commits are on main. Never force push or rewrite history. If the remote diverges, preserve both histories and resolve the divergence before publishing.
7. Verify the remote main hash against local HEAD and report the commit IDs, test outcomes and any remaining working-tree changes. Explicit user instructions to defer commits or pushes take precedence.

Run from the repository root in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s evaluation
```
