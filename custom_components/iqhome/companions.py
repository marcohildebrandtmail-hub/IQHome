"""IQLight and IQAlarm next to IQHome: installed, which version, what are they doing?

Both stay integrations of their own. IQHome works without them and shows live summaries
when their runtimes are loaded.
"""

from __future__ import annotations

import math
from typing import Any

from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_loaded_integration

COMPANIONS = {
    "iqlight": {"name": "IQLight", "icon": "mdi:lightbulb-group", "domain": "select"},
    "iqalarm": {"name": "IQAlarm", "icon": "mdi:shield-home", "domain": "alarm_control_panel"},
}
REPOSITORY = "https://github.com/marcohildebrandtmail-hub/"


def _panel_path(hass: HomeAssistant, domain: str) -> str:
    panels = hass.data.get(frontend.DATA_PANELS, {})
    if domain in panels:
        return f"/{domain}"
    for path, panel in panels.items():
        if getattr(panel, "config_panel_domain", None) == domain or path.startswith(domain):
            return f"/{path}"
    return ""


def _new_version(hass: HomeAssistant, name: str) -> str:
    """The Marketplace (and HACS before it) offers updates as update entities."""
    page = f"{REPOSITORY}{name}/".casefold()
    for state in hass.states.async_all("update"):
        if state.state == "on" and page in str(state.attributes.get("release_url")).casefold():
            return str(state.attributes.get("latest_version") or "")
    return ""


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def _summarize_iqlight_room(groups: list[Any]) -> tuple[dict[str, Any] | None, bool]:
    """Return (best active non-base summary, has_base_light)."""
    best_rank = 0
    best: dict[str, Any] | None = None
    has_base = False
    for group in groups:
        if not isinstance(group, dict):
            continue
        on = [eid for eid in (group.get("lights_on") or ()) if isinstance(eid, str) and eid]
        if not on:
            continue
        base_set = {eid for eid in (group.get("base_lights") or ()) if isinstance(eid, str)}
        non_base = [eid for eid in on if eid not in base_set]
        if base_set & set(on):
            has_base = True
        if not non_base:
            continue
        raw_source = str(group.get("source") or "other")
        source = "other" if raw_source == "base" else raw_source
        motion = bool(group.get("motion")) if source == "motion" else False
        off_at = _finite(group.get("off_at")) if source == "motion" and not motion else None
        rank = (
            60
            if source == "switch"
            else 50
            if source == "contact"
            else 40
            if source == "motion" and motion
            else 30
            if source == "motion" and off_at is not None
            else 20
        )
        if rank > best_rank or (
            rank == 30 and best is not None and (off_at or 0.0) > float(best.get("off_at") or 0.0)
        ):
            best_rank = rank
            best = {"source": source, "motion": motion, "off_at": off_at}
    return best, has_base


def _display_groups(
    snap: dict[str, Any], rooms: list[dict[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    """Keep control groups and timers, but show each light in its display room."""
    groups: dict[str, list[dict[str, Any]]] = {str(room["id"]): [] for room in rooms}
    status = snap.get("room_status") or {}
    if any("display_groups" in data for data in status.values() if isinstance(data, dict)):
        for rid in groups:
            room = status.get(rid) or {}
            selected = room.get("display_groups", room.get("groups", []))
            groups[rid] = [g for g in selected if isinstance(g, dict) and g.get("lights_on")]
        return groups
    destinations = dict(snap.get("display_rooms") or {})
    visible: dict[str, set[str]] = {}
    for rid in groups:
        room = status.get(rid) or {}
        if isinstance(room.get("display_lights_on"), list):
            visible[rid] = set(room["display_lights_on"])
            destinations.update(dict.fromkeys(visible[rid], rid))
    for rid in groups:
        for group in (status.get(rid) or {}).get("groups") or ():
            if not isinstance(group, dict):
                continue
            by_room: dict[str, list[str]] = {}
            for eid in group.get("lights_on") or ():
                target = destinations.get(eid, rid)
                if target not in groups or (target in visible and eid not in visible[target]):
                    continue
                by_room.setdefault(target, []).append(eid)
            for target, lights in by_room.items():
                groups[target].append({**group, "lights_on": lights})
    # Automation rooms can show a light without owning any control groups.
    for rid, lights_on in visible.items():
        extra = lights_on.difference(eid for g in groups[rid] for eid in g["lights_on"])
        if extra:
            groups[rid].append({"lights_on": sorted(extra)})
    return groups


def _iqlight_live(snap: dict[str, Any]) -> dict[str, Any]:
    rooms = [r for r in (snap.get("rooms") or []) if isinstance(r, dict) and r.get("id")]
    display = _display_groups(snap, rooms)
    all_on: set[str] = set()
    lit_rooms: list[dict[str, Any]] = []
    base_rooms: list[str] = []
    for room in rooms:
        rid = str(room["id"])
        rname = str(room.get("name") or rid)
        groups = display[rid]
        all_on.update(eid for g in groups for eid in g["lights_on"])
        active, has_base = _summarize_iqlight_room(groups)
        if active is not None:
            lit_rooms.append({"id": rid, "name": rname, **active})
        elif has_base:
            base_rooms.append(rname)

    profiles = [
        {
            "id": str(p["id"]),
            "name": str(p.get("name") or p["id"]),
            "icon": str(p.get("icon") or "mdi:lightbulb-outline"),
            "color": str(p.get("color") or "#3b82f6"),
        }
        for p in (snap.get("profiles") or [])
        if isinstance(p, dict) and p.get("id")
    ]
    return {
        "enabled": bool(snap.get("enabled", True)),
        "can_activate": bool(snap.get("can_activate", snap.get("enabled", True))),
        "active_profile_id": str(snap.get("active_profile_id") or ""),
        "active_profile_name": str(snap.get("active_profile_name") or ""),
        "lights_on": len(all_on),
        "lit_rooms": lit_rooms,
        "base_rooms": base_rooms,
        "profiles": profiles,
    }


def _iqalarm_live(snap: dict[str, Any]) -> dict[str, Any]:
    # Match the IQAlarm dashboard. Inactive systems still report unlocked handles.
    information_count = len(snap.get("information") or [])
    raw_status = snap.get("status")
    status: dict[str, Any] = raw_status if isinstance(raw_status, dict) else {}
    raw_config = snap.get("config")
    config: dict[str, Any] = raw_config if isinstance(raw_config, dict) else {}
    raw_p = config.get("profiles")
    raw_profiles: dict[str, Any] = raw_p if isinstance(raw_p, dict) else {}
    profiles = [
        {
            "id": str(pid),
            "name": str(p.get("name") or pid),
            "icon": str(
                p.get("icon")
                or (
                    "mdi:shield-check-outline"
                    if p.get("reactions_enabled", True)
                    else "mdi:eye-outline"
                )
            ),
            "reactions_enabled": bool(p.get("reactions_enabled", True)),
        }
        for pid, p in raw_profiles.items()
        if isinstance(p, dict)
    ]
    return {
        "active": status.get("active") if isinstance(status.get("active"), bool) else None,
        "alarm": bool(status.get("alarm")),
        "profile_id": str(status.get("profile_id") or ""),
        "profile_name": str(status.get("profile_name") or ""),
        "level": int(_finite(status.get("level")) or 0),
        "stage_name": str(status.get("stage_name") or ""),
        "pin_required": bool(snap.get("pin_required")),
        "arming_until": _finite(status.get("arming_until")),
        "pending_until": _finite(status.get("pending_until")),
        "warnings": information_count if status.get("active") is True else 0,
        "profiles": profiles,
    }


def _live_details(
    domain: str, entries: list[ConfigEntry[Any]]
) -> dict[str, Any] | None:
    for entry in entries:
        if entry.state is not ConfigEntryState.LOADED:
            continue
        rt = getattr(entry, "runtime_data", None)
        if rt is None or getattr(rt, "stopped", False):
            continue
        snap_fn = getattr(rt, "snapshot", None)
        if not callable(snap_fn):
            continue
        try:
            snap = snap_fn()
            if not isinstance(snap, dict):
                return None
            if domain == "iqlight":
                if not isinstance(snap.get("room_status"), dict) or not isinstance(
                    snap.get("enabled"), bool
                ):
                    return None
                return _iqlight_live(snap)
            return _iqalarm_live(snap)
        except Exception:  # noqa: BLE001 - malformed companion data must not break IQHome
            return None
    return None


@callback
def companion_info(hass: HomeAssistant) -> list[dict[str, Any]]:
    out = []
    for domain, info in COMPANIONS.items():
        entries = hass.config_entries.async_entries(domain)
        loaded = any(entry.state is ConfigEntryState.LOADED for entry in entries)
        version = state_text = ""
        live = _live_details(domain, entries) if loaded else None
        if entries:
            try:
                version = str(async_get_loaded_integration(hass, domain).version or "")
            except Exception:  # noqa: BLE001 - not loaded: no version to show
                version = ""
            for entry in entries:
                for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
                    state = hass.states.get(item.entity_id)
                    if item.domain == info["domain"] and state is not None:
                        state_text = state_text or state.state
        out.append(
            {
                "domain": domain,
                "name": info["name"],
                "icon": info["icon"],
                "installed": bool(entries),
                "loaded": loaded,
                "version": version,
                "new_version": _new_version(hass, info["name"]) if entries else "",
                "state": state_text,
                "path": _panel_path(hass, domain),
                "url": f"{REPOSITORY}{info['name']}",
                "live": live,
            }
        )
    return out
