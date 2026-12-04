# 04: Decline curve analysis (DCA) and forecasts

## Concepts (explain in these words)

- **DCA scenario**: a named set of forecasts, such as "Budget 2026" or "P50 base". It holds many cases.
- **DCA case**: one forecast for one entity (a well, completion, formation, pattern group or node) and one
  phase (oil, gas or water), at a cadence (daily or monthly). Key outputs: `forecast_start_rate`,
  `forecast_eur`, `status`, `is_stale` (production changed after the fit).
- **Segments / decline model**: the Arps parameters (qi, Di, b) and terminal decline (Dmin).
- **Forecast points**: the forecast curve itself (`date, rate_oil, rate_gas, rate_water, cum_*`).
- **Auto-DCA**: a server-side batch job that fits many wells at once with a template.

## Where things live

| What | Property | Useful filters / actions |
|---|---|---|
| Scenarios | `obj_client.dca_scenarios` | filters `name`, `search`. Actions `rollup(id)` (summed forecast), `duplicate(id)` |
| Cases | `obj_client.dca_cases` | filters `scenario`, `well`, `well_in`, `entity_type`, `primary_phase`, `status`, `cadence` (choice filters need enums, see topic 01) |
| Forecast curve | `obj_client.forecast_points` | filters `case`, `scenario_tag` (default tag `base`) |
| Segments | `obj_client.segments` | |
| GOR/WOR ratios | `obj_client.ratios` | case actions `apply_ratios`, `wor_data` |
| Decline models library | `obj_client.decline_models` | `preview`, `approve`, `new_version`, `duplicate` |
| Batch auto-fit (v2) | `obj_client.auto_dca_v2` | `submit(...)`, `status(id)`, `results(id)` |
| Older auto-fit jobs | `obj_client.auto_fit` | `submit`, `status`, `results`, `cancel`, `gap_fill` |
| Fit runs history | `obj_client.fit_runs` | |
| Bulk import of external forecasts | `DcaImportBatchListService` | `upload` → `preview` → `resolve` → `commit` |

Case actions on `obj_client.dca_cases`: `fit(id, payload)`, `fit_preview`, `save_fit`,
`promote`, `discard`, `compare(id)`, `export(id, payload)`, `by_well`, `rematerialize`.

## Recipe: review a scenario (read-only)

```python
import pandas as pd

dict_config = {"str_scenario_name": "Budget 2026"}

# Find the scenario by name
obj_scen = obj_client.dca_scenarios.list(name=dict_config["str_scenario_name"])[0]

# One row per case: who, which phase, start rate, EUR and whether it needs re-fitting
df_cases = pd.DataFrame([o.to_dict() for o in obj_client.dca_cases.iter_all(scenario=obj_scen.id, page_size=500)])
df_cases[["id", "entity_name", "primary_phase", "status", "forecast_start_rate", "forecast_eur", "is_stale"]]

# Quick health check for the engineer
print("Cases:", len(df_cases), "| stale:", int(df_cases["is_stale"].sum()),
      "| total EUR:", round(df_cases["forecast_eur"].fillna(0).sum(), 1))
```

## Recipe: history + forecast chart for one well

```python
from datetime import date
import plotly.graph_objects as go

# Pick the oil case of the well inside the scenario
obj_well = obj_client.nodes.list(name="SACHA-A-001", node_type_code="well")[0]
df_well_cases = df_cases[df_cases["entity_name"] == "SACHA-A-001"]
int_case_id = int(df_well_cases.iloc[0]["id"])

# Forecast curve for that case
df_fc = pd.DataFrame([o.to_dict() for o in obj_client.forecast_points.iter_all(case=int_case_id, page_size=2000)])
df_fc["date"] = pd.to_datetime(df_fc["date"])

# Actual history to overlay (see topic 03 for the production query)
lst_comp_ids = [o.id for o in obj_client.completions.iter_all(well_ids=[obj_well.id])]
df_hist = pd.DataFrame([o.to_dict() for o in obj_client.completion_daily.iter_all(
    completion_ids=lst_comp_ids, date_from=date(2018, 1, 1), page_size=2000)])
df_hist["date"] = pd.to_datetime(df_hist["date"])
df_hist = df_hist.groupby("date", as_index=False)["oil_vol"].sum()

obj_fig = go.Figure()
obj_fig.add_trace(go.Scatter(x=df_hist["date"], y=df_hist["oil_vol"], mode="markers", name="Actual oil",
                             marker=dict(size=3, color="green")))
obj_fig.add_trace(go.Scatter(x=df_fc["date"], y=df_fc["rate_oil"], name="Forecast", line=dict(color="black", dash="dash")))
obj_fig.update_yaxes(type="log", title="Oil rate")
obj_fig.update_layout(title="SACHA-A-001: history vs forecast")
obj_fig.show()
```

## Recipe: scenario total forecast

```python
# Server-side sum of all cases in the scenario: quicker than downloading every curve
obj_rollup = obj_client.dca_scenarios.rollup(id=obj_scen.id)
```

The response may be a plain dict. Inspect it with `print(type(obj_rollup))`, then build a DataFrame.

## Running fits (WRITE: confirm the scenario first, and prefer a copy)

Suggest working on a copy so the official scenario stays untouched:
`obj_client.dca_scenarios.duplicate(id=obj_scen.id, name="Budget 2026 - test")`. Check the payload
with `help(obj_client.dca_scenarios.duplicate)`.

### Batch auto-fit (many wells)

```python
import time
from datetime import date

# Look at which fitting templates the team already uses, so we reuse the same one
print(df_cases["template_slug"].dropna().unique())

obj_job = obj_client.auto_dca_v2.submit(
    scenario_id=obj_scen.id,
    workspace_id=obj_client.workspace_id,
    template_slug="<template from the list above>",
    entity_type_filter=["well"],            # well | completion | formation | node | pattern_group
    # completion_ids=[...],                 # restrict to some completions
    config={
        "eliminate_zeros": True,            # drop zero/null rates before fitting
        "fit_from_peak": True,              # ignore ramp-up before peak rate
        "last_n_months": 36,                # fit only recent behaviour
        "economic_limit": 5.0,              # stop forecast below this rate
        "dmin": 0.05,                       # terminal decline 1/yr
        "forecast_horizon_days": 3650,
        "auto_apply_ratios": True,          # derive GOR/WOR to forecast gas & water
        "min_last_production_date": date(2025, 1, 1).isoformat(),  # skip long-shut wells
    },
)

# Wait for the server to finish and report progress to the user
while True:
    obj_status = obj_client.auto_dca_v2.status(id=obj_job.id)
    print(obj_status)
    if str(getattr(obj_status, "status", obj_status)).lower() in ("completed", "failed", "cancelled"):
        break
    time.sleep(10)

obj_results = obj_client.auto_dca_v2.results(id=obj_job.id)
```

Job fields to report: `status`, `progress_percent`, `completed_count`, `failed_count`, `total_count`
and `error_message`. After the job, rerun the review recipe and show the wells that failed or have
unusual EUR.

### Single-case refit

`obj_client.dca_cases.fit(id=int_case_id, payload={...})` takes a `segment` (Arps inputs),
`cadence`, `horizon_days` (default 365), `scenario_tag` and an optional `forecast_start_rate`. Read
`help(obj_client.dca_cases.fit)` and the `FitRequestRequest` model before building it. Use `fit_preview`
first (no save), then `save_fit` or `promote` once the engineer agrees.

## Interpreting results for the user

- **EUR** sanity: compare it to cumulative production to date. Flag EUR < cum (bad fit), b > 1.5,
  or an initial decline that is very high.
- `is_stale = True` means new production arrived after the fit, so suggest a refit.
- Monthly cadence fits use the monthly table, whose values are **rates**, not volumes (topic 03).
