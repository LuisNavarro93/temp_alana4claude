# 06: Field development planning (FDP) and economics

## Concepts

- **FDP scenario**: a development plan. It takes forecasts from a **DCA scenario**, adds **activities**
  (new wells, workovers, conversions) on a schedule, respects **facility capacities**, applies
  **uptime/planned downtime**, and values the result with a **price deck** and a **cost template**.
  Outputs: `aggregated_forecast`, `cashflow`, `kpis`, `validation_results`.
- **Price deck**: oil, gas, condensate and NGL prices over time.
- **Cost template**: opex per bbl/mcf, fixed costs, tariffs, working interest, royalties, tax,
  contingency, abandonment and discount rate.
- **Full-cycle economics** (`economics_full_cycle`): a fast fiscal model that turns a monthly production
  profile into NPV, IRR, payback, government take and more.

## Where things live

| What | Property | Filters / actions |
|---|---|---|
| FDP scenarios | `obj_client.fdp_scenarios` | filters `search`, `status`, `source_dca_scenario`, `price_deck`, `cost_template`. Actions: `calculate(id)`, `compare(scenario_ids=[...])`, `duplicate(id)`, `sync_from_dca(id)`, `staleness_info(id)`, `gantt(id)`, `check_capacity(id)`, `resolve_capacity(id)`, `optimize_preview(id)` / `optimize_apply(id)`, `import_opportunities(id)`, `expand_programs(id)`, `redistribute(id)` |
| Activities (drilling, workovers…) | `obj_client.activities` | `check_conflicts` |
| Activity programs and periods | `obj_client.activity_programs`, `obj_client.activity_program_periods` | |
| Wells in a plan | `obj_client.well_assignments` | |
| Facility capacity | `obj_client.facility_capacities` | `utilization` |
| Uptime / planned downtime | `obj_client.uptime_profiles`, `obj_client.planned_downtime_schedules` | |
| Constraints | `obj_client.scenario_constraints` | |
| Forecast profiles | `obj_client.forecast_profiles` | `latest` |
| Price decks | `obj_client.price_decks` | filter `is_active`. Action `clone(id)` |
| Cost templates | `obj_client.cost_templates` | `clone(id)` |
| Saved economic runs | `obj_client.saved_calculations` | |
| Full-cycle economics | `obj_client.economics_full_cycle` | `run(production, assumptions)` |
| Portfolio (multi-scenario KPIs) | `obj_client.portfolio_projects` | `aggregate(id)` |
| What-if / plan assembly automation | `obj_client.what_if`, `obj_client.fdp_assembly` | background jobs, `cancel` |

## Recipe: compare FDP scenarios (read-only)

```python
import pandas as pd

# All plans in the workspace with their status and when they were last calculated
df_fdp = pd.DataFrame([o.to_dict() for o in obj_client.fdp_scenarios.iter_all(page_size=200)])
df_fdp[["id", "name", "status", "source_dca_scenario_name", "price_deck_name",
        "cost_template_name", "well_count", "activity_count", "is_stale", "last_calculated_at"]]

# Side-by-side KPI comparison computed by the server
obj_cmp = obj_client.fdp_scenarios.compare(scenario_ids=[int_id_a, int_id_b])
```

`kpis` and `cashflow` on each scenario are nested structures. Inspect one with
`df_fdp.loc[0, "kpis"]` before you flatten it with `pd.json_normalize`.

## Recipe: refresh a plan (WRITE: confirm first)

1. `obj_client.fdp_scenarios.staleness_info(id=…)` tells you **why** a plan is out of date (DCA
   changed, prices changed…). Show this to the user.
2. If the DCA forecasts changed, run `obj_client.fdp_scenarios.sync_from_dca(id=…)`. This republishes
   the DCA forecasts and updates well assignments.
3. Run `obj_client.fdp_scenarios.calculate(id=…)` to recompute forecast, cashflow and KPIs.
4. Re-read the scenario and report the KPI changes against the previous values. Save the "before" values first.

Prefer `duplicate(id=…)` and work on the copy when the plan is an approved or locked one. Check
`lock_status` / `is_editable` first.

## Full-cycle economics (NPV / IRR from a production profile)

```python
import pandas as pd

# Monthly profile; oil_mbpd = THOUSANDS of barrels per day
# (from BOL/month: total / 30.4167 / 1000)
lst_production = [
    {"date": "2027-01-01", "oil_mbpd": 9.874, "wells_active": 509.0,
     "activities_started": 14.0, "workovers_started": 0.0, "wells_drilled": 0.0},
    # ... one row per month
]

# Only override what differs from the server defaults
dict_assumptions = {"benchmark_price": 65.0, "discount_rate": 0.10}

obj_result = obj_client.economics_full_cycle.run(production=lst_production, assumptions=dict_assumptions)

# Headline KPIs for the user
print(f"NPV: {obj_result.npv:,.1f} | IRR: {obj_result.irr} | payback (months): {obj_result.payback_months}")
print("Economic limit year:", obj_result.economic_limit_year)   # None = never reaches the limit

# Monthly cashflow table: revenue, royalty, opex, capex, taxes, fcf, discounted fcf
df_cash = pd.DataFrame([o.to_dict() for o in obj_result.monthly])
```

Other outputs: `max_exposure`, `pv_capex`, `pv_fiscal`, `government_take`, `total_capex`,
`total_fcf`, `gross_mboe` and `net_mboe`.

Assumption keys you can override (all optional): `benchmark_price`, `inflation`, `gas_price_floor`,
`gor`, `water_cut`, `income_tax_rate`, `carry_losses`, `lifting_per_boe`, `transport_per_bbl`,
`fixed_per_well_year_kusd`, `cost_per_activity_started_kusd`, `drill_cost_musd`, `workover_cost_musd`,
`facilities_per_capacity_musd`, `facilities_sustaining_musd`, `other_initial_musd`,
`acquisition_bonus_musd`, `facilities_dda_months`, `discount_rate`, `economic_limit_irreversible`,
`steam_cost_usd_ton`, `water_handling_usd_bbl`, plus nested `royalty` and `realization` rules.

`run` only calculates and does not save anything, so it is safe to call many times.

### Sensitivities: do them right

- **Rerun the model for every point.** Never scale the base NPV. The economic limit makes results
  jump, so linear scaling gives wrong tornado charts.
- **Breakeven price**: search by bisection, rerunning the model each time NPV crosses zero. Don't interpolate.

```python
import plotly.graph_objects as go

# Price sensitivity: one full re-run per price
lst_prices = [45, 55, 65, 75, 85]
lst_npv = [obj_client.economics_full_cycle.run(production=lst_production,
           assumptions={**dict_assumptions, "benchmark_price": flt_p}).npv for flt_p in lst_prices]
go.Figure(go.Scatter(x=lst_prices, y=lst_npv, mode="lines+markers")).update_layout(
    title="NPV vs benchmark price", xaxis_title="USD/bbl", yaxis_title="NPV").show()
```

For a tornado chart, vary each key assumption low/high with one run each, then sort the bars by
swing (`go.Bar(orientation="h")`).
