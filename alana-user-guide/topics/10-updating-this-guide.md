# 10: How this guide updates itself (users, IT, maintainer)

## For users (explain it this way)

- Once a day at most, Claude quietly checks whether a newer version of this guide has been published.
- If there is one, Claude says what's new in a sentence or two and asks *"Update now?"*. Say yes and
  Claude installs it. Say "not now" and Claude won't ask again for that version.
- The previous version is always backed up. Saying *"undo the Alana guide update"* puts it back.
- Nothing else on the computer changes, and no data is sent anywhere: the check only downloads two
  small files.

## Where updates come from

`update/update_config.json` lists **sources** in order of preference. The first one that answers wins:

| Source type | `str_manifest` example | Good for |
|---|---|---|
| Web address (GitHub, intranet, Alana server) | `https://raw.githubusercontent.com/<org>/<repo>/main/release/manifest.json` | Users who can reach that site |
| Shared folder | `\\server\share\alana-user-guide\manifest.json` or `/mnt/share/...` | Closed networks without GitHub access |

Optional settings:
- **Login-protected source.** Set `"str_auth_env": "ALANA_TOKEN"` and `"str_auth_scheme": "Token"`
  (use `"token"` for a private GitHub repo with a personal access token). The token is read from that
  environment variable and is never written to a file.
- **`str_ca_bundle`**: path to the company's root certificate file. Use it if HTTPS fails behind a
  corporate proxy that re-signs traffic. Standard `HTTPS_PROXY` environment variables are honoured
  automatically.
- **`int_check_interval_hours`** (default 24), **`int_timeout_seconds`** (default 10) and
  **`int_backups_to_keep`** (default 3).

### Site or IT override (survives updates)

To point a whole office at its own mirror without editing the skill, create
`~/.claude/alana-user-guide-updater/update_config.local.json` (on Windows,
`%USERPROFILE%\.claude\alana-user-guide-updater\update_config.local.json`). Its keys replace the
shipped ones:

```json
{ "lst_sources": [ { "str_name": "Office share", "str_manifest": "\\\\fileserver\\tools\\alana-user-guide\\manifest.json" } ] }
```

The same folder holds the updater's memory (`state.json`) and the `backups/`. Set the environment
variable `ALANA_SKILL_STATE_DIR` to move it elsewhere.

## For the maintainer: publishing a new version

Your source copy has a `MAINTAINER_COPY` file, so it never overwrites itself with a published release
(its checks report `managed_by_maintainer`). That file and `build_release.py` are never shipped.

1. Edit the skill. Describe the change for engineers (not developers) under `## [Unreleased]` in
   `CHANGELOG.md`. Those lines are exactly what users will be shown.
2. Open `update/build_release.py`, set `str_new_version` (e.g. `"1.1.0"`) in the `dict_config` at the
   bottom, and run it. It updates `version.json`, dates the changelog section, and writes two files to
   `skill_release/`:
   - `alana-user-guide-<version>.zip`
   - `manifest.json` (version, notes, and the zip's SHA-256 fingerprint)
3. Copy **both** files to **every** source (GitHub `release/` folder, shared drive, intranet). The
   manifest refers to the zip by relative name, so the pair works anywhere unchanged.
4. Put `str_new_version` back to `None` for next time.

Versioning: patch (`1.0.1`) for fixes and wording, minor (`1.1.0`) for new topics or recipes, major
(`2.0.0`) when the SDK changes in a way that breaks old instructions.

Every client verifies the fingerprint before installing. A damaged or altered zip is refused, and the
user's current version stays in place.

## First installation on a new computer

The updater can only update a copy that's already installed. For the first install, unzip the latest
`alana-user-guide-<version>.zip` into the user's personal skills folder so it works in all their projects:

- Windows: `%USERPROFILE%\.claude\skills\`
- Mac/Linux: `~/.claude/skills/`

The result must be `…/.claude/skills/alana-user-guide/SKILL.md`. A non-technical user can simply ask
Claude: *"Install the Alana guide from <zip location> into my personal skills folder."*
