# IQHome

Lokale Home-Assistant-Integration, die an **einer einzigen Stelle** entscheidet, wer zu Hause ist und in welchem Zustand das Haus ist: **Zu Hause, Abwesend, Nacht oder Urlaub**. Mit eigener deutscher Seite in der Seitenleiste.

> **Version 0.1 liest nur mit.** IQHome zeigt und notiert, was es tun würde, und schaltet nichts. So lässt es sich einige Wochen neben den vorhandenen Automatisierungen beobachten.

IQHome gehört zu [IQLight](https://github.com/marcohildebrandtmail-hub/IQLight) (Licht) und [IQAlarm](https://github.com/marcohildebrandtmail-hub/IQAlarm) (Alarm). Beide sind auf der Startseite zu sehen, bleiben aber eigene Integrationen mit eigenen Updates. IQHome läuft auch ohne sie.

## Installieren

1. In Home Assistant **Einstellungen → Marketplace** öffnen und oben rechts **Über Link hinzufügen** wählen.
2. `https://github.com/marcohildebrandtmail-hub/IQHome` eintragen, danach IQHome öffnen und **Installieren** wählen.
3. Falls Home Assistant danach nicht selbst fragt: **Einstellungen → Geräte & Dienste → Integration hinzufügen → IQHome**.
4. IQHome steht jetzt in der Seitenleiste. Dort unter **Regeln** die Personen eintragen.

In Home Assistant vor 2026.11 geht dasselbe über HACS als benutzerdefiniertes Repository vom Typ Integration.

## Wie IQHome entscheidet

Ein einzelnes Zeichen reicht nie. Widersprechen sich zwei, bleibt der Zustand, wie er ist, und das Protokoll nennt den Grund.

| Zustand | Beginnt, wenn | Endet, wenn |
|---|---|---|
| Person ist da | Handy im Heim-WLAN **und** laut Ortung in der Nähe, oder der eigene Router ist erkannt | die Person als weg gilt |
| Person ist weg | Handy 2 Minuten nicht im Heim-WLAN **und** über 500 m entfernt | die Person wieder da ist |
| Abwesend | alle Personen weg sind und kein Besuch da ist | der Erste wieder da ist |
| Nacht | ab 21 Uhr zuletzt Bewegung am Bett war und danach 9 Minuten Ruhe im übrigen Haus, oder Knopf „Gute Nacht“ | ab 5 Uhr jemand aufsteht, oder Knopf „Aufgestanden“ |
| Urlaub | um 22 Uhr alle über 70 km weg sind, oder eingetragen | der Erste wieder da ist, oder am Rückkehrtag |

Alle Zeiten und Entfernungen sind einstellbar.

- **Hotspot mit gleichem Namen:** Trägst du die Kennung eures Routers ein (Sensor „WLAN-BSSID“ der Home-Assistant-App), zählt ein fremdes WLAN mit demselben Namen nicht.
- **Neustart:** Nicht erreichbare Sensoren bedeuten nie „weg“, „ruhig“ oder „aufgestanden“. IQHome merkt sich den letzten Stand.
- **Falscher Stand:** IQHome prüft jede Minute neu. Ein verpasster Moment korrigiert sich von selbst.
- **Nachts kurz aufstehen:** Vor 5 Uhr zählt das nur als kurzer Gang.
- **Noch jemand im Haus:** Bewegung allein bedeutet nie „jemand da“, denn auch Saugroboter lösen Melder aus.

## Die Seite

- **Start:** Zustand des Hauses mit Begründung, Personen, Besuch, Urlaub, IQLight und IQAlarm.
- **Geräte:** Gruppen mit einer Einstellung für Verlassen, Nacht und Urlaub, dazu, wann sie wieder angehen. Neue Geräte stehen unter „Noch nicht eingeteilt“ und werden nie angefasst, bis du sie einteilst.
- **Regeln:** Personen, Zeiten, Melder, Kinder, Besuch, Fenster. Hier lassen sich die Einstellungen auch sichern und einlesen.
- **Vergleich:** wie oft IQHome und die bisherige Automatik derselben Meinung sind, und jeder Unterschied über 5 Minuten.
- **Protokoll:** was IQHome in den letzten 35 Tagen bemerkt hat und was es getan hätte.

## Entitäten und Aktionen

| Entität | Bedeutung |
|---|---|
| `sensor.iqhome_haus` | `zu_hause`, `abwesend`, `nacht`, `urlaub`, mit Begründung im Attribut `grund` |
| `binary_sensor.iqhome_<name>_da` | je Person |
| `binary_sensor.iqhome_<name>_schlaft` | je Kind |
| `binary_sensor.iqhome_besuch` | Besuch |

Aktionen: `iqhome.good_night`, `iqhome.good_morning`, `iqhome.set_guest`, `iqhome.set_vacation`. Sie ändern nur, was IQHome denkt.

## Datenschutz

Alles bleibt in Home Assistant. IQHome fragt keinen Dienst im Internet ab. Namen, WLAN und Geräte stehen nur in den eigenen Einstellungen, nie im Code. Die gesicherten Einstellungen enthalten den Namen des WLANs, also nicht öffentlich teilen.

## Entwicklung

Mit Python 3.14 und Node 24:

```bash
python -m pip install ruff pytest-homeassistant-custom-component
constraints=$(python -c "import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / 'package_constraints.txt')")
python -m pip install -c "$constraints" home-assistant-frontend hassil home-assistant-intents habluetooth
python -m ruff check .
python -m pytest -q
node --test tests/frontend/*.test.mjs
```

Ein neuer Stand braucht dieselbe Versionsnummer in `manifest.json`, `const.py` und den Dateien in `frontend/`, ein Test prüft das. Kommt sie auf `main` an, entsteht das Release von selbst.
