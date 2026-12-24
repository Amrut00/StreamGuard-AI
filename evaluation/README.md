# WebPII preparation and evaluation

Start with the [consolidated evaluation report](RESULTS.md) for final results, interpretation and links to each protocol.

See [Phase 4.2.4 performance](PERFORMANCE.md) for stage profiling, measured runs, polygon comparisons and synthetic playback.

For the Phase 4.2.3 comparison use [named runs and paired replay](ACCURACY.md). The original data, annotations and scoring remain fixed. Follow the [failure analysis](FAILURES.md) for exposure estimates and limitations.

The [benchmark register](../BENCHMARKS.md) identifies the frozen manifest and evaluation checkpoints. Keep the original test rows and review decisions fixed for matched comparisons. Prepare any revised dataset under a separate version and record its digest. Existing users with the verified local manifest can skip downloading and preparation.

See [Phase 4.2.1 failure analysis](FAILURES.md) for the diagnostic replay, estimated foreground coverage, causes and limitations.

See [Phase 4.2 detection and redaction evaluation](ACCURACY.md) for the scoring protocol, reproduction commands and local results. Use the named-run instructions there for Phase 4.2.2 onward. The original test manifest now serves as a development set for these rules. Reserve independent validation for new, unseen examples. Dataset preparation is separate from inference.

## Phase 4.1.1 · Full local test manifest

With both verified shards already present, run this from the repository root. It requires no network access.

```powershell
.\.venv\Scripts\python.exe evaluation/refine_webpii.py
```

`refine_webpii.py` reuses the subset loader and annotation checks for all 4,481 rows. It writes to `data/webpii/cdf0550c6c11b111590a0014295ec7361e734b39/full-test/`, separate from the original `seed-42-500/` directory. The following counts are for the full split. The earlier subset procedures and results below remain for reference.

- `audit.json` keeps the row-level target and exclusion decisions, without values. `conflicts.json` records differences in duplicate groups. `summary.json` separates raw, unique and eligible counts. `manifest.json` contains eligible representatives in test order, with duplicate row indices. `visualizations/` holds 12 positive illustrations and three reviewed negative examples selected using seed 42.
- Dimensions and SHA-256 of decoded BGR pixels identify exact repeats. Keep the first row in each group. Compare unordered source PII annotations including values in memory, then target and ignore boxes separately. Quarantine groups with inconsistent regions or raw disagreements on positive pages. Among 120 repeated groups, ten had different stored values on ignore-only pages. No target or ignore regions disagreed.
- Removing 372 repeats leaves 4,109 unique images. Exclude 2,463 ignore-only pages. The 1,646 eligible images include 1,594 positives and 52 reviewed negatives. Category counts overlap across images.

| Category | Boxes | Images |
| --- | ---: | ---: |
| Phone | 1,427 | 1,271 |
| Email | 423 | 323 |
| Card number | 75 | 75 |

### Review notes

Across unique images the mutually exclusive ignore reasons are 40,665 unsupported, 2,132 clipped by metadata or bounds, 127 additional visually clipped, 300 invalid, 356 ambiguous inputs, 978 matching empty crops and 165 blank annotation values. Invalid rectangles have no usable area. Keep all other ignored regions out of scoring. An empty form variant may still display standalone text.

The form control can fit on screen while hiding the end of its value. Native crop review identified truncated card fields on source IDs 1500–1524 and an email field on 1787. These revision-specific decisions exclude 125 card and two email boxes across matching filled variants. They do not change the original subset. Other clipping or omissions may remain. Full controls include whitespace and exact crop matching can reject legitimate changes.

Negatives require zero source PII annotations and membership in the reviewed list for this revision. The 75 candidate rows yielded 52 distinct pages. A local OCR spot check of all 52 searched for @ and runs of eight or more digits with separators. Review of flagged areas and auxiliary annotations found product identifiers and copyright years. This screen cannot prove absence of unannotated PII. All negatives are Amazon layouts (25 cart, 25 cross-sell, two payment). Add independently reviewed negatives from other interfaces before estimating general false-alarm rates. Keep variants grouped by source page in later analysis.

Expected full manifest SHA-256 on the tested Windows setup is `79e4d01a8aa58d3b5abbfa0887a3924e805defc9eb5fcb6a1a566179945b4ea0`.

## Original 500-row subset

The preparation scripts only prepare data. They never invoke StreamGuard's detector or train a model.

## Source and attribution

[WebPII, *Benchmarking Visual PII Detection for Computer-Use Agents*](https://webpii.github.io/) provides synthetic e-commerce interfaces. The [official dataset card](https://huggingface.co/datasets/WebPII/webpii) describes 40,384 training and 4,481 test rows. This project uses only the [pinned test files](https://huggingface.co/datasets/WebPII/webpii/tree/cdf0550c6c11b111590a0014295ec7361e734b39/data).

Per the card, the authors' rendered pages, labels and generated data use Apache-2.0. Product content from [Amazon Berkeley Objects](https://amazon-berkeley-objects.s3.amazonaws.com/index.html) retains CC BY 4.0 terms, map data is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL and trademarks belong to their owners. The local visualizations add red outlines and category labels. Keep source files and previews local. Check attribution and third-party terms before sharing. No WebRedact weights are used.

## Reproduce from the repository root

Use the existing Windows Python 3.13.2 environment with the project requirements. The separate evaluation requirements pin PyArrow for Parquet and Requests for HTTPS. NumPy and OpenCV come from the application environment.

```powershell
.\.venv\Scripts\python.exe -m pip install -r evaluation/requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe evaluation/download_webpii.py
.\.venv\Scripts\python.exe evaluation/prepare_webpii.py
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

The downloader checks both SHA-256 digests against the pinned Hugging Face file metadata. Run again to resume an interrupted transfer. Preparation works offline after downloading. The test shards contain 2,241 and 2,240 rows. Sampling without replacement with Python's Random(42) touches all 46 row groups, so the downloader caches both test files (750,049,422 bytes). Images remain inside the original Parquet files. No train split or separate image export is needed.

Look in `data/webpii/cdf0550c6c11b111590a0014295ec7361e734b39/seed-42-500/` under the Git-ignored data directory.

- `manifest.json` indexes the native images by zero-based test row in shard order. It stores dimensions, source and variant, decoded pixel hash, first duplicate row, targets and ignore regions. No text values are exported. The loader reads one row group at a time.
- `summary.json` contains counts, unsupported keys, preview indices and the selection fingerprint. Expected index SHA-256 is `0857cd7671db7270f59dc49a637c79cd84cdf95ed6cc4bdc51c23c927f7a29fe`.
- `visualizations/` contains ten labelled PNG copies at native resolution. The complete data directory used 753,508,516 bytes of file content on the verified run. All 12 generated files were byte-identical on repeat preparation.

## Interpretation

The schema stores image bytes, source and page metadata, dimensions, variant, counts and JSON strings for PII, products, orders, searches and miscellaneous elements. Only `pii_elements_json` supplies target candidates. Each entry has a key, value, element type, visibility, clipping and fractional pixel coordinates. Check the declared count and decoded dimensions before use.

Coordinates start at the top left. Convert x, y, width and height to [left, top, right, bottom) by rounding starts down and ends up. Invalid or entirely off-screen rectangles have no usable box. Ignore hidden, clipped and partly out-of-frame annotations, keeping any visible intersection as an ignore region. A partial form is different from a clipped rectangle.

Some empty inputs have populated annotation values even with visible=true. Compare each input crop at the same source, key and position to its full and empty test references. Require an exact full match and a distinct empty reference. Empty, ambiguous and partially filled fields are excluded from primary targets. Reference rows do not enter the 500-row sample unless selected independently. This conservative rule can omit real text when rendering changes. Text elements use the supplied visible, unclipped box and nonempty annotation.

| Target | WebPII keys | Boxes | Rows containing target |
| --- | --- | ---: | ---: |
| Phone | PII_PHONE, PII_PHONE_ALT, PII_PHONE_FORM | 165 | 146 |
| Email | PII_EMAIL, PII_EMAIL2, PII_GIFT_EMAIL | 38 | 30 |
| Full payment card number | PII_CARD_NUMBER | 26 | 26 |

These are semantic labels. Domestic US phone formats can fall outside the app's Indian and international patterns. Keep them visible in reporting. Login usernames do not establish an explicit UserID label. Names, addresses, passwords, card fragments, expiry, security codes and other unsupported keys are ignored. No dedicated PAN or custom keyword ground truth exists here.

## Validation and later evaluation

The sample contains 149 full, 278 partial and 73 empty variants from 375 source pages. Native widths were 1,280 pixels and heights ranged from 800 to 3,572. Of 6,110 PII annotations, 229 are retained (130 input fields and 99 text elements). Exclusive exclusions were 5,398 unsupported, 244 clipped, 36 invalid, 139 matching empty references, 38 uncertain inputs and 26 empty values. No hidden entries occurred. The 36 invalid boxes were clipped location annotations. The ten inspected examples aligned with the intended content, though input boxes include padding and tight text boundaries can touch glyph edges.

196 rows have targets, 296 are ignore-only and 8 have no PII annotations. Only the latter are negative candidates. The full split has 75 such rows. There were 17 repeated decoded images (one positive, two negative candidates and 14 ignore-only). After removing repeats there are 483 images, 228 target boxes and just six distinct negative candidates. Thumbnail inspection of those six found no obvious target values. Review at native resolution before scoring.

For later evaluation, count exact duplicates once and group related variants by source page. Report per-category recall, field versus text coverage and false masks on reviewed negatives. Exclude uncertain and unsupported regions from false-positive counts. Use manual glyph checks for incomplete redaction because field boxes include whitespace. Do not infer live tracking, FPS or broad false-positive rates from these static pages.

## Independent validation

[ScreenLeak preparation, frozen protocol and results](SCREENLEAK.md) cover all public image samples. Keep this check separate from WebPII development scores.

## Video and temporal privacy

[Phase 4.3](TEMPORAL.md) uses fictional pixel-labelled video and measured display intervals. Its foreground metrics are separate from screenshot box coverage.

## Final performance and resources

[Phase 4.4](PERFORMANCE.md#phase-44--performance-and-resource-benchmarking) covers sequential mixed workloads, timing distributions, resource use, queue pressure and sustained playback.
