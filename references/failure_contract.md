# Failure Contract

All executable scripts should report failures using one of these stable categories:

```text
missing_dependency
invalid_site
invalid_timezone
invalid_timeseries
invalid_geometry
modelchain_error
output_contract_error
path_leak
runtime_error
```

Use the categories as follows:

- `missing_dependency`: Python package required by the skill is not installed.
- `invalid_site`: latitude or longitude is outside valid bounds.
- `invalid_timezone`: timezone cannot be resolved as an IANA timezone.
- `invalid_timeseries`: start, period count, frequency, order, duplicates, or timezone handling is invalid.
- `invalid_geometry`: PV geometry or capacity inputs are physically invalid.
- `modelchain_error`: pvlib `ModelChain` failed after inputs passed validation.
- `output_contract_error`: generated CSV or JSON does not match the public output contract.
- `path_leak`: public artifact contains a local absolute path or file URI.
- `runtime_error`: unexpected error not covered by the categories above.

Machine-readable artifacts should use:

```json
{
  "status": "error",
  "failure_category": "invalid_timezone",
  "message": "Invalid timezone: Example/Bad"
}
```
