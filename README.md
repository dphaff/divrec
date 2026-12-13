# DivRec: dividend crediting and reconciliation

DivRec is an **educational, synthetic** Python command line simulation of one UK brokerage dividend run. It has no broker, CREST, bank, or employer connection and does not move money. The CSV examples contain invented accounts.

## The business problem

A broker holds shares for many clients. On a dividend record date, each eligible account is due cash based on its shares and the declared dividend per share. The broker's internal account list and an external, CREST-style bucket snapshot are two views of the same event. Before releasing a simulated credit file, operations need to check that share totals match and that the cash difference is small enough to be explained by rounding. A mismatch produces a break for investigation instead of client credits.

In this project, **ISA**, **SIPP**, and **GIA** are three account buckets. The external file is a simplified aggregate snapshot, not a real CREST feed.

## Inputs and event assumptions

One invocation processes one ISIN (security identifier), one record date, one pay date, and one nonnegative, finite dividend per share in GBP. Dates use `YYYY-MM-DD`; shares are whole numbers. The CLI values must match the corresponding CSV values. It does not validate a corporate action announcement or derive the dates or rate from a source system.

| Input | Required CSV columns | Grain and rules |
| --- | --- | --- |
| Internal holdings (`--internal`) | `isin,record_date,client_number,product_code,account_number,shares` | One row per ISIN, eight digit client number, and product code. Shares must be positive. Account number is the client number followed by the two digit product code. Duplicate keys are rejected. |
| External snapshot (`--crest`) | `isin,record_date,pay_date,crest_bucket,shares,dividend_per_share,cash_credited` | Exactly one row each for ISA, SIPP, and GIA. Shares and GBP cash must be nonnegative; rate and cash must be finite Decimals. Duplicate or missing buckets are rejected. |

Internal product codes map to buckets as follows:

| Bucket | Product codes |
| --- | --- |
| ISA | 22, 24, 25 |
| SIPP | 70, 71 |
| GIA | 97 |

## Processing and controls

1. Read and validate both CSV files, including required columns, account format, duplicate rows, bucket coverage, and matching event identifiers, dates, and rate. Invalid input stops before reconciliation.
2. Calculate each account's `shares × dividend_per_share` using `Decimal`, then round **each account** to pennies with `ROUND_HALF_UP`. Sum those rounded credits by bucket. Rounding an aggregate instead would give a different result in some cases.
3. Compare internal and external shares per bucket. Calculate cash residual as **external cash minus the sum of rounded account credits**. The CLI's tolerance is hard coded at **£0.01 per bucket, inclusive**, with both positive and negative residuals accepted. There is no tolerance for share differences.
4. If every bucket passes, add a `HOUSE_ROUNDING` line for each nonzero residual, using synthetic client `55555555` and product 22, 70, or 97 according to the bucket. A negative line offsets excess rounded client credits; a positive line absorbs extra external cash. This balancing entry is a simulation assumption, not a production booking policy. If any bucket fails, write breaks and withhold the credit file for the entire run.

For the passing example, ISA client credits are `25×0.125→3.13`, `25×0.125→3.13`, and `50×0.125→6.25`: **£12.51**. External ISA cash is **£12.50**, so the house line is **−£0.01**. SIPP is **£9.38** and GIA **£1.25**, each with zero residual. Total client credits are **£23.14** and the house adjustment brings the file to the external total of **£23.13**.

## Install and run

Requires Python 3.11 or newer. From a clean checkout:

```bash
python -m venv .venv
```

On Windows PowerShell, use the environment's Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
```

On macOS/Linux, use `.venv/bin/python` for the same two commands. Run the examples with that same virtual environment Python (replace `python` below with its path if the environment is not activated):

```bash
python -m divrec.cli run --run-id demo-happy-001 --isin GB00B3MLX29 --record-date 2026-02-20 --pay-date 2026-03-05 --dividend-per-share 0.125 --internal examples/happy_internal.csv --crest examples/happy_crest.csv --outdir out
python -m divrec.cli run --run-id demo-fail-001 --isin GB00B3MLX29 --record-date 2026-02-20 --pay-date 2026-03-05 --dividend-per-share 0.125 --internal examples/recon_fail_internal.csv --crest examples/recon_fail_crest.csv --outdir out
```

Outputs are nested below `out/GB00B3MLX29/2026-02-20_2026-03-05/<run-id>/`. The first run exits **0 / PASS** and writes a credit file. The second exits **2 / FAIL** because SIPP external cash is £10.38 against £9.38 of rounded internal credits, a £1.00 residual; its break type is `RESIDUAL_EXCEEDS_TOLERANCE` and no credit file is issued. Invalid input or a processing error exits **3**, with `INPUT_ERROR` or `PROCESSING_ERROR` in the summary. CLI syntax errors caught by `argparse`, such as a missing required option or invalid date, exit **2** before a run directory is created.

## Output files and repeat runs

| File | Meaning |
| --- | --- |
| `credit_file.csv` | Account credit lines and any house adjustment; present only on PASS. |
| `recon_report.csv` | One row per bucket with share comparison, cash before and after residual, and pass flags; present on PASS or FAIL. |
| `break_report.csv` | Share or cash tolerance exceptions; present on FAIL. |
| `run_summary.json` | Overall status, exit code, event details, fail reasons, bucket results, and checksums when reconciliation completes. |
| `audit_log.jsonl` | Timestamped `RUN_STARTED` and outcome events. |

A repeated run with the same output path **overwrites the summary and current CSV outputs**, removes CSVs that no longer apply, and **appends** audit events. It is not an immutable run archive. Summary checksums are calculated before the final summary is written and before the `RUN_FINISHED` audit event is appended. Thus the summary and audit checksums describe earlier file contents and cannot verify their final versions; they are not tamper proof. Use a new run ID for separately retained evidence.

## Scope and authorship

This is a single event, GBP only learning project with deterministic local files. It does not cover tax, FX, fractional shares, real account identifiers, production event validation, persistent storage, scheduling, access controls, immutable audit storage, or actual settlement. The supplied external cash and the £0.01 tolerance are test assumptions, not regulatory or brokerage rules. Passing this simulation is not authorization to pay a dividend.

This portfolio update used AI assistance to inspect the repository, edit code and documentation, and write tests. The test commands, independently calculated example results, and observed outputs are recorded in `IMPLEMENTATION_REPORT.md`; the work should not be presented as unaided authorship.
