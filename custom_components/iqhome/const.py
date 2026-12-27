"""Constants for the IQHome integration."""

import json
from pathlib import Path

DOMAIN = "iqhome"
NAME = "IQHome"
# The only place with the version is the manifest.
VERSION: str = json.loads(
    (Path(__file__).parent / "manifest.json").read_text(encoding="utf-8")
)["version"]
PANEL_WEBCOMPONENT = f"iqhome-panel-{VERSION.replace('.', '-')}"
STORAGE_VERSION = 1
# Sent to every open page when something it shows has changed.
SIGNAL_UPDATE = f"{DOMAIN}_update"

PLATFORMS: list[str] = ["binary_sensor", "sensor"]

# The house has exactly one of these states.
HOME = "zu_hause"
AWAY = "abwesend"
NIGHT = "nacht"
VACATION = "urlaub"
HOUSE_STATES = (HOME, AWAY, NIGHT, VACATION)
HOUSE_STATE_NAMES = {
    HOME: "Zu Hause",
    AWAY: "Abwesend",
    NIGHT: "Nacht",
    VACATION: "Urlaub",
}

# How a person is seen. UNKNOWN only exists until the first clear signals arrive.
PRESENT = "da"
GONE = "weg"
UNKNOWN = "unbekannt"

# Where exactly somebody is. The first three count as "da", the next two as "weg".
IN_HOUSE = "im_haus"
AT_HOUSE = "am_haus"
NEARBY = "in_der_naehe"
COMING = "kommt_heim"
FAR = "unterwegs"
PLACE_NAMES = {
    IN_HOUSE: "im Haus",
    AT_HOUSE: "draußen am Haus",
    NEARBY: "in der Nähe",
    COMING: "gleich da",
    FAR: "unterwegs",
    UNKNOWN: "unbekannt",
}
STATE_OF_PLACE = {
    IN_HOUSE: PRESENT, AT_HOUSE: PRESENT, NEARBY: PRESENT, COMING: GONE, FAR: GONE,
}
