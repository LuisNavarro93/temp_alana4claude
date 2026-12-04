# Glossary (platform and petroleum terms)

Use these one-line definitions when the user asks "what is X?". Adapt the units to the workspace's
unit system (US oilfield by default).

## Platform terms

| Term | Meaning |
|---|---|
| Workspace | Project container. Data, permissions and scenarios belong to one workspace |
| Node / asset node | Any item in the asset tree: field, platform/pad, well… |
| Node type | The kind of node (`field`, `platform`, `well`…) |
| Completion | Producing/injecting interval of a well in a formation. Production is stored here |
| Aggregated production | Server-computed totals per node (well, platform, field) |
| Pattern group | Set of injectors and producers analysed together (waterflood pattern) |
| Channel / tag | A time-series signal on an asset (e.g. ESP frequency) |
| Scenario | A named version of a study (DCA, FDP, allocation…) |
| Case | One item inside a scenario (e.g. one well's forecast) |
| Stale | Inputs changed after the last calculation, so a refit or recalculation is needed |
| Recompute | Rebuild derived tables (roll-ups) after new data arrives |
| Import job | Background load of a CSV/Parquet file into a production table |
| Token | Personal API key. Treat it like a password |
| Upsert | Insert new rows and update the existing ones |

## Petroleum engineering terms

| Term | Meaning |
|---|---|
| DCA | Decline curve analysis: fitting a decline trend to rate history to forecast the future |
| Arps (qi, Di, b) | Classic decline equations. qi = initial rate, Di = initial decline, b = curvature (0 exponential, 0–1 hyperbolic, 1 harmonic) |
| Dmin / terminal decline | Minimum yearly decline the forecast switches to, to avoid unrealistic tails |
| Economic limit | Rate (or cash flow) below which production stops |
| EUR | Estimated ultimate recovery = cumulative production to date + remaining forecast |
| Cum (`*_cum`) | Cumulative production to date |
| GOR | Gas-oil ratio (scf/bbl) |
| WOR / water cut | Water-oil ratio, or water fraction of total liquid |
| CGR | Condensate-gas ratio |
| BOPD / BFPD | Barrels of oil per day / barrels of fluid per day |
| ESP | Electric submersible pump. Frequency (Hz) and intake pressure are key signals |
| Workover | Intervention on an existing well to restore or improve production |
| FDP | Field development plan: schedule of wells/activities and its production and economics |
| Price deck | Price assumptions over time |
| Opex / capex | Operating costs / capital investments |
| NPV | Net present value of future cash flows at a discount rate |
| IRR | Discount rate at which NPV = 0 |
| Payback | Time until cumulative cash flow turns positive |
| Government take | Share of profit going to the state (royalties + taxes) |
| Material balance | Relates produced volumes and pressure decline to estimate in-place volumes and drive mechanism |
| FMB | Flowing material balance: material balance using flowing pressures |
| RTA | Rate-transient analysis: reservoir/fracture properties from rate and pressure data |
| PVT | Fluid properties versus pressure and temperature (Bo, Rs, viscosity…) |
| MDT / RFT | Wireline formation pressure tests (pressure versus depth) |
| PLT | Production logging tool: flow contribution per zone |
| CRM | Capacitance-resistance model: injector-producer connectivity in waterfloods |
| History matching | Tuning a simulation model until it reproduces observed data |
| Infill | New wells drilled between existing ones |
| Type curve | Representative forecast shape built from analog wells |
