# DivRec portfolio implementation report

**Branch:** `portfolio/readiness` (local only; no push or merge)

**Base inspected:** `33773c167e70b0617c7b9ee8cb3d69fffffb6728` on `main`

**Evidence supplied:** `05_t3_implementation_brief.md`. Separate Hermes reports were not present in the workspace or supplied attachments; findings were checked against the cloned repository.

## Changes

- Removed the tracked Python bytecode file. The existing `.gitignore` already excludes Python caches and build artefacts.
- Made malformed, negative, and non-finite CLI dividend rates controlled `INPUT_ERROR` outcomes (exit 3), and rejected non-finite external rates and cash as `BAD_RATE` or `BAD_CASH`.
- Removed obsolete CSV outputs at the start of a repeated run, while retaining the existing append-only audit log behavior. The existing `PROCESSING_ERROR` audit event was confirmed by a regression assertion.
- Added installed-CLI checks for invalid rates, duplicate rows, missing fields and columns, empty external input, both £0.01 tolerance signs, £0.02 breaks, repeat runs, and checksum timing. Rewrote the README for a reader without brokerage experience, including synthetic scope and AI assistance.

## Verification and observed outputs

A fresh clone on Windows with Python 3.12.10 was installed into a new `.venv` using `python -m pip install -e ".[dev]"`. `python -m pytest` passed **76 tests**. The documented examples were run with that environment and their generated CSV, JSON, and audit files were inspected under ignored `out/`.

| Example | Independent calculation from input CSV | Observed result |
| --- | --- | --- |
| Happy | ISA: 100 shares, £12.51 rounded account credits, £12.50 external, **−£0.01** house residual. SIPP: 75 shares, £9.38/£9.38. GIA: 10 shares, £1.25/£1.25. Total client £23.14 plus house −£0.01 = £23.13 external. | Exit **0**, `PASS`; six `CLIENT` lines plus one `HOUSE_ROUNDING` line; all three recon buckets pass; no break file. |
| Controlled fail | Same internal totals; SIPP external £10.38 versus internal £9.38: **+£1.00** residual. Shares still match. | Exit **2**, `FAIL`; `RESIDUAL_EXCEEDS_TOLERANCE:SIPP` in summary and break CSV; no credit file. |

The independent check used the standard library `csv` and `Decimal` modules to recompute each account credit and bucket total directly from example inputs, then compared them with generated recon and credit files. Current CSV file hashes matched the summary. The summary and audit log hashes did not match their final files, confirming that those two hashes were taken before their final writes. Repeat-run tests confirmed the audit log appends while summary and CSV outputs reflect the latest run.

## Acceptance criteria

| Criterion | Result |
| --- | --- |
| No tracked interpreter/build artefacts | Met after removal; `git ls-files` has none. |
| Clean documented installation and automated tests | Met: fresh venv install and 76 passing tests. |
| Independently calculated happy PASS and controlled FAIL | Met; calculations and observed files above. |
| Boundary tolerance and just-outside cases | Met for +£0.01, −£0.01, +£0.02, and −£0.02. |
| Duplicate, malformed, missing, and empty input outcomes | Met through installed-CLI tests with exit 3 and no unexpected traceback. |
| Repeat run and checksum limitations | Documented and tested. |
| Synthetic scope and honest authorship | Documented in README; examples contain invented identifiers. |

## Remaining limitations

The project is a single-event GBP simulation with a fixed CLI tolerance, simplified external snapshot, and no production booking or source integration. Reusing a run ID does not preserve a historical snapshot. The summary and audit hashes are informational snapshots, not final-file integrity proofs or tamper-proof audit controls. `argparse` syntax failures, such as an invalid date or missing required option, exit 2 before a run is created.
