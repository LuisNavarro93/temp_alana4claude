# 08: Troubleshooting: translate the error, then fix it

Read the **last line** of the traceback first. Explain the error to the user in one sentence of plain
language, then give the fix.

## HTTP errors from the server (`ServiceError: HTTP <code>: <message>`)

| Code | What it means for the user | Fix |
|---|---|---|
| **400** | The server didn't accept the data sent: a missing field, wrong format, or out-of-range value | Read the message: it names the field. Common causes: a date in the wrong format, an id that doesn't exist, an empty list for a bulk call, NaN instead of empty |
| **401** | Not logged in: the token is wrong or expired, or the scheme is wrong | Check `.env`. Use `prefix="Token"` (**not** the default `"Bearer"`). Ask an admin for a new token |
| **403** | Logged in, but no permission in this workspace or for this action | Check the workspace id. Some actions are admin-only (recomputes across workspaces, reservoir-location uploads, reference vocabularies) |
| **404** | That record doesn't exist **in this workspace** | Wrong id, or the client points at another workspace. Print `obj_client.workspace_id` |
| **405** | That action isn't allowed on this dataset | e.g. `aggregated_daily.create()`. Roll-ups are filled with `.recompute()` (topic 03) |
| **500 / 502 / 504** | Server-side problem or timeout | Retry once. For big pulls, use a smaller `page_size` or a narrower date range. If it persists, report the time and the call to the platform team |

Catch errors in a script so the user sees a clean message:

```python
from alanaclient.services.base import ServiceError

try:
    obj_node = obj_client.nodes.get(id=999999)
except ServiceError as obj_err:
    # status_code tells the category; message holds the server's explanation
    print(f"Alana said {obj_err.status_code}: {obj_err.message}")
```

## Python errors

| Message | Meaning | Fix |
|---|---|---|
| `TypeError: ... got an unexpected keyword argument 'x'` | That filter name isn't valid for this dataset | Run `show_filters(obj_client.<dataset>)` (topic 01). Old README names such as `completion_fk=`, `date__gte=`, `well_fk=` (on completions) and `node_type=` (on nodes) are outdated |
| `'str' object has no attribute 'isoformat'` | A date was passed as text | Use `date(2024, 1, 1)` / `datetime(...)` |
| `'str' object has no attribute 'value'` | A choice filter got plain text | Use the enum class printed by `show_filters`, or filter in pandas afterwards |
| `AttributeError: 'AlanaClient' object has no attribute 'x'` | Wrong dataset name | `print([n for n in dir(obj_client) if "keyword" in n])`. Duplicated names carry an app prefix: `dca_cases`, `fmb_cases`, `datasource_spatial_layers`, `production_surveillance_well_events` |
| `'TimeSeriesService' object has no attribute 'list'` | `obj_client.timeseries` only uploads | Read samples with `TagTimeSeriesValueService(obj_client)` (topic 03) |
| `ModuleNotFoundError: alanaclient` | Wrong Python interpreter, or SDK not installed | Select the `.venv` interpreter/kernel in VS Code. Run `pip install -e ./alanaclient` |
| `ModuleNotFoundError: alanaclient._client` | Old example code | Replace it with `alanaclient.alana_evolve_api_client` |
| `KeyError: 'ALANA_TOKEN'` | `.env` not found or not loaded | Put `.env` in the folder the notebook runs from, and call `load_dotenv()` first |
| `AttributeError: 'dict' object has no attribute 'name'` | Some servers return plain dicts | Use `val(obj, "name")` from `alanaclient.services.base`, or `.to_dict()` and `pd.DataFrame` |

## "It ran but the result is empty or wrong"

- **Empty list**: wrong workspace (the most common cause), a filter that's too narrow, or wrong
  ids (a well id was used where a completion id is needed: production is per **completion**).
- **Only 100 rows**: `.list()` returns the first page. Use `.iter_all()`.
- **Monthly volumes look ~30× too small**: monthly `*_vol` values are daily-average **rates** (topic 03).
- **Field totals don't include the new upload**: run the recompute after bulk loads (topic 03).
- **Wells from `obj_client.wells` look odd**: that's the DCA well list. Use
  `obj_client.nodes.iter_all(node_type_code="well")`.
- **Bulk upload returned 400 "Request body must be a list of records"**: the SDK is outdated. Ask
  the maintainer to regenerate it.
- **Time-series or reservoir-location bulk upload returns 400**: you used the generic service. Use
  `obj_client.timeseries.bulk_append` / `obj_client.reservoir_locations.bulk_create`.

## When it's not the user's fault

If the SDK clearly behaves wrongly (a generated method sends the wrong shape, or a field is missing),
don't patch files under `alanaclient/`. They are regenerated automatically. Write a short note the user
can forward to the SDK maintainer that includes: the call, the error text, the workspace id and the time.
Leave the token out.
