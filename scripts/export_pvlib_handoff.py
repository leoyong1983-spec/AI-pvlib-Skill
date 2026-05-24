#!/usr/bin/env python
"""Export a lightweight pvlib PV generation handoff CSV."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from pvlib.location import Location
from pvlib.modelchain import ModelChain
from pvlib.pvsystem import Array, FixedMount, PVSystem
from pvlib.temperature import TEMPERATURE_MODEL_PARAMETERS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lat", type=float, required=True, help="Latitude in decimal degrees.")
    parser.add_argument("--lon", type=float, required=True, help="Longitude in decimal degrees.")
    parser.add_argument("--tz", required=True, help="IANA timezone, for example Asia/Shanghai.")
    parser.add_argument("--start", required=True, help="Start timestamp, for example 2026-06-01.")
    parser.add_argument("--periods", type=int, default=24, help="Number of periods to simulate.")
    parser.add_argument("--freq", default="1h", help="Pandas frequency string, for example 1h or 15min.")
    parser.add_argument("--altitude", type=float, default=0.0, help="Site altitude in meters.")
    parser.add_argument("--surface-tilt", type=float, default=25.0, help="Fixed surface tilt in degrees.")
    parser.add_argument("--surface-azimuth", type=float, default=180.0, help="Surface azimuth in degrees.")
    parser.add_argument("--pdc0", type=float, default=1000.0, help="PVWatts DC rating in W.")
    parser.add_argument("--gamma-pdc", type=float, default=-0.003, help="PVWatts temperature coefficient.")
    parser.add_argument("--temp-air", type=float, default=25.0, help="Constant dry-bulb temperature in degC.")
    parser.add_argument("--wind-speed", type=float, default=1.0, help="Constant wind speed in m/s.")
    parser.add_argument("--output", required=True, help="Output CSV path.")
    return parser.parse_args()


def run(args: argparse.Namespace) -> pd.DataFrame:
    location = Location(args.lat, args.lon, tz=args.tz, altitude=args.altitude)
    times = pd.date_range(args.start, periods=args.periods, freq=args.freq, tz=args.tz)
    weather = location.get_clearsky(times)
    weather["temp_air"] = args.temp_air
    weather["wind_speed"] = args.wind_speed

    temp_params = TEMPERATURE_MODEL_PARAMETERS["sapm"]["open_rack_glass_glass"]
    array = Array(
        mount=FixedMount(surface_tilt=args.surface_tilt, surface_azimuth=args.surface_azimuth),
        module_parameters={"pdc0": args.pdc0, "gamma_pdc": args.gamma_pdc},
        temperature_model_parameters=temp_params,
    )
    system = PVSystem(arrays=[array], inverter_parameters={"pdc0": args.pdc0})
    model = ModelChain(
        system,
        location,
        dc_model="pvwatts",
        ac_model="pvwatts",
        aoi_model="physical",
        spectral_model="no_loss",
    )
    model.run_model(weather)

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


def main() -> None:
    args = parse_args()
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = run(args)
    data.to_csv(output_path, index=False)
    print(f"wrote {output_path} rows={len(data)}")


if __name__ == "__main__":
    main()
