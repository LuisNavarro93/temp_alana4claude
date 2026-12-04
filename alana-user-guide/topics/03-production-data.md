# 03: Production data (read, chart, export, upload)

## The kinds of production data

| Data | Property | Granularity | Key fields |
|---|---|---|---|
| Per-completion daily | `obj_client.completion_daily` | day | filters `completion_ids=[…]`, `date_from`, `date_to` (dates). Fields: `completion_fk, date, oil_vol, gas_vol, wat_vol, wat_inj, gas_inj, water_cut, gor, wor, tubing_press, casing_press, on_stream_hrs, *_cum` |
| Per-completion monthly | `obj_client.completion_monthly` | month | filters `completion_ids`, `min_date`, `max_date`. Same `*_vol` / `*_cum` fields |
| Roll-ups per node (well, platform, field) | `obj_client.aggregated_daily`, `obj_client.aggregated_monthly` | day / month | filter `node_ids=[…]` (monthly also `year`, `year_gte`, `year_lte`, `month`). `*_vol`, `*_cum` |
| Roll-ups per formation | `obj_client.formation_production_daily` / `_monthly` | | monthly filters `formation_ids`, `year_from`, `year_to` |
| Pattern groups (injector/producer patterns) | `obj_client.pattern_groups` + `production_surveillance_pattern_aggregates_daily/monthly` | | |
| High-frequency sensors (ESP Hz, intake pressure, BFPD…) | `obj_client.timeseries_channels` (channels), `TagTimeSeriesValueService` (read samples), `obj_client.timeseries` (upload samples) | seconds–hours | `timestamp, value, quality_flag` |
| Well tests | `obj_client.well_tests` | per test | |

### ⚠️ Units gotcha: tell the user whenever they look at monthly data

On **monthly** tables (`completion_monthly`, `aggregated_monthly`), the `*_vol` fields are **daily-average
rates** (e.g. bbl/d averaged over the month), **not monthly totals**, despite the name.
Cumulatives (`*_cum`) are true totals. To get a monthly volume, multiply the rate by the days in the month
(or by producing days, depending on how the monthly row was built).

## Recipe: daily production for one well, as a table and a chart

```python
from datetime import date
import pandas as pd
import plotly.graph_objects as go

dict_config = {"str_well_name": "SACHA-A-001", "tup_dates": (date(2024, 1, 1), date(2024, 12, 31))}

# Find the well's completions; production is stored per completion
obj_well = obj_client.nodes.list(name=dict_config["str_well_name"], node_type_code="well")[0]
lst_comp_ids = [obj_c.id for obj_c in obj_client.completions.iter_all(well_ids=[obj_well.id])]

# Pull daily records for all completions of the well within the date window (dates must be date objects)
df_daily = pd.DataFrame([obj_rec.to_dict() for obj_rec in obj_client.completion_daily.iter_all(
    completion_ids=lst_comp_ids, date_from=dict_config["tup_dates"][0],
    date_to=dict_config["tup_dates"][1], page_size=1000)])
df_daily["date"] = pd.to_datetime(df_daily["date"])

# Sum completions to a well-level daily rate for the chart
df_well = df_daily.groupby("date", as_index=False)[["oil_vol", "gas_vol", "wat_vol"]].sum()

obj_fig = go.Figure()
obj_fig.add_trace(go.Scatter(x=df_well["date"], y=df_well["oil_vol"], name="Oil", line=dict(color="green")))
obj_fig.add_trace(go.Scatter(x=df_well["date"], y=df_well["wat_vol"], name="Water", line=dict(color="blue")))
obj_fig.add_trace(go.Scatter(x=df_well["date"], y=df_well["gas_vol"], name="Gas", yaxis="y2", line=dict(color="red")))
obj_fig.update_layout(title=f"{dict_config['str_well_name']} daily production",
                      yaxis=dict(title="Liquid rate"), yaxis2=dict(title="Gas rate", overlaying="y", side="right"))
obj_fig.show()
```

Offer a log-scale y-axis (`obj_fig.update_yaxes(type="log")`) for decline review.

## Recipe: field-level monthly production (already rolled up)

```python
# Aggregated tables give field/platform totals without summing wells yourself
obj_field = obj_client.nodes.list(name="SACHA", node_type_code="field")[0]
df_field = pd.DataFrame([o.to_dict() for o in obj_client.aggregated_monthly.iter_all(
    node_ids=[obj_field.id], year_gte=2020, page_size=1000)])
```

Remember: the monthly `*_vol` values here are daily-average rates (see the units gotcha above).

Quick summaries without downloading everything: `obj_client.completion_daily.production_summary(...)`
and `obj_client.completion_daily.counts(...)`.

## Export

```python
# Excel for sharing with people who don't use Python
df_well.to_excel("outputs/sacha_a_001_daily.xlsx", index=False)
# Interactive chart that opens in any browser
obj_fig.write_html("outputs/sacha_a_001_daily.html")
```

## Uploading production (WRITE: confirm workspace, wells and date range first)

### Option A: a CSV/Parquet file (best for non-developers)

The server validates and loads the file in the background. Targets: `completion_daily`,
`completion_monthly` and `well_test`. Modes: `upsert` (default: insert new rows, update existing ones),
`insert_only`, and `replace` (⚠️ overwrites).

```python
import time
from alanaclient.alana_evolve_api_client.api.api import (
    api_datasource_import_jobs_create, api_datasource_import_jobs_retrieve)
from alanaclient.alana_evolve_api_client.models.import_job_create_request import ImportJobCreateRequest
from alanaclient.alana_evolve_api_client.models.target_model_179_enum import TargetModel179Enum
from alanaclient.alana_evolve_api_client.types import File

str_csv_path = "data/production_daily.csv"
int_workspace_id = obj_client.workspace_id

# Upload the file as a background import job
with open(str_csv_path, "rb") as obj_file:
    obj_job = api_datasource_import_jobs_create.sync(
        client=obj_client,
        workspace_id=int_workspace_id,
        body=ImportJobCreateRequest(
            file=File(payload=obj_file, file_name="production_daily.csv", mime_type="text/csv"),
            workspace_id=int_workspace_id,
            target_model=TargetModel179Enum.COMPLETION_DAILY,
            # column_mapping={"Fecha": "date", "Petroleo": "oil_vol"},  # if headers differ
            # date_format="%d/%m/%Y",                                   # if dates aren't YYYY-MM-DD
        ),
    )

# Poll until the server finishes validating and loading
while obj_job.status.value in ("pending", "validating", "processing"):
    time.sleep(3)
    obj_job = api_datasource_import_jobs_retrieve.sync(client=obj_client, id=obj_job.id,
                                                       workspace_id=int_workspace_id)

print(obj_job.status.value, "created:", obj_job.created_count, "updated:", obj_job.updated_count)
if obj_job.status.value == "failed":
    print(obj_job.error_message, obj_job.validation_errors)
```

Expected CSV columns match the model fields (`completion_fk, date, oil_vol, gas_vol, wat_vol…`).
Use `column_mapping` when the user's spreadsheet has other headers. Before uploading, look at the
file with pandas and show the user the first rows and the date range.

### Option B: rows already in a DataFrame

```python
# Convert the table to records; NaN must become None or the server rejects the row
lst_records = df_upload.astype(object).where(df_upload.notna(), None).to_dict("records")
obj_client.completion_daily.bulk_upsert(lst_records)   # or bulk_create for brand-new data
```

Send large tables in chunks of about 5,000 rows.

### After uploading: refresh the roll-ups

Field and platform totals don't always update automatically yet. Run a recompute for the affected
period (write operation):

```python
obj_result = obj_client.aggregated_daily.recompute(
    workspace_id=obj_client.workspace_id, date_from="2024-01-01", date_to="2024-01-31")
print(obj_result.status, obj_result.stats)
```

Monthly works the same way with `obj_client.aggregated_monthly.recompute(..., months=[YearMonthRequest(year=2024, month=1)])`.
Monthly-from-daily is built with `obj_client.completion_monthly.build_from_daily(...)`.
Never call `.create()` on the aggregated tables, because the server answers 405.

## Time-series (sensor) data

```python
from datetime import datetime
from alanaclient.services.datasource.service import TagTimeSeriesValueService

# Channels describe one signal on one asset (e.g. ESP frequency on well X); the list has no
# asset filter, so pull all channels and keep the well's ones with pandas
df_channels = pd.DataFrame([o.to_dict() for o in obj_client.timeseries_channels.iter_all(page_size=1000)])
df_well_channels = df_channels[df_channels["asset"] == obj_well.id]

# Valid signal codes (BFPD, BOPD, P_INTAKE_PSIG, ESP_FREQ_HZ, …): read-only reference list
df_tag_types = pd.DataFrame([o.to_dict() for o in obj_client.tag_types.iter_all()])

# Read samples of one channel in a time window (the upload facade obj_client.timeseries cannot read)
obj_ts_values = TagTimeSeriesValueService(obj_client)
df_samples = pd.DataFrame([o.to_dict() for o in obj_ts_values.iter_all(
    tag=int_channel_id, timestamp_gte=datetime(2025, 3, 1), page_size=5000)])
```

Uploading samples (write) **must** use the facade below, because the generic bulk call fails:

```python
dict_result = obj_client.timeseries.bulk_append(
    channel_id=int_channel_id,
    samples=[{"ts": "2025-03-22T19:00:00-05:00", "value": 58.2, "quality": "good"}],
)   # chunked and retried automatically; re-sending the same timestamps is harmless ("skipped")
print(dict_result)   # {"created", "skipped", "errors", "chunks"}
```
