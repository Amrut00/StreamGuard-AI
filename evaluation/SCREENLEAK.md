# Independent screenshot check · Phase 4.2.5

## Protocol frozen before inference

Use all 30 [ScreenLeak public image samples](https://github.com/screenpipe/screenleak/tree/8c531ce9811921266c61e36e75d0f7ae144c5e0e/image/corpus/sample) by Screenpipe, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [source notes](https://github.com/screenpipe/screenleak/blob/8c531ce9811921266c61e36e75d0f7ae144c5e0e/SOURCES.md) describe synthetic data. The full validation corpus and renderer are private. No upstream scripts or models are required. The local adaptation removes text, maps categories and converts coordinates. No images are redistributed.

Run ` .\.venv\Scripts\python.exe evaluation/prepare_screenleak.py` from the root with the [refined WebPII manifest](README.md) present. The script verifies pinned Git blobs, native dimensions, in-bounds positive-area rectangles and unique BGR hashes against the sample and WebPII evaluation manifest. No exact overlaps found. Provenance and pixel checks cannot exclude every near duplicate. Preserve JSONL order, 1366×768 through 4096×2304. Local `data/screenleak/manifest.json` SHA-256 is `35f878c54c17c83f8469cd50625fe3ea51a89c36296727b6e8db88ac57f2b143`.

- 15 positives across Outlook (9), Terminal (4) and Confluence (2). Score all 22 private_email and 6 private_phone spans. No card targets. Native xywh becomes half-open xyxy without applying display scale again. Visual inspection of all 28 crops confirmed alignment, including some surrounding angle brackets.
- 5 empty-annotation negatives across Slack (3), Cursor and 1Password (one each). Reviewed previews show sparse, often empty interfaces.
- 10 additional screens contain only unsupported spans across Slack, Arc, GitHub, Cursor and Terminal. Include these screens in pooled scoring, exclude from clean counts. Ignore all 105 unsupported spans including people, companies, addresses, secrets, repositories, URLs and channels.

Use production 83820cd at native resolution, confidence 0.5, threshold 4, all defaults, no keywords, edits or temporal state. Reset recognition cache per image. Include first scan, exclude initialization. Require all images to succeed. Reuse [WebPII scoring](ACCURACY.md) with maximum one-to-one unpadded polygon matching at IoU 0.30, 0.50 (primary) and 0.75. Ignore predictions with no target overlap and at least half their area inside ignored regions. Pool precision, recall and F1, split recall by target label. Production masks lack class labels, so this differs from the [official label-aware scoring](https://github.com/screenpipe/screenleak/blob/8c531ce9811921266c61e36e75d0f7ae144c5e0e/METHODOLOGY.md).

Measure mean per-box coverage, zero overlap, ≥95% coverage and excess share of all masked pixels outside targets and ignored areas using the actual six-pixel padded mask union. Count any mask on a clean screen. These rectangles cannot establish character protection. Compare separately with Phase 4.2.4 without pooling or tuning.
