from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
INTERNAL = ROOT / "examples/happy_internal.csv"
CREST = ROOT / "examples/happy_crest.csv"
OUTPUT_PARTS = ("GB00B3MLX29", "2026-02-20_2026-03-05", "acceptance")


def run_cli(tmp_path: Path, *, internal: Path = INTERNAL, crest: Path = CREST,
            rate: str = "0.125") -> tuple[subprocess.CompletedProcess[str], Path]:
    output = tmp_path / "out"
    result = subprocess.run(
        [sys.executable, "-m", "divrec.cli", "run", "--run-id", "acceptance",
         "--isin", OUTPUT_PARTS[0], "--record-date", "2026-02-20",
         "--pay-date", "2026-03-05", f"--dividend-per-share={rate}",
         "--internal", str(internal), "--crest", str(crest), "--outdir", str(output)],
        capture_output=True, text=True, cwd=ROOT,
    )
    return result, output.joinpath(*OUTPUT_PARTS)


def write_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.mark.parametrize("rate", ["bad", "NaN", "sNaN", "Infinity", "-Infinity", "-0.1"])
def test_invalid_cli_rate_is_controlled_input_error(tmp_path: Path, rate: str) -> None:
    result, out = run_cli(tmp_path, rate=rate)
    assert result.returncode == 3
    assert "Traceback" not in result.stderr
    summary = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "INPUT_ERROR"
    assert summary["error"] == "BAD_RATE"


@pytest.mark.parametrize("field,value,code", [
    ("dividend_per_share", "NaN", "BAD_RATE"),
    ("dividend_per_share", "Infinity", "BAD_RATE"),
    ("cash_credited", "NaN", "BAD_CASH"),
    ("cash_credited", "-Infinity", "BAD_CASH"),
])
def test_nonfinite_crest_is_controlled_input_error(tmp_path: Path, field: str, value: str, code: str) -> None:
    crest_rows = rows(CREST)
    crest_rows[0][field] = value
    result, out = run_cli(tmp_path, crest=write_csv(tmp_path / "crest.csv", crest_rows))
    assert result.returncode == 3
    assert "Traceback" not in result.stderr
    summary = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "INPUT_ERROR"
    assert code in summary["error"]


@pytest.mark.parametrize("case,code", [
    ("duplicate_internal", "DUPLICATE_INTERNAL_KEY"),
    ("duplicate_crest", "DUPLICATE_BUCKET_ROW"),
    ("missing_internal_field", "BAD_CLIENT_NUMBER"),
    ("missing_crest_field", "BAD_CASH"),
    ("empty_crest", "MISSING_BUCKET"),
])
def test_bad_rows_are_controlled_input_errors(tmp_path: Path, case: str, code: str) -> None:
    internal_rows, crest_rows = rows(INTERNAL), rows(CREST)
    if case == "duplicate_internal":
        internal_rows.append(internal_rows[0].copy())
    elif case == "duplicate_crest":
        crest_rows.append(crest_rows[0].copy())
    elif case == "missing_internal_field":
        internal_rows[0]["client_number"] = ""
    elif case == "missing_crest_field":
        crest_rows[0]["cash_credited"] = ""
    else:
        crest_rows = []
    internal = write_csv(tmp_path / "internal.csv", internal_rows)
    if crest_rows:
        crest = write_csv(tmp_path / "crest.csv", crest_rows)
    else:
        crest = tmp_path / "crest.csv"
        crest.write_text(CREST.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    result, out = run_cli(tmp_path, internal=internal, crest=crest)
    assert result.returncode == 3
    assert "Traceback" not in result.stderr
    summary = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "INPUT_ERROR"
    assert code in summary["error"]
    assert not (out / "credit_file.csv").exists()


@pytest.mark.parametrize("source,code", [("internal", "MISSING_COLUMN"), ("crest", "MISSING_COLUMN")])
def test_missing_required_column_is_input_error(tmp_path: Path, source: str, code: str) -> None:
    source_path = INTERNAL if source == "internal" else CREST
    lines = source_path.read_text(encoding="utf-8").splitlines()
    lines[0] = ",".join(column for column in lines[0].split(",") if column != "shares")
    bad_path = tmp_path / f"{source}.csv"
    bad_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result, out = run_cli(tmp_path, **{source: bad_path})
    assert result.returncode == 3
    assert "Traceback" not in result.stderr
    summary = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "INPUT_ERROR"
    assert code in summary["error"]


@pytest.mark.parametrize("gia_cash,expected_code", [
    ("1.24", 0), ("1.26", 0), ("1.23", 2), ("1.27", 2),
])
def test_symmetric_penny_boundary(tmp_path: Path, gia_cash: str, expected_code: int) -> None:
    crest_rows = rows(CREST)
    crest_rows[2]["cash_credited"] = gia_cash
    result, out = run_cli(tmp_path, crest=write_csv(tmp_path / "crest.csv", crest_rows))
    assert result.returncode == expected_code
    summary = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == ("PASS" if expected_code == 0 else "FAIL")
    if expected_code == 0:
        house = [row for row in rows(out / "credit_file.csv") if row["line_type"] == "HOUSE_ROUNDING"]
        assert any(row["crest_bucket"] == "GIA" and row["cash_credited"] ==
                   ("-0.01" if gia_cash == "1.24" else "0.01") for row in house)
    else:
        assert any(row["crest_bucket"] == "GIA" and
                   row["break_type"] == "RESIDUAL_EXCEEDS_TOLERANCE"
                   for row in rows(out / "break_report.csv"))


def test_repeat_run_replaces_outputs_and_appends_audit(tmp_path: Path) -> None:
    first, out = run_cli(tmp_path)
    assert first.returncode == 0
    assert (out / "credit_file.csv").exists()
    first_events = (out / "audit_log.jsonl").read_text(encoding="utf-8").splitlines()

    crest_rows = rows(CREST)
    crest_rows[2]["cash_credited"] = "1.27"
    second, _ = run_cli(tmp_path, crest=write_csv(tmp_path / "crest.csv", crest_rows))
    assert second.returncode == 2
    assert not (out / "credit_file.csv").exists()
    assert (out / "break_report.csv").exists()
    summary = json.loads((out / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "FAIL"
    assert len((out / "audit_log.jsonl").read_text(encoding="utf-8").splitlines()) == len(first_events) + 2
    assert "run_summary.json" in summary["checksums"]
    assert "audit_log.jsonl" in summary["checksums"]
    assert "credit_file.csv" not in summary["checksums"]
    assert "break_report.csv" in summary["checksums"]
    for name in ("break_report.csv", "recon_report.csv"):
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == summary["checksums"][name]
    for name in ("run_summary.json", "audit_log.jsonl"):
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() != summary["checksums"][name]

    third, _ = run_cli(tmp_path, rate="NaN")
    assert third.returncode == 3
    assert not (out / "break_report.csv").exists()
    assert not (out / "recon_report.csv").exists()
    assert json.loads((out / "run_summary.json").read_text(encoding="utf-8"))["status"] == "INPUT_ERROR"
