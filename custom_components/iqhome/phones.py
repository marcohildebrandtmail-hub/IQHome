"""Finds the useful sensors of a phone, so nobody has to pick them one by one.

Reads the registries of Home Assistant. A sensor that is switched on in the app later is
used at once, and one that is still off is named, so everybody knows what to do.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .models import Configuration, Person
from .plan import NOT_READABLE
from .signals import Phone, Sources

APP = "mobile_app"
# Field of `Phone` → how the apps for Android and iOS call the sensor.
SENSORS = {
    "wifi": ("wifi_connection", "connectivity_ssid"),
    "router": ("wifi_bssid", "connectivity_bssid"),
    "bluetooth": ("bluetooth_connection",),
    "android_auto": ("android_auto",),
}
LABELS = {
    "wifi": "WLAN-Verbindung (Wi-Fi connection)",
    "router": "WLAN-BSSID (Wi-Fi BSSID)",
    "bluetooth": "Bluetooth-Verbindung (Bluetooth connection)",
    "location": "Standort",
}


def _phone(hass: HomeAssistant, device_id: str) -> Phone | None:
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    name = device.name_by_user or device.name or "Handy"
    phone = Phone(name=name, device=name)
    off: set[str] = set()
    entries = er.async_entries_for_device(
        er.async_get(hass), device_id, include_disabled_entities=True
    )
    apple = False
    for entry in entries:
        if entry.platform != APP:
            continue
        name = ""
        if entry.domain == "device_tracker":
            name = "location"
        else:
            apple = apple or "_connectivity_" in entry.unique_id
            for field, endings in SENSORS.items():
                if entry.unique_id.endswith(tuple(f"_{ending}" for ending in endings)):
                    name = field
        if not name:
            continue
        if entry.disabled_by is None:
            setattr(phone, name, entry.entity_id)
        else:
            off.add(name)
    wanted = [name for name in LABELS if not (apple and name == "bluetooth")]
    phone.missing = [name for name in wanted if not getattr(phone, name)]
    return phone


def _device_name(hass: HomeAssistant, person: Person) -> str:
    """The phone behind single sensors. A sensor for the distance belongs to no phone."""
    for entity_id in (person.wifi_entity, person.router_entity, person.location_entity):
        entry = er.async_get(hass).async_get(entity_id) if entity_id else None
        if entry is None or entry.device_id is None:
            continue
        if entity_id == person.location_entity and entry.domain != "device_tracker":
            continue
        if device := dr.async_get(hass).async_get(entry.device_id):
            return device.name_by_user or device.name or ""
    return ""


def _by_hand(hass: HomeAssistant, person: Person) -> Phone | None:
    phone = Phone(
        name="von Hand gewählt",
        device=_device_name(hass, person),
        wifi=person.wifi_entity,
        router=person.router_entity,
        location=person.location_entity,
    )
    return phone if phone.entities() else None


def _is_position(hass: HomeAssistant, entity_id: str) -> bool:
    """A tracker with coordinates says nothing about the WLAN."""
    state = hass.states.get(entity_id)
    return state is not None and (
        state.attributes.get("source_type") == "gps" or "latitude" in state.attributes
    )


@callback
def adopt_phones(hass: HomeAssistant, config: Configuration) -> list[str]:
    """Choose the phone itself where only single sensors of it were chosen.

    Version 0.1 knew nothing else. IQHome finds the same sensors through the phone, so only
    those are taken out that it really uses. Returns the names of the changed persons.
    """
    changed = []
    entities = er.async_get(hass)
    for person in config.everybody():
        if person.phones:
            continue
        for key in ("wifi_entity", "router_entity", "location_entity"):
            entity_id = getattr(person, key)
            entry = entities.async_get(entity_id) if entity_id else None
            if entry is None or entry.platform != APP or entry.device_id is None:
                continue
            phone = _phone(hass, entry.device_id)
            if phone is None or entity_id not in phone.entities():
                continue
            if entry.device_id not in person.phones:
                person.phones.append(entry.device_id)
            setattr(person, key, "")
        if person.phones:
            changed.append(person.name)
    return changed


@callback
def find_sources(hass: HomeAssistant, config: Configuration) -> dict[str, Sources]:
    entities = er.async_get(hass)
    network = {item["mac"]: item for item in network_devices(hass)}
    out = {}
    for person in config.everybody():
        devices = list(person.phones)
        by_hand = _by_hand(hass, person)
        # Settings from 0.1 only name single sensors: their phone knows more.
        for entity_id in (person.wifi_entity, person.router_entity, person.location_entity):
            entry = entities.async_get(entity_id) if entity_id and not devices else None
            if entry and entry.platform == APP and entry.device_id:
                devices.append(entry.device_id)
        phones = [phone for item in devices if (phone := _phone(hass, item)) is not None]
        if by_hand is not None:
            if by_hand.wifi and _is_position(hass, by_hand.wifi):
                by_hand.location = by_hand.location or by_hand.wifi
                by_hand.wifi = ""
            phones.append(by_hand)
        seen = [network[mac] for mac in person.macs if mac in network]
        out[person.id] = Sources(
            phones=phones,
            trackers=[item["entity_id"] for item in seen],
            names={item["entity_id"]: str(item["name"]) for item in seen},
        )
    return out


@callback
def app_phones(hass: HomeAssistant) -> list[dict[str, str]]:
    """Every device with the Home Assistant app."""
    devices = dr.async_get(hass)
    out = []
    for entry in hass.config_entries.async_entries(APP):
        for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
            out.append({"id": device.id, "name": device.name_by_user or device.name or "Handy"})
    return sorted(out, key=lambda item: item["name"].casefold())


@callback
def network_devices(hass: HomeAssistant) -> list[dict[str, Any]]:
    """What the router reports: every device with its address."""
    out: dict[str, dict[str, Any]] = {}
    for state in hass.states.async_all("device_tracker"):
        mac = str(state.attributes.get("mac") or state.attributes.get("mac_address") or "").lower()
        if mac.count(":") == 5:
            out[mac] = {
                "mac": mac,
                "entity_id": state.entity_id,
                "name": state.attributes.get("host_name") or state.name,
                "home": state.state == "home",
            }
    return sorted(out.values(), key=lambda item: str(item["name"]).casefold())


@callback
def paired_devices(hass: HomeAssistant, sources: dict[str, Sources]) -> list[str]:
    """Names in the Bluetooth lists of the phones, to choose the car from."""
    names: set[str] = set()
    for item in sources.values():
        for phone in item.phones:
            state = hass.states.get(phone.bluetooth) if phone.bluetooth else None
            if state is None or state.state in NOT_READABLE:
                continue
            for key in ("paired_devices", "connected_paired_devices"):
                values = state.attributes.get(key) or []
                for value in [values] if isinstance(values, str) else values:
                    names.add(bluetooth_name(str(value)))
    return sorted((name for name in names if name), key=str.casefold)


def bluetooth_name(value: str) -> str:
    """„AA:BB:CC:DD:EE:FF (Auto)" → „Auto"."""
    head, found, tail = value.partition("(")
    if found and head.strip().count(":") == 5:
        return tail.rstrip().removesuffix(")").strip()
    return value.strip()
