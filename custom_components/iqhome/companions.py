"""IQLight and IQAlarm next to IQHome: installed, which version, what are they doing?

Both stay integrations of their own. IQHome works without them and only shows them.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryState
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


@callback
def companion_info(hass: HomeAssistant) -> list[dict[str, Any]]:
    out = []
    for domain, info in COMPANIONS.items():
        entries = hass.config_entries.async_entries(domain)
        loaded = any(entry.state is ConfigEntryState.LOADED for entry in entries)
        version = state_text = ""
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
            }
        )
    return out
