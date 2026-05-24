#!/usr/bin/env python
"""Export a lightweight pvlib PV generation handoff CSV and JSON summary."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
import pvlib
from pvlib.location import Location
from pvlib.modelchain import ModelChain
from pvlib.pvsystem import Array, FixedMount, PVSystem
from pvlib.temperature import TEMPERATURE_MODEL_PARAMETERS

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

PATH_LEAK_PATTERN = re.compile(
    r"([A-Za-z]:[\\/][^,\s\"']+|file://|/Users/|/home/|\\\\[^,\s\"']+)"
)


class PvlibHandoffError(Exception):
    """Exception with a stable review-facing failure category."""

    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Optional JSON config matching schemas/input_schema.json.")
    parser.add_argument("--lat", type=float, help="Latitude in decimal degrees.")
    parser.add_argument("--lon", type=float, help="Longitude in decimal degrees.")
    parser.add_argument("--tz", help="IANA timezone, for example Asia/Shanghai.")
    parser.add_argument("--start", help="Start timestamp, for example 2026-06-01.")
    parser.add_argument("--periods", type=int, help="Number of periods to simulate.")
    parser.add_argument("--freq", help="Pandas frequency string, for example 1h or 15min.")
    parser.add_argument("--altitude", type=float, help="Site altitude in meters.")
    parser.add_argument("--surface-tilt", type=float, help="Fixed surface tilt in degrees.")
    parser.add_argument("--surface-azimuth", type=float, help="Surface azimuth in degrees.")
    parser.add_argument("--pdc0", type=float, help="PVWatts DC rating in W.")
    parser.add_argument("--gamma-pdc", type=float, help="PVWatts temperature coefficient.")
    parser.add_argument("--temp-air", type=float, help="Constant dry-bulb temperature in degC.")
    parser.add_argument("--wind-speed", type=float, help="Constant wind speed in m/s.")
    parser.add_argument("--output", help="Output CSV path.")
    parser.add_argument("--result-output", help="Machine-readable result JSON path.")
    parser.add_argument("--validation-output", help="Validation summary JSON path.")
    return parser.parse_args()


def load_config(args: argparse.Namespace) -> dict[str, Any]:
    config: dict[str, Any] = {}
    if args.config:
        config_path = Path(args.config)
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise PvlibHandoffError("runtime_error", f"Config not found: {config_path}") from exc
        except json.JSONDecodeError as exc:
            raise PvlibHandoffError("runtime_error", f"Invalid JSON config: {config_path}") from exc

    mapping = {
        "lat": "latitude",
        "lon": "longitude",
        "tz": "timezone",
        "start": "start",
        "periods": "periods",
        "freq": "frequency",
        "altitude": "altitude",
        "surface_tilt": "surface_tilt",
        "surface_azimuth": "surface_azimuth",
        "pdc0": "pdc0",
        "gamma_pdc": "gamma_pdc",
        "temp_air": "temp_air",
        "wind_speed": "wind_speed",
        "output": "output_csv",
        "result_output": "result_json",
        "validation_output": "validation_json",
    }
    for arg_name, config_name in mapping.items():
        value = getattr(args, arg_name, None)
        if value is not None:
            config[config_name] = value
    return apply_defaults(config)


def apply_defaults(config: dict[str, Any]) -> dict[str, Any]:
    defaults = {
        "periods": 24,
        "frequency": "1h",
        "altitude": 0.0,
        "surface_tilt": 25.0,
        "surface_azimuth": 180.0,
        "pdc0": 1000.0,
        "gamma_pdc": -0.003,
        "temp_air": 25.0,
        "wind_speed": 1.0,
        "data_source": "clear_sky_baseline",
        "data_classification": "synthetic_demo_data",
    }
    merged = {**defaults, **config}
    if "output_csv" in merged:
        output_path = Path(str(merged["output_csv"]))
        merged.setdefault("result_json", str(output_path.with_name("pvlib_result.json")))
        merged.setdefault("validation_json", str(output_path.with_name("validation_summary.json")))
    return merged


def validate_config(config: dict[str, Any]) -> None:
    required = ["latitude", "longitude", "timezone", "start", "output_csv"]
    missing = [field for field in required if field not in config]
    if missing:
        raise PvlibHandoffError("runtime_error", f"Missing required input(s): {', '.join(missing)}")

    latitude = float(config["latitude"])
    longitude = float(config["longitude"])
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise PvlibHandoffError("invalid_site", "Latitude or longitude is outside valid bounds.")

    try:
        ZoneInfo(str(config["timezone"]))
    except ZoneInfoNotFoundError as exc:
        raise PvlibHandoffError("invalid_timezone", f"Invalid timezone: {config['timezone']}") from exc

    periods = int(config["periods"])
    if periods <= 0:
        raise PvlibHandoffError("invalid_timeseries", "Periods must be a positive integer.")

    try:
        pd.date_range(
            str(config["start"]),
            periods=periods,
            freq=str(config["frequency"]),
            tz=str(config["timezone"]),
        )
    except Exception as exc:
        raise PvlibHandoffError("invalid_timeseries", f"Invalid time series: {exc}") from exc

    surface_tilt = float(config["surface_tilt"])
    surface_azimuth = float(config["surface_azimuth"])
    pdc0 = float(config["pdc0"])
    if not 0 <= surface_tilt <= 90:
        raise PvlibHandoffError("invalid_geometry", "surface_tilt must be between 0 and 90 degrees.")
    if not 0 <= surface_azimuth <= 360:
        raise PvlibHandoffError("invalid_geometry", "surface_azimuth must be between 0 and 360 degrees.")
    if pdc0 <= 0:
        raise PvlibHandoffError("invalid_geometry", "pdc0 must be positive.")


def run_model(config: dict[str, Any]) -> pd.DataFrame:
    location = Location(
        float(config["latitude"]),
        float(config["longitude"]),
        tz=str(config["timezone"]),
        altitude=float(config["altitude"]),
    )
    times = pd.date_range(
        str(config["start"]),
        periods=int(config["periods"]),
        freq=str(config["frequency"]),
        tz=str(config["timezone"]),
    )
    weather = location.get_clearsky(times)
    weather["temp_air"] = float(config["temp_air"])
    weather["wind_speed"] = float(config["wind_speed"])

    temp_params = TEMPERATURE_MODEL_PARAMETERS["sapm"]["open_rack_glass_glass"]
    array = Array(
        mount=FixedMount(
            surface_tilt=float(config["surface_tilt"]),
            surface_azimuth=float(config["surface_azimuth"]),
        ),
        module_parameters={"pdc0": float(config["pdc0"]), "gamma_pdc": float(config["gamma_pdc"])},
        temperature_model_parameters=temp_params,
    )
    system = PVSystem(arrays=[array], inverter_parameters={"pdc0": float(config["pdc0"])})
    model = ModelChain(
        system,
        location,
        dc_model="pvwatts",
        ac_model="pvwatts",
        aoi_model="physical",
        spectral_model="no_loss",
    )
    try:
        model.run_model(weather)
    except Exception as exc:
        raise PvlibHandoffError("modelchain_error", f"ModelChain failed: {exc}") from exc

    output = pd.DataFrame(index=times)
    output["timestamp"] = output.index.astype(str)
    output["ghi"] = weather["ghi"]
    output["dni"] = weather["dni"]
    output["dhi"] = weather["dhi"]
    output["temp_air"] = weather["temp_air"]
    output["wind_speed"] = weather["wind_speed"]
    output["poa_global"] = model.results.total_irrad["poa_global"]
    output["p_dc"] = model.results.dc.fillna(0.0)
    output["p_ac"] = model.results.ac.fillna(0.0)
    return output.reset_index(drop=True)


def validate_output(data: pd.DataFrame) -> dict[str, Any]:
    checks = {
        "columns_ok": bool(list(data.columns) == CSV_COLUMNS),
        "row_count": int(len(data)),
        "timezone_present": bool(
            data["timestamp"].astype(str).str.contains(r"[+-]\d\d:\d\d$", regex=True).all()
        ),
        "duplicate_timestamps": int(data["timestamp"].duplicated().sum()),
        "negative_counts": {
            column: int((data[column] < 0).sum())
            for column in ["ghi", "dni", "dhi", "poa_global", "p_dc", "p_ac"]
        },
        "nan_counts": {column: int(data[column].isna().sum()) for column in CSV_COLUMNS},
        "path_leak": bool(detect_path_leak(data.to_csv(index=False))),
    }
    if not checks["columns_ok"] or checks["row_count"] <= 0 or checks["duplicate_timestamps"]:
        raise PvlibHandoffError("output_contract_error", "CSV output contract validation failed.")
    if any(checks["negative_counts"].values()) or any(checks["nan_counts"].values()):
        raise PvlibHandoffError("output_contract_error", "CSV output contains negative values or NaNs.")
    if checks["path_leak"]:
        raise PvlibHandoffError("path_leak", "CSV output appears to contain an absolute path.")
    return checks


def detect_path_leak(text: str) -> bool:
    return PATH_LEAK_PATTERN.search(text) is not None


def build_result(config: dict[str, Any], data: pd.DataFrame, validation: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "status": "ok",
        "failure_category": None,
        "data_source": "clear_sky_baseline",
        "data_classification": "synthetic_demo_data",
        "pvlib_version": pvlib.__version__,
        "csv_columns": CSV_COLUMNS,
        "row_count": int(len(data)),
        "site": {
            "latitude": float(config["latitude"]),
            "longitude": float(config["longitude"]),
            "timezone": str(config["timezone"]),
            "altitude": float(config["altitude"]),
        },
        "timeseries": {
            "start": str(config["start"]),
            "periods": int(config["periods"]),
            "frequency": str(config["frequency"]),
        },
        "assumptions": {
            "weather": "pvlib clear-sky baseline; not measured or forecast weather",
            "temperature_model": "sapm/open_rack_glass_glass",
            "dc_model": "pvwatts",
            "ac_model": "pvwatts",
            "aoi_model": "physical",
            "spectral_model": "no_loss",
            "surface_tilt": float(config["surface_tilt"]),
            "surface_azimuth": float(config["surface_azimuth"]),
            "pdc0": float(config["pdc0"]),
            "gamma_pdc": float(config["gamma_pdc"]),
        },
        "metrics": {
            "p_ac_max_w": float(data["p_ac"].max()),
            "p_ac_sum_wh": float(data["p_ac"].sum()),
            "p_dc_max_w": float(data["p_dc"].max()),
            "poa_global_max_w_m2": float(data["poa_global"].max()),
        },
        "outputs": {
            "csv": str(config["output_csv"]),
            "result_json": str(config["result_json"]),
            "validation_json": str(config["validation_json"]),
        },
        "validation": validation,
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_failure(config: dict[str, Any], category: str, message: str) -> None:
    payload = {
        "schema_version": "1.0",
        "status": "error",
        "failure_category": category,
        "message": message,
        "allowed_failure_categories": FAILURE_CATEGORIES,
    }
    if "result_json" in config:
        write_json(Path(str(config["result_json"])), payload)
    if "validation_json" in config:
        write_json(Path(str(config["validation_json"])), payload)


def main() -> int:
    config: dict[str, Any] = {}
    try:
        args = parse_args()
        config = load_config(args)
        validate_config(config)
        output_path = Path(str(config["output_csv"]))
        result_path = Path(str(config["result_json"]))
        validation_path = Path(str(config["validation_json"]))
        data = run_model(config)
        validation = validate_output(data)
        result = build_result(config, data, validation)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        data.to_csv(output_path, index=False)
        if detect_path_leak(output_path.read_text(encoding="utf-8")):
            raise PvlibHandoffError("path_leak", "Written CSV contains an absolute path.")
        write_json(result_path, result)
        write_json(validation_path, {"schema_version": "1.0", **validation, "status": "ok"})
        print(
            f"wrote {output_path} rows={len(data)} "
            "data_source=clear_sky_baseline data_classification=synthetic_demo_data"
        )
        return 0
    except PvlibHandoffError as exc:
        write_failure(config, exc.category, str(exc))
        print(f"{exc.category}: {exc}", file=sys.stderr)
        return 2
    except ModuleNotFoundError as exc:
        write_failure(config, "missing_dependency", str(exc))
        print(f"missing_dependency: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        write_failure(config, "runtime_error", str(exc))
        print(f"runtime_error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
