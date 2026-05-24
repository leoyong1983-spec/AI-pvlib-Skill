---
name: ai-pvlib-skill
description: Use when Codex needs to build, run, audit, or package pvlib-based photovoltaic modeling workflows, including weather/time-series preparation, solar position, irradiance transposition, fixed-tilt or tracking PVSystem and ModelChain simulations, AC/DC output checks, tilt or azimuth sweeps, and standardized PV output handoff to PySAM, REopt, storage optimization, or other downstream tools. Keep battery SOC, storage dispatch, battery degradation, and financial optimization outside this skill unless preparing or validating a PV generation handoff.
---

# AI pvlib Skill

## Boundary

Use `pvlib` as the photovoltaic modeling layer. Keep this skill focused on:

- solar position and clear-sky/weather time series preparation
- irradiance decomposition, transposition, AOI, spectral, and temperature effects
- fixed-tilt, single-axis tracking, `PVSystem`, `Array`, and `ModelChain` workflows
- AC/DC generation curves, parameter sweeps, QA checks, and reproducible exports
- handoff files for PySAM, REopt, storage optimization, or custom optimizers

Do not turn this skill into a storage controller. For battery SOC, charge/discharge constraints, degradation, tariff arbitrage, or microgrid economic dispatch, export PV generation and route the task to a storage/PySAM/optimization skill or tool.

## Default Workflow

1. Identify the modeling task: resource check, single-site simulation, design sweep, tracking study, validation, or handoff export.
2. Collect minimum inputs: latitude, longitude, timezone, timestamps, weather source or clear-sky assumption, surface tilt/azimuth or tracker geometry, DC capacity, module/inverter model choice, temperature model, and output path.
3. Verify time series first: timezone-aware index, monotonic timestamps, consistent frequency, SI units, nonnegative irradiance, realistic temperature and wind ranges.
4. Prefer high-level `ModelChain` for complete PV runs. Use lower-level modules only when the user asks for a specific modeling step or diagnostic.
5. Use clear-sky data only as a fallback or baseline. Label it clearly in outputs and summaries.
6. Export clean tabular outputs when downstream control or optimization is likely.
7. Validate results before delivery: night AC near zero, daytime shape plausible, no unexpected NaN blocks, AC not materially above inverter rating unless clipping assumptions explain it, and timestamps match the requested timezone.

## Implementation Pattern

Use project-local environments when available. If a `.venv` exists in the working directory, prefer:

```powershell
.\.venv\Scripts\python.exe
```

For a minimal fixed-tilt PVWatts-style run, use `Location`, `Array`, `FixedMount`, `PVSystem`, and `ModelChain`. Keep scripts explicit about assumptions instead of hiding defaults.

For parameter sweeps, vary one design surface at a time unless the user asks for multi-variable optimization. Store each candidate's annual or period-total AC energy, clipping proxy, and core assumptions in a table.

## Bundled Resources

- `scripts/requirements-pvlib.txt`: minimal runtime dependency set for isolated review or acceptance runs.
- `scripts/pvlib_smoke.py`: verify that `pvlib` imports and a minimal ModelChain run completes.
- `scripts/export_pvlib_handoff.py`: generate a compact PV generation CSV plus `pvlib_result.json` and `validation_summary.json` using clear-sky weather and PVWatts-style assumptions.
- `scripts/readiness_check.py`: verify required files, JSON resources, Python packages, labels, and failure contract before a full run.
- `scripts/run_acceptance.py`: run the demo config end to end and verify CSV contract, JSON artifacts, and public-safe output.
- `scripts/public_safe_check.py`: scan public artifacts for local absolute path leaks.
- `schemas/input_schema.json`: JSON contract for demo and runner config inputs.
- `schemas/output_schema.json`: JSON contract for the machine-readable result artifact.
- `examples/demo_config.json`: public-safe Shanghai demo using clear-sky synthetic baseline data.
- `references/handoff_interfaces.md`: read when handing PV output to PySAM, REopt, storage dispatch, or custom optimization.
- `references/failure_contract.md`: read when mapping readiness, model, output, and safety failures to stable categories.

## Readiness And Acceptance

For review-stage hardening, run:

```powershell
python -m pip install -r scripts\requirements-pvlib.txt
python scripts\readiness_check.py --output _scratch\acceptance\readiness_summary.json
python scripts\run_acceptance.py
```

The acceptance run must produce ignored scratch artifacts:

```text
_scratch/acceptance/pvlib_handoff_demo.csv
_scratch/acceptance/pvlib_result.json
_scratch/acceptance/validation_summary.json
_scratch/acceptance/public_safe_summary.json
_scratch/acceptance/acceptance_summary.json
```

Generated demo artifacts must be labeled as `data_source=clear_sky_baseline` and `data_classification=synthetic_demo_data`.

## Output Contract

When preparing data for downstream tools, prefer this column set:

```text
timestamp, ghi, dni, dhi, temp_air, wind_speed, poa_global, p_dc, p_ac
```

Use watts for instantaneous power, Wh or kWh for interval energy only when explicitly derived, degrees for angles, Celsius for temperature, and m/s for wind speed. Include timezone information in `timestamp`.

For machine-readable review, include a sidecar `pvlib_result.json` matching `schemas/output_schema.json`, and a `validation_summary.json` with output-contract checks.

Stable failure categories are:

```text
missing_dependency, invalid_site, invalid_timezone, invalid_timeseries,
invalid_geometry, modelchain_error, output_contract_error, path_leak, runtime_error
```

## Reporting

State the model assumptions, input data source, period, timezone, installed `pvlib` version, and validation checks run. If the result is clear-sky-only, say so directly. If the user asks about storage, explain that the PV output is ready for handoff and identify the next tool rather than adding storage logic here.
