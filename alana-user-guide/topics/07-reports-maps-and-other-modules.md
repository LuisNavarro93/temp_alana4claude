# 07: Reports, maps, reservoir locations and other engineering modules

## Reports

| What | Property | Actions |
|---|---|---|
| Report templates | `obj_client.templates` | `report_types()`, `validate(payload)`, `resolve_wells(payload)`, `generate(id, payload)` |
| Generated reports | `obj_client.generated` | `download(id)` (.docx) |
| Background report jobs | `obj_client.automation_reports` | `download`, `cancel` |

`generate` with format `markdown` or `docx` creates a stored report and returns its `id`.
Format `excel` returns the file directly. The payload can override the date range and the well
selection.

```python
import pandas as pd

# See which report templates exist before generating anything
df_tpl = pd.DataFrame([o.to_dict() for o in obj_client.templates.iter_all()])
df_tpl[["id", "name"]]

# Generate a report from a template (creates a record visible to the team; confirm first)
obj_rep = obj_client.templates.generate(id=int_template_id, payload={"format": "docx"})
```

To save a downloaded `.docx`, check what `obj_client.generated.download(id=...)` returns (bytes or a
response object), then write it with `open("outputs/report.docx", "wb")`. If the result is `None`, the
endpoint streamed a file the SDK couldn't parse. In that case, call the raw module
`api_reports_generated_download_retrieve.sync_detailed(...)` and use `.content`.

## Maps and spatial layers

Two apps have map layers, so the names carry a prefix:

- `obj_client.datasource_spatial_layers`: asset-level layers. Filters `asset_node` and
  `include_descendants=True` (layers of the node *and everything below it*).
  `feature_collection(...)` returns GeoJSON (a plain dict). `upload_shapefile`, `sources`.
- `obj_client.production_surveillance_spatial_layers`: surveillance map layers.

```python
import plotly.graph_objects as go

# GeoJSON of every layer under a field, cropped to a bounding box (lon_min,lat_min,lon_max,lat_max)
dict_fc = obj_client.datasource_spatial_layers.feature_collection(
    asset_node=int_field_id, include_descendants=True, bbox="-72,9,-71,10")

# Each feature says which asset it belongs to (None = global layer)
for dict_feat in dict_fc["features"][:5]:
    print(dict_feat["properties"]["asset_node_name"], dict_feat["geometry"]["type"])
```

Plot polygons with `go.Choroplethmap`/`go.Scattermap` from the GeoJSON, or combine them with the well
map from topic 02.

## Reservoir locations (global reference table)

`obj_client.reservoir_locations` maps a reservoir code (`codigo_yacimiento`) to latitude/longitude.
Everyone can read it. **Writing requires an admin token.**

```python
# Admin only: idempotent, so re-running updates instead of duplicating
dict_res = obj_client.reservoir_locations.bulk_create(
    items=[{"codigo_yacimiento": "ABC-123", "lat": 9.123, "lon": -71.456, "geocode_source": "operator"}],
    geocode_version="2026-04-26")
print(dict_res)   # {"created", "updated", "skipped", "errors", "chunks"}
```

The reserves intelligence app (`bundles`, `entries`, `reservoirs`, `ranking_configs`, `cohorts`,
`aggregates`, `classification_map`) is reachable through these `obj_client` properties as well.

## Other engineering modules (short map)

Each module follows the same pattern: list the studies or analyses, `get` one, and look at
`.to_dict()`. Use the filter helper from topic 01 before filtering.

| Module | What it does | Main properties |
|---|---|---|
| Material balance | Tank models, drive indices, Campbell plots | `material_balance_studies`, `material_balance_results`, `tanks`, `connections`, `engine_runs` |
| Flowing material balance (FMB) | In-place volumes from flowing data | `fmb_scenarios`, `fmb_cases`, `fmb_results` |
| PVT analysis | Fluid property correlations and tables | `pvtanalysis_analyses`, `pvtanalysis_results`, `correlations`, `tables` |
| RTA | Rate-transient analysis | `rta_analyses` |
| MDT / formation tests | Pressure points, gradients | `mdt_pressure_points`, `mdtanalysis_analyses`, `formation_test_analysis_analyses` |
| Petrophysics | Interpretations, QC, push to FMB | `petrophysics_interpretations` (`duplicate`, `production_qc`, `push_to_fmb`), `petro_qc_reports` |
| PLT | Production logging interpretations | `plt_interpretations` |
| Waterflood (CRM) | Injector-producer connectivity | `waterflood_runs`, `connectivity` |
| History matching | Simulation match projects and observations | `history_matching_projects`, `iterations`, `observed_configs`, `rft_observations`, `plt_observations` |
| Simulation post-processing | Simulator vectors (FOPR, WOPR…), exports | `postprocessing_cases`, `vectors` (filter `case`, `asset_type`, `quantity_name`), `exports`, `rft_surveys` |
| Infill planning | New-location studies | `infill_planner_studies`, `locations` |
| Type curves | Analog/type forecasts | `typeforecast_forecasts` |
| Analytical forecast | Scenario masters, rollups, WOR | `analyticalforecast_scenarios`, `analyticalforecast_cases`, `rollups`, `wor` |
| Production allocation | Allocation scenarios and versions | `production_allocation_scenarios` |
| Reserves | Reserves reports | `reserves_reports` |
| Stimulation | Frac/acid designs | `designs` |
| Opportunities / portfolio | Opportunity scenarios, portfolio studies | `opportunity_scenarios`, `portfolio_projects`, `portfolio_studies`, `portfolio_cases` |
| Collaboration | Comments, notifications, kanban boards | `comments`, `notifications`, `boards`, `cards` |
| Documents | Document library | `documents` |
| Users and teams | Who has access | `users`, `teams`, `workspace_team_access`, `users_me` |

If a property name in this table raises `AttributeError`, run
`print([str_n for str_n in dir(obj_client) if "<keyword>" in str_n])` to find the current name.
Names collide across apps, so some carry an app prefix.
