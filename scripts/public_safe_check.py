#!/usr/bin/env python
"""Check public artifacts for local path leaks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

PATH_LEAK_PATTERN = re.compile(
    r"([A-Za-z]:[\\/][^,\s\"']+|file://|/Users/|/home/|\\\\[^,\s\"']+)"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="Public artifact files to scan.")
    parser.add_argument("--output", help="Optional JSON summary path.")
    return parser.parse_args()


def scan_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    match = PATH_LEAK_PATTERN.search(text)
    return {
        "path": str(path),
        "exists": path.exists(),
        "path_leak": match is not None,
        "match": match.group(0) if match else None,
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    results = []
    status = "ok"
    failure_category = None
    for item in args.paths:
        path = Path(item)
        if not path.exists():
            results.append({"path": str(path), "exists": False, "path_leak": None, "match": None})
            status = "error"
            failure_category = "runtime_error"
            continue
        result = scan_file(path)
        results.append(result)
        if result["path_leak"]:
            status = "error"
            failure_category = "path_leak"

    payload = {
        "schema_version": "1.0",
        "status": status,
        "failure_category": failure_category,
        "checked_files": results,
    }
    if args.output:
        write_json(Path(args.output), payload)
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if status == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
