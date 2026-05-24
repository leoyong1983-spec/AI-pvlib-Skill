#!/usr/bin/env python
"""Smoke test for a minimal pvlib ModelChain workflow."""

from __future__ import annotations

import pandas as pd
import pvlib
from pvlib.location import Location
from pvlib.modelchain import ModelChain
from pvlib.pvsystem import Array, FixedMount, PVSystem
from pvlib.temperature import TEMPERATURE_MODEL_PARAMETERS


def main() -> None:
    location = Location(
        latitude=31.2304,
        longitude=121.4737,
        tz="Asia/Shanghai",
        altitude=4,
        name="Shanghai",
    )
    times = pd.date_range("2026-06-01 00:00", periods=24, freq="1h", tz=location.tz)
    weather = location.get_clearsky(times)
    weather["temp_air"] = 25.0
    weather["wind_speed"] = 1.0

    temp_params = TEMPERATURE_MODEL_PARAMETERS["sapm"]["open_rack_glass_glass"]
    array = Array(
        mount=FixedMount(surface_tilt=25, surface_azimuth=180),
        module_parameters={"pdc0": 1000.0, "gamma_pdc": -0.003},
        temperature_model_parameters=temp_params,
    )
    system = PVSystem(arrays=[array], inverter_parameters={"pdc0": 1000.0})
    model = ModelChain(
        system,
        location,
        dc_model="pvwatts",
        ac_model="pvwatts",
        aoi_model="physical",
        spectral_model="no_loss",
    )
    model.run_model(weather)

    ac = model.results.ac.fillna(0.0)
    print(f"pvlib={pvlib.__version__}")
    print(f"rows={len(ac)}")
    print(f"ac_max_w={ac.max():.3f}")
    print(f"ac_sum_wh={ac.sum():.3f}")


if __name__ == "__main__":
    main()
