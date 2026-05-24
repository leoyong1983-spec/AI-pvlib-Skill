# Handoff Interfaces

Use this reference when PV generation from `pvlib` needs to feed PySAM, REopt, storage dispatch, or a custom optimizer.

## Standard PV Generation CSV

Preferred columns:

```text
timestamp, ghi, dni, dhi, temp_air, wind_speed, poa_global, p_dc, p_ac
```

Units:

- `timestamp`: ISO 8601 string with timezone offset or named timezone preserved by the source system
- `ghi`, `dni`, `dhi`, `poa_global`: W/m2
- `temp_air`: degC
- `wind_speed`: m/s
- `p_dc`, `p_ac`: W

Rules:

- Keep one row per interval start time unless the receiving tool explicitly wants interval end time.
- Do not silently convert power to energy. If energy is needed, add a separate derived column such as `e_ac_kwh`.
- Keep clear-sky outputs labeled as `data_source=clear_sky_baseline` and `data_classification=synthetic_demo_data`, not measured or forecast weather.
- Preserve missing data markers when they represent real data gaps; only fill gaps when the receiving model requires it and record the fill method.

For public handoff, write these sidecars next to the CSV:

- `pvlib_result.json`: machine-readable model assumptions, pvlib version, metrics, output paths, and validation block.
- `validation_summary.json`: output-contract checks, including column order, row count, timezone presence, negative counts, NaN counts, and path-leak status.

## PySAM Handoff

Use PySAM when the task needs SAM-style PV, battery, or financial models. `pvlib` can provide weather-derived PV generation curves or sanity-check PySAM outputs, but PySAM should own SAM-specific battery dispatch, degradation, and financial logic.

Recommended handoff:

- weather series: `ghi`, `dni`, `dhi`, `temp_air`, `wind_speed`
- site metadata: latitude, longitude, timezone, elevation if known
- PV reference output: `p_ac` from pvlib for comparison, not as a forced PySAM replacement unless the workflow is external dispatch only

## REopt Handoff

Use REopt when the task is capacity planning, resilience, or techno-economic optimization for PV, storage, grid, generator, or load combinations.

Recommended handoff:

- PV production factor or AC generation profile normalized by DC or AC capacity
- load profile with the same interval frequency and timezone
- tariff, outage, emissions, or resilience assumptions handled in the REopt layer

## Custom Storage Optimization Handoff

Keep storage control outside the pvlib skill. For custom optimizers, pass:

- `p_ac` as available PV AC power
- load profile, tariff, export limits, battery capacity, power limits, efficiencies, SOC limits, and initial SOC as separate inputs
- objective definition outside the pvlib script, such as cost minimization, self-consumption maximization, or export smoothing

Minimum checks before handoff:

- `timestamp` frequency is constant
- no duplicate timestamps
- PV and load profiles align exactly
- no negative `p_ac` values unless intentionally modeling parasitic consumption
- power and energy units are not mixed
- public artifacts contain no local absolute paths or file URIs
