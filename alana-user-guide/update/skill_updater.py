"""
Self-update engine for the alana-user-guide skill.

Only the Python standard library is used, so it runs on any machine that has Python 3.8+,
with or without the Alana SDK installed.

How it works:
- The skill folder holds `version.json` (installed version) and `update/update_config.json`
  (where to look for new versions).
- A publisher puts a `manifest.json` plus a release zip at one or more sources: a web address
  (GitHub raw URL, the Alana server, an intranet page) or a shared folder path.
- `check_for_update` reads the manifest and compares versions. It is throttled, so it runs at most
  once per check interval.
- `apply_update` downloads the zip, verifies its SHA-256 fingerprint, backs up the current
  skill, and replaces it. If anything fails, the backup is restored automatically.
- `rollback_update` puts back the most recent backup.

State (last check time, backups, local config override) lives outside the skill folder, under
`~/.claude/alana-user-guide-updater/`, so updates never erase it. Override the location with the
ALANA_SKILL_STATE_DIR environment variable.
"""

import hashlib
import json
import os
import shutil
import ssl
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

STR_SKILL_NAME = "alana-user-guide"
STR_USER_AGENT = "alana-user-guide-updater"


# ---------------------------------------------------------------------------
# Locations and small helpers
# ---------------------------------------------------------------------------

def get_skill_dir() -> Path:
    """Return the installed skill folder (the parent of this `update/` folder)."""
    return Path(__file__).resolve().parent.parent


def get_state_dir() -> Path:
    """Return (and create) the folder that keeps updater state outside the skill."""
    str_override = os.environ.get("ALANA_SKILL_STATE_DIR")
    obj_dir = Path(str_override) if str_override else Path.home() / ".claude" / f"{STR_SKILL_NAME}-updater"
    obj_dir.mkdir(parents=True, exist_ok=True)
    return obj_dir


def parse_version(str_version: str) -> tuple:
    """Turn '1.2.10' into (1, 2, 10) so versions compare numerically, not alphabetically."""
    lst_parts = []
    for str_part in str(str_version).strip().lstrip("vV").split("."):
        # Ignore suffixes such as '3-beta' -> 3
        str_digits = "".join(ch for ch in str_part if ch.isdigit())
        lst_parts.append(int(str_digits) if str_digits else 0)
    while len(lst_parts) < 3:
        lst_parts.append(0)
    return tuple(lst_parts)


def read_local_version(obj_skill_dir: Optional[Path] = None) -> str:
    """Read the installed version from version.json ('0.0.0' if missing)."""
    obj_file = (obj_skill_dir or get_skill_dir()) / "version.json"
    try:
        return json.loads(obj_file.read_text(encoding="utf-8"))["str_version"]
    except (OSError, ValueError, KeyError):
        return "0.0.0"


def _load_json(obj_path: Path, dict_default: dict) -> dict:
    """Read a JSON file, falling back to a default when it is missing or broken."""
    try:
        return json.loads(obj_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(dict_default)


def _save_json(obj_path: Path, dict_data: dict) -> None:
    """Write JSON through a temp file so a crash never leaves a half-written file."""
    obj_tmp = obj_path.with_suffix(".tmp")
    obj_tmp.write_text(json.dumps(dict_data, indent=2), encoding="utf-8")
    os.replace(obj_tmp, obj_path)


def load_config() -> dict:
    """Load the shipped config, then apply the user's/IT's local override if one exists.

    The override (`<state dir>/update_config.local.json`) survives updates, so a site can point
    to its own mirror (e.g. a shared drive) without editing files inside the skill.
    """
    dict_config = _load_json(get_skill_dir() / "update" / "update_config.json", {"lst_sources": []})
    dict_local = _load_json(get_state_dir() / "update_config.local.json", {})
    dict_config.update(dict_local)
    dict_config.setdefault("int_check_interval_hours", 24)
    dict_config.setdefault("int_timeout_seconds", 10)
    dict_config.setdefault("int_backups_to_keep", 3)
    return dict_config


def _load_state() -> dict:
    """Read the updater's memory (last check, last result, declined version)."""
    return _load_json(get_state_dir() / "state.json", {})


def _save_state(dict_state: dict) -> None:
    """Persist the updater's memory."""
    _save_json(get_state_dir() / "state.json", dict_state)


def detect_management(obj_skill_dir: Optional[Path] = None) -> str:
    """Tell who owns updates for this copy: 'plugin', 'maintainer' or 'self'.

    A copy installed by the Claude Code plugin system is updated by that system. The maintainer's
    source copy carries a MAINTAINER_COPY marker file (never shipped in releases) so it is not
    overwritten by an older published release.
    """
    obj_dir = (obj_skill_dir or get_skill_dir()).resolve()
    if "plugins" in obj_dir.parts and ".claude" in obj_dir.parts:
        return "plugin"
    if (obj_dir / "MAINTAINER_COPY").exists():
        return "maintainer"
    return "self"


def _is_placeholder(str_value: Optional[str]) -> bool:
    """True for empty values or unfilled template text such as '<org>'."""
    return not str_value or ("<" in str_value and ">" in str_value)


# ---------------------------------------------------------------------------
# Reading from sources (web address or file path)
# ---------------------------------------------------------------------------

def _is_url(str_location: str) -> bool:
    """Distinguish web addresses from file paths (including Windows UNC paths)."""
    return urllib.parse.urlparse(str_location).scheme in ("http", "https")


def _read_bytes(str_location: str, dict_source: dict, dict_config: dict) -> bytes:
    """Read raw bytes from a URL or a file path, honouring proxy, CA bundle and auth settings."""
    if str_location.startswith("file://"):
        str_location = urllib.request.url2pathname(urllib.parse.urlparse(str_location).path)
    if not _is_url(str_location):
        return Path(str_location).expanduser().read_bytes()

    dict_headers = {"User-Agent": STR_USER_AGENT}
    # Optional auth: the token is read from an environment variable, never stored in config
    str_auth_env = dict_source.get("str_auth_env")
    if str_auth_env and os.environ.get(str_auth_env):
        str_scheme = dict_source.get("str_auth_scheme") or "token"
        dict_headers["Authorization"] = f"{str_scheme} {os.environ[str_auth_env]}"

    # Corporate networks often re-sign HTTPS traffic; a CA bundle path makes that work
    obj_ssl = ssl.create_default_context(cafile=dict_config.get("str_ca_bundle") or None)
    obj_request = urllib.request.Request(str_location, headers=dict_headers)
    # urllib picks up HTTP(S)_PROXY environment variables automatically
    with urllib.request.urlopen(obj_request, timeout=dict_config["int_timeout_seconds"], context=obj_ssl) as obj_resp:
        return obj_resp.read()


def _resolve_relative(str_manifest_location: str, str_target: str) -> str:
    """Resolve the zip location relative to the manifest, so a release folder can be copied anywhere."""
    if _is_url(str_target) or str_target.startswith("file://") or os.path.isabs(str_target) \
            or str_target.startswith("\\\\"):
        return str_target
    if _is_url(str_manifest_location):
        return urllib.parse.urljoin(str_manifest_location, str_target)
    return str(Path(str_manifest_location).expanduser().parent / str_target)


def fetch_manifest(dict_config: dict) -> dict:
    """Try each configured source in order and return the first manifest that can be read.

    Returns:
        dict with 'dict_manifest', 'dict_source', 'str_location' (None when nothing was reachable),
        'lst_errors' and 'int_configured' (how many sources were actually filled in).
    """
    lst_errors = []
    int_configured = 0
    for dict_source in dict_config.get("lst_sources", []):
        str_location = dict_source.get("str_manifest")
        if _is_placeholder(str_location):
            continue
        int_configured += 1
        try:
            dict_manifest = json.loads(_read_bytes(str_location, dict_source, dict_config).decode("utf-8"))
            if "str_version" not in dict_manifest:
                raise ValueError("manifest has no str_version")
            return {"dict_manifest": dict_manifest, "dict_source": dict_source, "str_location": str_location,
                    "lst_errors": lst_errors, "int_configured": int_configured}
        except Exception as obj_err:  # network, file, JSON: report and try the next source
            lst_errors.append(f"{dict_source.get('str_name', str_location)}: {type(obj_err).__name__}: {obj_err}")
    return {"dict_manifest": None, "dict_source": None, "str_location": None,
            "lst_errors": lst_errors, "int_configured": int_configured}


# ---------------------------------------------------------------------------
# Public actions
# ---------------------------------------------------------------------------

def check_for_update(bool_force: bool = False) -> dict:
    """Check whether a newer version of the skill is published.

    Args:
        bool_force: Ignore the check interval and the 'declined' memory (use when the user asks).

    Returns:
        dict with 'str_status' in: update_available, up_to_date, declined, skipped_recently,
        not_configured, unreachable, managed_by_plugin, managed_by_maintainer; plus local/remote versions,
        release notes and any errors.
    """
    str_local = read_local_version()
    dict_result = {"str_local_version": str_local, "str_remote_version": None, "str_notes": None,
                   "str_source": None, "lst_errors": []}

    # Copies owned by the plugin system or the maintainer must not update themselves
    str_management = detect_management()
    if str_management != "self":
        dict_result["str_status"] = f"managed_by_{str_management}"
        return dict_result

    dict_config = load_config()
    dict_state = _load_state()

    # Throttle: at most one network check per interval, so sessions start fast and offline users aren't slowed
    flt_hours_since = (time.time() - dict_state.get("flt_last_check", 0)) / 3600
    if not bool_force and flt_hours_since < dict_config["int_check_interval_hours"]:
        dict_cached = dict(dict_state.get("dict_last_result") or {})
        dict_cached["str_local_version"] = str_local
        bool_still_newer = parse_version(dict_cached.get("str_remote_version") or "0") > parse_version(str_local)
        if dict_cached.get("str_status") == "update_available" and bool_still_newer \
                and dict_state.get("str_declined_version") != dict_cached.get("str_remote_version"):
            return dict_cached
        dict_result["str_status"] = "skipped_recently"
        return dict_result

    dict_fetch = fetch_manifest(dict_config)
    dict_result["lst_errors"] = dict_fetch["lst_errors"]
    if dict_fetch["int_configured"] == 0:
        dict_result["str_status"] = "not_configured"
        return dict_result

    dict_state["flt_last_check"] = time.time()
    if dict_fetch["dict_manifest"] is None:
        dict_result["str_status"] = "unreachable"
    else:
        dict_manifest = dict_fetch["dict_manifest"]
        str_remote = dict_manifest["str_version"]
        dict_result.update({"str_remote_version": str_remote, "str_notes": dict_manifest.get("str_notes"),
                            "str_source": dict_fetch["dict_source"].get("str_name")})
        if parse_version(str_remote) <= parse_version(str_local):
            dict_result["str_status"] = "up_to_date"
        elif not bool_force and dict_state.get("str_declined_version") == str_remote:
            dict_result["str_status"] = "declined"
        else:
            dict_result["str_status"] = "update_available"
    dict_state["dict_last_result"] = dict_result
    _save_state(dict_state)
    return dict_result


def decline_update(str_version: Optional[str] = None) -> dict:
    """Remember that the user said 'not now' so this version is not offered again automatically.

    A newer version will still be offered; the user can always ask for the update explicitly.
    """
    dict_state = _load_state()
    str_version = str_version or (dict_state.get("dict_last_result") or {}).get("str_remote_version")
    dict_state["str_declined_version"] = str_version
    _save_state(dict_state)
    return {"str_status": "declined", "str_declined_version": str_version}


def _safe_extract(obj_zip: zipfile.ZipFile, obj_target: Path) -> None:
    """Extract a zip, refusing entries that would escape the target folder."""
    obj_target_resolved = obj_target.resolve()
    for obj_info in obj_zip.infolist():
        obj_dest = (obj_target / obj_info.filename).resolve()
        if obj_target_resolved not in [obj_dest, *obj_dest.parents]:
            raise ValueError(f"unsafe path in release zip: {obj_info.filename}")
    obj_zip.extractall(obj_target)


def _find_package_root(obj_extract_dir: Path) -> Path:
    """Locate the folder holding SKILL.md (zips may or may not wrap files in a top folder)."""
    lst_candidates = sorted(obj_extract_dir.rglob("SKILL.md"), key=lambda obj_p: len(obj_p.parts))
    if not lst_candidates:
        raise ValueError("release zip does not contain SKILL.md")
    return lst_candidates[0].parent


def _replace_contents(obj_src: Path, obj_dest: Path) -> None:
    """Make obj_dest contain exactly what obj_src contains."""
    for obj_child in list(obj_dest.iterdir()):
        if obj_child.is_dir():
            shutil.rmtree(obj_child)
        else:
            obj_child.unlink()
    for obj_child in obj_src.iterdir():
        if obj_child.is_dir():
            shutil.copytree(obj_child, obj_dest / obj_child.name)
        else:
            shutil.copy2(obj_child, obj_dest / obj_child.name)


def _prune_backups(obj_backup_root: Path, int_keep: int) -> None:
    """Keep only the newest backups so the user's disk doesn't fill up."""
    lst_backups = sorted([obj_p for obj_p in obj_backup_root.iterdir() if obj_p.is_dir()], key=lambda obj_p: obj_p.name)
    for obj_old in lst_backups[:-int_keep] if int_keep > 0 else lst_backups:
        shutil.rmtree(obj_old, ignore_errors=True)


def apply_update(bool_allow_managed: bool = False) -> dict:
    """Download, verify and install the newest published version.

    Run this only after the user has agreed. A backup of the current version is kept, and it is
    restored automatically if the installation fails.

    Args:
        bool_allow_managed: Allow updating a copy that the maintainer or the plugin system manages
            (maintainers testing only).

    Returns:
        dict with 'str_status' in: updated, up_to_date, not_configured, unreachable,
        managed_by_plugin, managed_by_maintainer, failed; plus versions, notes and errors.
    """
    obj_skill_dir = get_skill_dir()
    str_local = read_local_version(obj_skill_dir)
    dict_result = {"str_local_version": str_local, "str_remote_version": None, "str_notes": None, "lst_errors": []}

    str_management = detect_management(obj_skill_dir)
    if str_management != "self" and not bool_allow_managed:
        dict_result["str_status"] = f"managed_by_{str_management}"
        return dict_result

    dict_config = load_config()
    dict_fetch = fetch_manifest(dict_config)
    dict_result["lst_errors"] = dict_fetch["lst_errors"]
    if dict_fetch["int_configured"] == 0:
        dict_result["str_status"] = "not_configured"
        return dict_result
    if dict_fetch["dict_manifest"] is None:
        dict_result["str_status"] = "unreachable"
        return dict_result

    dict_manifest = dict_fetch["dict_manifest"]
    str_remote = dict_manifest["str_version"]
    dict_result.update({"str_remote_version": str_remote, "str_notes": dict_manifest.get("str_notes")})
    if parse_version(str_remote) <= parse_version(str_local):
        dict_result["str_status"] = "up_to_date"
        return dict_result

    obj_state_dir = get_state_dir()
    obj_backup_root = obj_state_dir / "backups"
    obj_backup_root.mkdir(exist_ok=True)
    obj_backup = None
    try:
        # Download the release and check its fingerprint before touching anything
        str_zip_location = _resolve_relative(dict_fetch["str_location"], dict_manifest["str_zip"])
        bytes_zip = _read_bytes(str_zip_location, dict_fetch["dict_source"], dict_config)
        str_sha = hashlib.sha256(bytes_zip).hexdigest()
        if str_sha.lower() != str(dict_manifest.get("str_sha256", "")).lower():
            raise ValueError("downloaded file does not match the published SHA-256 fingerprint")

        with tempfile.TemporaryDirectory(dir=obj_state_dir) as str_tmp:
            # Unpack into a staging folder and sanity-check the package
            obj_zip_path = Path(str_tmp) / "release.zip"
            obj_zip_path.write_bytes(bytes_zip)
            obj_extract = Path(str_tmp) / "extract"
            with zipfile.ZipFile(obj_zip_path) as obj_zip:
                _safe_extract(obj_zip, obj_extract)
            obj_package = _find_package_root(obj_extract)
            str_package_version = read_local_version(obj_package)
            if parse_version(str_package_version) != parse_version(str_remote):
                raise ValueError(f"package says version {str_package_version}, manifest says {str_remote}")

            # Back up the current version, then swap in the new one
            str_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            obj_backup = obj_backup_root / f"{str_stamp}_v{str_local}"
            shutil.copytree(obj_skill_dir, obj_backup, ignore=shutil.ignore_patterns("__pycache__"))
            _replace_contents(obj_package, obj_skill_dir)

        # Forget older 'declined' answers and record the new state
        dict_state = _load_state()
        dict_state.pop("str_declined_version", None)
        dict_state["dict_last_result"] = {"str_status": "up_to_date", "str_local_version": str_remote,
                                          "str_remote_version": str_remote}
        dict_state["flt_last_check"] = time.time()
        _save_state(dict_state)
        _prune_backups(obj_backup_root, dict_config["int_backups_to_keep"])
        dict_result.update({"str_status": "updated", "str_backup": str(obj_backup)})
        return dict_result
    except Exception as obj_err:
        # Put the previous version back if the swap had already started
        if obj_backup is not None and obj_backup.exists():
            try:
                _replace_contents(obj_backup, obj_skill_dir)
            except Exception as obj_restore_err:
                dict_result["lst_errors"].append(f"restore failed: {obj_restore_err}; backup kept at {obj_backup}")
        dict_result["lst_errors"].append(f"{type(obj_err).__name__}: {obj_err}")
        dict_result["str_status"] = "failed"
        return dict_result


def rollback_update() -> dict:
    """Restore the most recent backup (undo the last update)."""
    obj_backup_root = get_state_dir() / "backups"
    lst_backups = sorted([obj_p for obj_p in obj_backup_root.glob("*") if obj_p.is_dir()], key=lambda obj_p: obj_p.name) \
        if obj_backup_root.exists() else []
    if not lst_backups:
        return {"str_status": "no_backup"}
    obj_latest = lst_backups[-1]
    str_before = read_local_version()
    _replace_contents(obj_latest, get_skill_dir())
    shutil.rmtree(obj_latest, ignore_errors=True)
    # Don't immediately re-offer the version the user just rolled back from
    dict_state = _load_state()
    dict_state["str_declined_version"] = str_before
    _save_state(dict_state)
    return {"str_status": "rolled_back", "str_from_version": str_before, "str_to_version": read_local_version()}
