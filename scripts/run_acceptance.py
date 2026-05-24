#!/usr/bin/env python
"""Run the AI pvlib skill acceptance workflow."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / "_scratch" / "acceptance"
CSV_COLUMNS = [
    "timestamp",
    "ghi",
    "dni",
    "dhi",
    "temp_air",
    "wind_speed",
    "poa_global",
    "p_dc",
    "p_ac",
]


def run_command(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True)


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def check_csv(path: Path) -> dict[str, Any]:
    headers, rows = read_csv(path)
    negative_counts = {column: 0 for column in ["ghi", "dni", "dhi", "poa_global", "p_dc", "p_ac"]}
    for row in rows:
        for column in negative_counts:
            if float(row[column]) < 0:
                negative_counts[column] += 1
    return {
        "columns_ok": headers == CSV_COLUMNS,
        "rows": len(rows),
        "timezone_present": all(row["timestamp"].endswith("+08:00") for row in rows),
        "negative_counts": negative_counts,
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    readiness_path = SCRATCH / "readiness_summary.json"
    acceptance_path = SCRATCH / "acceptance_summary.json"
    csv_path = SCRATCH / "pvlib_handoff_demo.csv"
    result_path = SCRATCH / "pvlib_result.json"
    validation_path = SCRATCH / "validation_summary.json"
    public_safe_path = SCRATCH / "public_safe_summary.json"

    steps: list[dict[str, Any]] = []

    readiness = run_command([sys.executable, "scripts/readiness_check.py", "--output", str(readiness_path)])
    steps.append({"name": "readiness_check", "returncode": readiness.returncode})
    if readiness.returncode != 0:
        payload = {
            "schema_version": "1.0",
            "status": "error",
            "failure_category": "missing_dependency" if "missing_dependency" in readiness.stdout else "runtime_error",
            "steps": steps,
            "stdout": readiness.stdout,
            "stderr": readiness.stderr,
        }
        write_json(acceptance_path, payload)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 2

    export = run_command([sys.executable, "scripts/export_pvlib_handoff.py", "--config", "examples/demo_config.json"])
    steps.append({"name": "export_pvlib_handoff", "returncode": export.returncode})
    if export.returncode != 0:
        payload = {
            "schema_version": "1.0",
            "status": "error",
            "failure_category": "runtime_error",
            "steps": steps,
            "stdout": export.stdout,
            "stderr": export.stderr,
        }
        write_json(acceptance_path, payload)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 2

    public_safe = run_command(
        [
            sys.executable,
            "scripts/public_safe_check.py",
            str(csv_path),
            str(result_path),
            str(validation_path),
            "--output",
            str(public_safe_path),
        ]
    )
    steps.append({"name": "public_safe_check", "returncode": public_safe.returncode})

    csv_checks = check_csv(csv_path)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    output_schema = json.loads((ROOT / "schemas/output_schema.json").read_text(encoding="utf-8"))

    checks = {
        "csv_columns_ok": csv_checks["columns_ok"],
        "csv_rows": csv_checks["rows"],
        "timezone_present": csv_checks["timezone_present"],
        "negative_counts": csv_checks["negative_counts"],
        "result_status_ok": result.get("status") == "ok",
        "result_data_source": result.get("data_source"),
        "result_data_classification": result.get("data_classification"),
        "validation_status_ok": validation.get("status") == "ok",
        "output_schema_loaded": output_schema.get("title") == "AI pvlib result artifact",
        "public_safe_ok": public_safe.returncode == 0,
    }
    ok = (
        checks["csv_columns_ok"]
        and checks["csv_rows"] == 48
        and checks["timezone_present"]
        and not any(checks["negative_counts"].values())
        and checks["result_status_ok"]
        and checks["result_data_source"] == "clear_sky_baseline"
        and checks["result_data_classification"] == "synthetic_demo_data"
        and checks["validation_status_ok"]
        and checks["output_schema_loaded"]
        and checks["public_safe_ok"]
    )

    payload = {
        "schema_version": "1.0",
        "status": "ok" if ok else "error",
        "failure_category": None if ok else "output_contract_error",
        "steps": steps,
        "artifacts": {
            "csv": str(csv_path.relative_to(ROOT)),
            "result_json": str(result_path.relative_to(ROOT)),
            "validation_json": str(validation_path.relative_to(ROOT)),
            "public_safe_summary": str(public_safe_path.relative_to(ROOT)),
        },
        "checks": checks,
    }
    write_json(acceptance_path, payload)
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
