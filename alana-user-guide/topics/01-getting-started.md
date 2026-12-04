# 01: Getting started (VS Code, token, workspace, first connection)

Use this when the user is new, says "nothing works", or is setting up a new machine.

## 1. What the user needs

- **VS Code** with the **Python** and **Jupyter** extensions (Microsoft). Notebooks (`.ipynb`) suit
  non-developers best: they run cell by cell and show tables and charts inline.
- **Python 3.10+**.
- The **Alana server URL**, for example `https://<server>/<instance>`. Ask the platform admin if unknown.
- An **API token**. The user gets it from their Alana profile or from an admin. It acts like a password.
- The **workspace** they want to work in. You can list workspaces once connected.

## 2. One-time setup (walk the user through it and run the commands for them if allowed)

Open the VS Code terminal (``Ctrl+` ``) in the repository folder:

```bash
python -m venv .venv                       # private Python for this project
source .venv/bin/activate                  # Windows: .venv\Scripts\activate
pip install -e ./alanaclient               # the Alana SDK from this repo
pip install pandas plotly python-dotenv openpyxl ipykernel   # tables, charts, secrets, Excel, notebooks
```

Then press `Ctrl+Shift+P`, choose **Python: Select Interpreter**, and pick `.venv`. In a notebook, choose the
same `.venv` as the kernel (top-right).

## 3. Store the token safely

Create a file named `.env` in the project folder. It is git-ignored, so it will never be uploaded:

```
ALANA_BASE_URL=https://<server>/<instance>
ALANA_TOKEN=<paste-token-here>
```

Tell the user: *never paste the token into a notebook cell, a chat or an email*. If they did,
they should ask an admin to revoke it and issue a new one.

## 4. First connection test (read-only, safe)

```python
import os
import pandas as pd
from dotenv import load_dotenv
from alanaclient.services.client import AlanaClient

# Read URL and token from .env so secrets stay out of the notebook
load_dotenv()
str_base_url = os.environ["ALANA_BASE_URL"]
str_token = os.environ["ALANA_TOKEN"]

# Connect without a workspace first, only to discover which workspaces this token can see
obj_client = AlanaClient(base_url=str_base_url, token=str_token, prefix="Token")

# Confirm who we are logged in as
obj_me = obj_client.users_me.list()
print(obj_me)

# List the available workspaces so the user can choose one
lst_workspaces = list(obj_client.workspacemaster.iter_all())
df_workspaces = pd.DataFrame([obj_ws.to_dict() for obj_ws in lst_workspaces])
df_workspaces[["id", "name"]]
```

Then reconnect **with** the chosen workspace. The SDK adds it to every request automatically:

```python
# All following calls are scoped to this workspace
int_workspace_id = 7
obj_client = AlanaClient(base_url=str_base_url, token=str_token, prefix="Token",
                         workspace_id=int_workspace_id)

# Switch workspace later without re-entering credentials
obj_client_other = obj_client.with_workspace_id(9)
```

## 5. Everyday patterns to teach

| Need | Call |
|---|---|
| First page of records | `obj_client.nodes.list(**filters)` |
| **All** records (handles paging) | `obj_client.nodes.iter_all(**filters)` |
| One record by id | `obj_client.nodes.get(id=123)` |
| Which filters can I use? | `show_filters(obj_client.nodes)` (helper below) |
| Find or create in one step | `obj_client.nodes.get_or_create(name="X", defaults={...})` |
| Turn results into a table | `pd.DataFrame([o.to_dict() for o in results])` |

### Filters: three rules that prevent most errors

1. **Use the exact filter names that dataset accepts.** They differ between datasets. Wells use
   `name`, `name_icontains`, `node_type_code`, `parent` and `ancestor`. Daily production uses
   `completion_ids` and `date_from`/`date_to`. A wrong name raises `TypeError: ... unexpected keyword
   argument` (nothing is silently ignored). The editor shows only `**kwargs`, so discover the valid names
   with the helper below. The old `date__gte=` / `completion_fk=` style in `README.md` is **outdated**.
2. **Dates must be real dates**, not text: `from datetime import date` → `date_from=date(2024, 1, 1)`.
   Text such as `"2024-01-01"` fails with `'str' object has no attribute 'isoformat'`.
3. **Choice filters (status, severity, phase…) need the enum object** the helper prints, for example
   `from alanaclient.alana_evolve_api_client.models.api_dca_cases_list_status import ApiDcaCasesListStatus`.
   Run `list(ApiDcaCasesListStatus)` to see the options. When in doubt, fetch without that filter and
   filter the DataFrame with pandas.

Always-available extras: `ordering="-created_at"` (sort) and `page_size=500` (bigger pages).

```python
import inspect, re, sys

def show_filters(obj_service, str_method="list"):
    """Print the filters a dataset accepts, e.g. show_filters(obj_client.completion_daily)."""
    # Find which raw API call the method uses, then read that call's parameters
    str_src = inspect.getsource(getattr(obj_service, str_method))
    str_api = re.search(r"(api_\w+)\.sync_detailed", str_src).group(1)
    obj_api = vars(sys.modules[type(obj_service).__module__])[str_api]
    for str_name, obj_param in inspect.signature(obj_api.sync_detailed).parameters.items():
        if str_name not in ("client", "page", "page_size", "workspace_id"):
            print(f"{str_name}: {obj_param.annotation}")
```

If a result is sometimes a plain `dict` and sometimes an object, use the helper:
`from alanaclient.services.base import val` and then `val(obj_item, "name")` works for both.

## 6. Asynchronous calls (only if the user needs speed on many wells)

Every method has an `async_` twin (`async_list`, `async_iter_all`, `async_create`). Leave these out
for non-developers unless a loop over hundreds of wells is too slow.

## 7. Where to save work

Suggest a personal folder such as `notebooks/<user>/`, or a git-ignored one, for their notebooks. Keep
exported files (CSV/XLSX/HTML charts) in `outputs/`. Don't put work inside `alanaclient/`.
