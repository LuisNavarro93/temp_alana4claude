# 09: Legacy `alanapy` package (old notebooks)

`alanapy/` is the **old** hand-written SDK (pip package `alanapy` 1.3.2). It's in maintenance mode.
Users usually meet it in existing notebooks that contain lines like these:

```python
from alanapy.alanapy import Singleton, Datasource, DCA, FDP, Economics
Singleton.initialize(token, "https://<server>")
obj_ds = Datasource()
obj_ds.getWells().df
```

## What to tell the user

- It still works **only** against servers that expose the old endpoints (`/api/datasource/wellmaster/`,
  `/api/dca/dcamaster/`, `/api/fdp/fdpmaster/`, `/api/economics/...master/`). On newer Alana servers
  those calls may return 404, in which case move the notebook to `alanaclient`.
- **New work should use `alanaclient`** (topics 01–07). Don't mix the two in one notebook.
- Its charts use matplotlib/bokeh/folium. When you rewrite a chart, use Plotly.

## How the old package is organised

| Class | Typical methods |
|---|---|
| `Singleton.initialize(token, root_url)` | One-time login; all classes share it |
| `General` | `createWorkspaceMaster`, `getWorkspaceMaster` |
| `Datasource` | `getWells(field_name)`, `getFieldMaster`, `getFormationMaster`, `getMonthlyProduction(well_names, only_last_values, should_aggregate)`, `getDailyProduction(well_name)`, `getFieldMonthlyProduction(field_names)`, `getWellDeviation`, `getWellIntervention`, `getWellPressure`, `getWellStatus`, `getWellCompletion`, `importDataSource(tablename, df)`, and create/edit/delete for well, field and formation masters |
| `DCA` | `createDCAMaster`, `runDCA(dict)` (fits many wells), `autoDCA`, `getDCAMaster`, `getDCACases`, `fitForecastDCA`, `saveDCA` |
| `FDP` | `createFDPMaster`, `createFDPCase`, `runFDP(name)`, `getFDPCases`, downtime cases |
| `Economics` | `runEconomics`, plus masters and cases for economic forecasts, capex, opex, price decks, economic models and abandonment |
| `WellType`, `Petrophysics` (`getLAS`), `AIML`, `Forecast` | Dynamic-app helpers |

Results come back as parser objects: `.df` gives a DataFrame, `.list` a list of dicts, and some offer
`.plot()` or `.map()`.

## Migration cheat-sheet (old → new)

| Old (`alanapy`) | New (`alanaclient`) |
|---|---|
| `Singleton.initialize(token, url)` | `AlanaClient(base_url=url, token=token, prefix="Token", workspace_id=…)` |
| `Datasource().getWells()` | `obj_client.nodes.iter_all(node_type_code="well")` |
| `getFieldMaster()` | `obj_client.nodes.iter_all(node_type_code="field")` |
| `getWellCompletion(well)` | `obj_client.completions.iter_all(well_ids=[id])` |
| `getDailyProduction(well)` | `obj_client.completion_daily.iter_all(completion_ids=[…], date_from=…, date_to=…)` |
| `getMonthlyProduction([...])` | `obj_client.completion_monthly.iter_all(completion_ids=[…])` (values are rates) |
| `getFieldMonthlyProduction([...])` | `obj_client.aggregated_monthly.iter_all(node_ids=[field_id])` |
| `importDataSource(table, df)` | CSV import job or `bulk_upsert` (topic 03) |
| `getWellDeviation` | `obj_client.well_trajectories` |
| `getWellIntervention` | `obj_client.datasource_well_events` |
| `DCA().runDCA(...)` | `obj_client.auto_dca_v2.submit(...)` (topic 04) |
| `getDCACases(master)` | `obj_client.dca_cases.iter_all(scenario=…)` |
| `FDP().runFDP(name)` | `obj_client.fdp_scenarios.calculate(id=…)` (topic 06) |
| `Economics().runEconomics(...)` | `obj_client.economics_full_cycle.run(...)` (topic 06) |
| `createPriceDeckMaster` / `createOpexMaster` / `createCapexMaster` | `obj_client.price_decks` / `obj_client.cost_templates` |

When you migrate a notebook, keep the old notebook untouched, create a new one beside it, and compare
a few numbers (well count, last month's oil) between the two before switching.
