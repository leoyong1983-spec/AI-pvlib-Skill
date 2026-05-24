#!/usr/bin/env python
"""Check whether the AI pvlib skill is ready to run acceptance tests."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "SKILL.md",
    "LICENSE",
    "agents/openai.yaml",
    "references/handoff_interfaces.md",
    "references/failure_contract.md",
    "schemas/input_schema.json",
    "schemas/output_schema.json",
    "examples/demo_config.json",
    "scripts/requirements-pvlib.txt",
    "scripts/pvlib_smoke.py",
    "scripts/export_pvlib_handoff.py",
    "scripts/public_safe_check.py",
    "scripts/run_acceptance.py",
]

REQUIRED_PACKAGES = ["pvlib", "pandas"]
FAILURE_CATEGORIES = [
    "missing_dependency",
    "invalid_site",
    "invalid_timezone",
    "invalid_timeseries",
    "invalid_geometry",
    "modelchain_error",
    "output_contract_error",
    "path_leak",
    "runtime_error",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="Optional JSON summary path.")
    return parser.parse_args()


def check_files() -> list[dict[str, Any]]:
    return [
        {"check": "file_exists", "path": rel, "ok": (ROOT / rel).exists()}
        for rel in REQUIRED_FILES
    ]


def check_json_files() -> list[dict[str, Any]]:
    results = []
    for rel in ["schemas/input_schema.json", "schemas/output_schema.json", "examples/demo_config.json"]:
        path = ROOT / rel
        try:
            json.loads(path.read_text(encoding="utf-8"))
            results.append({"check": "json_load", "path": rel, "ok": True})
        except Exception as exc:
            results.append({"check": "json_load", "path": rel, "ok": False, "message": str(exc)})
    return results


def check_packages() -> list[dict[str, Any]]:
    results = []
    for package in REQUIRED_PACKAGES:
        ok = importlib.util.find_spec(package) is not None
        results.append(
            {
                "check": "python_package",
                "package": package,
                "ok": ok,
                "failure_category": None if ok else "missing_dependency",
            }
        )
    return results


def check_contract_text() -> list[dict[str, Any]]:
    failure_contract = (ROOT / "references/failure_contract.md").read_text(encoding="utf-8")
    export_script = (ROOT / "scripts/export_pvlib_handoff.py").read_text(encoding="utf-8")
    demo_config = (ROOT / "examples/demo_config.json").read_text(encoding="utf-8")
    results = [
        {
            "check": "failure_categories_documented",
            "ok": all(category in failure_contract for category in FAILURE_CATEGORIES),
        },
        {
            "check": "clear_sky_label_present",
            "ok": "clear_sky_baseline" in export_script and "clear_sky_baseline" in demo_config,
        },
        {
            "check": "synthetic_demo_label_present",
            "ok": "synthetic_demo_data" in export_script and "synthetic_demo_data" in demo_config,
        },
        {
            "check": "venv_ignored",
            "ok": ".venv/" in (ROOT / ".gitignore").read_text(encoding="utf-8"),
        },
    ]
    return results


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    checks = check_files() + check_json_files() + check_packages() + check_contract_text()
    failed = [check for check in checks if not check["ok"]]
    failure_category = None
    if failed:
        failure_category = "missing_dependency" if any(
            check.get("failure_category") == "missing_dependency" for check in failed
        ) else "runtime_error"
    payload = {
        "schema_version": "1.0",
        "status": "ok" if not failed else "error",
        "failure_category": failure_category,
        "checks": checks,
    }
    if args.output:
        write_json(Path(args.output), payload)
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if not failed else 2


if __name__ == "__main__":
    raise SystemExit(main())
