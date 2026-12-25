"""Constants for the IQHome integration."""

DOMAIN = "iqhome"
NAME = "IQHome"
VERSION = "0.1.0"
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
