# 02: Assets, wells and completions

## The asset tree

Alana stores the field hierarchy as **nodes**. Each node has a **node type** (field, platform, well,
and so on) and a `parent`:

```
Field (SACHA)
 └─ Platform / Pad (SACHA-A)
     └─ Well (SACHA-A-001)
         └─ Completion (SACHA-A-001_HOLLIN)   ← production is stored here
```

A **completion** is the producing interval of a well in a formation. A single well can have several.

## Where things live on the client

| What | Property | Notes |
|---|---|---|
| Fields, platforms, wells (tree nodes) | `obj_client.nodes` | filters: `name`, `name_icontains`, `node_type_code`, `parent`, `ancestor` (everything below a node). Fields: `id, name, node_type, node_type_code, parent, surface_latitude, surface_longitude` |
| Node types | `obj_client.node_types` | map `code` → `id` (codes such as `field`, `platform`, `well`) |
| Whole tree | `obj_client.nodes.tree(...)` | hierarchical view |
| Completions | `obj_client.completions` | filter: `well_ids=[...]`. Fields: `well_fk, formation_name, top_depth, bottom_depth, is_active` |
| Formations | `obj_client.datasource_formations` | |
| Static well properties / status | `obj_client.well_properties` | extra actions: `by_status`, `by_type`, `map` |
| Formation tops | `obj_client.well_tops` | `zone_summary` action |
| Trajectories / surveys | `obj_client.well_trajectories` | `by_well`, `md_to_tvd` |
| Well events (workovers, shut-ins…) | `obj_client.datasource_well_events` | filters: `well`, `well_in`, `category_code`, `event_date_gte/lte` (dates). Actions: `by_well`, `recent`, `summary_by_well` |
| Wellbore schematics, casing, tubing, packers | `wellbore_schematics`, `casing_strings`, `tubing_strings`, `packers` | |
| Well tests | `obj_client.well_tests` | filters: `well_fk`, `well_fk_in`, `test_date_gte/lte` (dates) |
| Logs (LAS) | `obj_client.log_files` (`import_las`), `obj_client.log_curves` | |
| Files attached to a node | `obj_client.files` (`download`) | |
| Custom metadata on nodes | `obj_client.metadata` | |

> ⚠️ `obj_client.wells` is **the DCA module's well list**, not the asset tree. For wells in the
> hierarchy, use `obj_client.nodes.iter_all(node_type_code="well")`.

## Recipe: list all wells as a table

```python
import pandas as pd

# See which node-type codes exist in this workspace (e.g. field, platform, well)
print([obj_nt.code for obj_nt in obj_client.node_types.iter_all()])

# Pull every well node in the workspace (iter_all walks through all pages)
lst_wells = list(obj_client.nodes.iter_all(node_type_code="well", page_size=500))
df_wells = pd.DataFrame([obj_w.to_dict() for obj_w in lst_wells])
df_wells[["id", "name", "parent", "surface_latitude", "surface_longitude"]]
```

Wells of one field only: `obj_client.nodes.iter_all(node_type_code="well", ancestor=int_field_id)`.
Search by partial name: `name_icontains="SACHA-A"`.

## Recipe: wells and their completions

```python
# One table of completions so production queries can be done per completion id
lst_well_ids = df_wells["id"].tolist()
df_completions = pd.DataFrame([obj_c.to_dict() for obj_c in
                               obj_client.completions.iter_all(well_ids=lst_well_ids, page_size=500)])

# Attach the well name to each completion for readable output
df_completions = df_completions.merge(
    df_wells[["id", "name"]].rename(columns={"id": "well_fk", "name": "well_name"}),
    on="well_fk", how="left",
)
```

## Recipe: well map (Plotly)

```python
import plotly.express as px

# Plot wells that have coordinates; others are skipped rather than placed at 0,0
df_map = df_wells.dropna(subset=["surface_latitude", "surface_longitude"])
obj_fig = px.scatter_map(df_map, lat="surface_latitude", lon="surface_longitude",
                         hover_name="name", zoom=9, height=600)
obj_fig.show()
```

(If `scatter_map` isn't in the installed Plotly version, use `px.scatter_mapbox` with
`mapbox_style="open-street-map"`.)

## Creating or editing assets (write operations: confirm first)

```python
# node_type needs the numeric id, so map codes to ids first
dict_node_types = {obj_nt.code: obj_nt.id for obj_nt in obj_client.node_types.iter_all()}

# get_or_create avoids duplicates if the script is run twice
obj_field, bool_new = obj_client.nodes.get_or_create(
    name="SACHA", defaults={"node_type": dict_node_types["field"], "parent": None})
obj_well, bool_new = obj_client.nodes.get_or_create(
    name="SACHA-A-001", defaults={"node_type": dict_node_types["well"], "parent": obj_field.id})
obj_comp, bool_new = obj_client.completions.get_or_create(
    name="SACHA-A-001_HOLLIN", defaults={"well_fk": obj_well.id})

# Rename or fix one attribute without touching the rest
obj_client.nodes.partial_update(id=obj_well.id, surface_latitude=-0.33, surface_longitude=-76.87)
```

Tree maintenance actions exist (`nodes.move`, `nodes.merge`, `nodes.reorder`). They restructure shared
data, so always confirm before using them.
