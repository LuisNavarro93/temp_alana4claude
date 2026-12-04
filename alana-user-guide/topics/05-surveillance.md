# 05: Production surveillance, alerts and opportunities

Surveillance answers "which wells need attention today?". It covers metrics per well, threshold rules,
the alerts they raise, ranked **intervention opportunities** (candidates for workover, stimulation or
artificial-lift changes), well event timelines, saved dashboard views, and map layers.

## Where things live

| What | Property | Filters / actions |
|---|---|---|
| Alerts raised | `obj_client.metric_alerts` | filters `is_acknowledged` (bool), `severity`, `alert_type` (enums). Actions `dashboard()` (summary), `acknowledge(id, payload)` |
| Threshold rules | `obj_client.alert_thresholds` | filters `well_id`, `is_enabled`, `metric_type`, `threshold_type`. Actions `by_well`, `toggle(id)` |
| Alert policies / notification routes | `obj_client.alert_policies`, `obj_client.alert_routes` | `toggle(id)`, routes `test(id)` |
| Calculated metrics | `obj_client.production_metrics` | `by_well` |
| Detected production patterns | `obj_client.production_patterns` | `active()` |
| Intervention opportunities | `obj_client.intervention_opportunities` | filters `well`, `status`, `opportunity_type`, `priority_score`. Action `decide(id, payload)` |
| Batch analyses | `obj_client.batch_analysis` | `comparative_analysis`, `pattern_correlation`, `cancel` |
| Well events timeline | `obj_client.production_surveillance_well_events` | `timeline()`, `summary()`, `by_well`, `by_category` |
| Saved dashboard views | `obj_client.views` | `my_views()`, `shared()`, `duplicate`, `toggle_share` |
| Map layers | `obj_client.production_surveillance_spatial_layers` | `by_type`, `upload_shapefile`, `toggle_visibility` |
| Pattern groups (waterflood patterns) | `obj_client.pattern_groups` | `aggregate`, `estimate_static_pressure`, `import_reservoir_press` |
| Natural-language query history / templates | `obj_client.query_history`, `obj_client.query_templates` | `use`, `public` |

Value lists: alert types are `threshold_exceeded`, `anomaly_detected`, `forecast_deviation` and
`data_gap`. Opportunity statuses are `new`, `reviewed`, `in_progress`, `completed` and `rejected`.

## Recipe: morning surveillance report (read-only)

```python
import pandas as pd
import plotly.express as px

# All open (not yet acknowledged) alerts in the workspace
df_alerts = pd.DataFrame([o.to_dict() for o in obj_client.metric_alerts.iter_all(is_acknowledged=False, page_size=500)])

# Count by type and severity so the engineer sees where the problems cluster
df_summary = df_alerts.groupby(["alert_type", "severity_display"]).size().reset_index(name="int_count")
px.bar(df_summary, x="alert_type", y="int_count", color="severity_display",
       title="Open alerts by type and severity").show()

# Top intervention candidates, newest first, highest priority on top
df_opp = pd.DataFrame([o.to_dict() for o in obj_client.intervention_opportunities.iter_all(page_size=500)])
df_opp_new = (df_opp[df_opp["status"] == "new"]
              .sort_values("priority_score", ascending=False)
              [["well_name", "opportunity_type_display", "priority_score", "estimated_impact", "description"]])
df_opp_new.head(20)
```

Offer to save both tables to one Excel file with two sheets (`pd.ExcelWriter`).

The server also has a ready-made summary: `obj_client.metric_alerts.dashboard()`. Inspect the result
before building on it.

## Recipe: alerts for one well with its production

Combine `df_alerts` (column `metric_id`; join through `production_metrics` to get the well) with the
production chart from topic 03, and add vertical lines with `obj_fig.add_vline(x=...)` at each alert's
`created_at`.

## Actions that change data (confirm first)

```python
# Acknowledge an alert with a note explaining the action taken
obj_client.metric_alerts.acknowledge(id=int_alert_id,
                                     payload={"resolution_notes": "Choke adjusted 2026-12-03"})

# Record the team's decision on an opportunity
obj_client.intervention_opportunities.decide(
    id=int_opp_id, payload={"status": "in_progress", "reason_for_decision": "Approved in weekly meeting"})
```

If the server rejects the payload (400), show the error message to the user. It lists the required
fields.

Creating or changing threshold rules (`alert_thresholds.create`, `toggle`) affects everybody's alerts.
Explain the impact and get approval first.
