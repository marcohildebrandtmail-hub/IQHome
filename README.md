# IQHome

Lokale Home-Assistant-Integration, die an **einer einzigen Stelle** entscheidet, wer zu Hause ist und in welchem Zustand das Haus ist: **Zu Hause, Abwesend, Nacht oder Urlaub**. Mit eigener deutscher Seite in der Seitenleiste.

> **Die Hausautomatik läuft im Vergleichsbetrieb.** Sie protokolliert ihre Entscheidungen und schaltet keine Geräte. Die Tasten für IQLight und IQAlarm auf der Startseite senden dagegen echte Befehle. Die Berechtigungen und PIN-Prüfungen der jeweiligen Integration gelten weiterhin.

IQHome gehört zu [IQLight](https://github.com/marcohildebrandtmail-hub/IQLight) (Licht) und [IQAlarm](https://github.com/marcohildebrandtmail-hub/IQAlarm) (Alarm). Beide sind auf der Startseite zu sehen, bleiben aber eigene Integrationen mit eigenen Updates. IQHome läuft auch ohne sie.

## Installieren

1. In Home Assistant **Einstellungen → Marketplace** öffnen und oben rechts **Über Link hinzufügen** wählen.
2. `https://github.com/marcohildebrandtmail-hub/IQHome` eintragen, danach IQHome öffnen und **Installieren** wählen.
3. Falls Home Assistant danach nicht selbst fragt: **Einstellungen → Geräte & Dienste → Integration hinzufügen → IQHome**.
4. IQHome steht jetzt in der Seitenleiste. Dort unter **Regeln** die Personen eintragen und ihr Handy wählen.

In Home Assistant vor 2026.11 geht dasselbe über HACS als benutzerdefiniertes Repository vom Typ Integration.

## Wie IQHome erkennt, wer da ist

Ein einzelnes Zeichen reicht nie. IQHome wägt für jede Person alles ab, was es gibt: WLAN, Router, Ortung, das Bluetooth im Auto, Türen und Kameras.

| Was passiert | Was IQHome daraus macht |
|---|---|
| Handy am eigenen Router, oder im WLAN mit eurem Namen und laut Ortung in der Nähe | im Haus |
| WLAN weg, laut Ortung noch auf dem Grundstück | draußen am Haus, also **da** |
| WLAN weg, ein Stück weiter, zum Beispiel beim Nachbarn | in der Nähe, zählt noch als **da** |
| WLAN weg und das Handy ist mit dem Auto verbunden | **weg**, nach 30 Sekunden, ohne auf die Ortung zu warten |
| Zwei Handys verlieren das WLAN im selben Moment, eines sitzt im Auto | beide **weg** |
| Länger als 2 Minuten über 500 m entfernt | **weg** |
| Das Handy meldet keine Koordinaten, aber „nicht zu Hause“ oder eine entfernte Zone | **weg**, nach 2 Minuten. In eurem WLAN zählt das WLAN mehr |
| WLAN weg, und 12 Stunden lang kommt kein neuer Standort | **weg**. In einem anderen WLAN schon nach 2 Stunden. Nach der halben Zeit steht „Unsicher“ dabei |
| WLAN mit eurem Namen, aber laut Ortung weit entfernt | ein Hotspot, zählt nicht |
| Wieder in der Nähe | gleich da. **Da** erst mit WLAN, Tür, Kamera oder wenn die Person bleibt |

Neben jeder Person steht das Handy, an dem IQHome sie gerade erkennt. Der Name kommt aus der App oder vom Router. Weiß Home Assistant ihn nicht, zum Beispiel bei einem Ping, trägst du ihn unter **Regeln** im Feld „Handy“ ein.

Unter **Regeln → Personen** und **Bekannter Besuch** steht bei jedem, woran IQHome ihn erkennt und was dieses Zeichen gerade meldet: App, WLAN, Standort, Auto oder Tür. Antippen öffnet es, die kleinen Knöpfe darunter fügen ein weiteres hinzu.

Bei jeder Person zeigt die Startseite auf Antippen, welche Zeichen gerade dafür und dagegen sprechen. Stimmt es nicht, genügt ein Knopf. Er gilt, bis die Zeichen etwas Neues sagen. Ein Sensor, der kurz ausfällt und dann dasselbe meldet wie vorher, zählt nicht als neu.

- **Handy mit der Home-Assistant-App:** Du wählst nur das Handy, IQHome sucht sich die Sensoren selbst. Fehlt ein nützlicher, sagt die Startseite, welchen du in der App einschalten kannst.
- **Handy, das nur die Zone sendet:** Das lässt sich in der App so einstellen. Dann ist die Zone „Zuhause“ die Grenze, und Garten oder Nachbarschaft unterscheidet IQHome nur mit Koordinaten. Auch der Urlaub beginnt dann nicht von selbst. Ganz ohne Standort zählt das Handy wie eines ohne App.
- **Handy ohne App:** IQHome erkennt es an seiner Adresse (MAC) im WLAN, zum Beispiel über die Integration FRITZ!Box Tools. Sie bleibt gleich, auch wenn die IP wechselt.
- **Euer WLAN:** Ist ein Handy 10 Minuten am Haus in einem neuen WLAN, fragt die Startseite einmal, ob es eures ist. So zählt nie das WLAN der Nachbarn. Unter **Regeln** kannst du Namen ergänzen und löschen. Die Router dazu lernt IQHome in etwa einer Stunde von selbst. Einer, der weit weg auftaucht, ist ein Hotspot und zählt nie.
- **Beim Verlassen** berücksichtigt IQHome die Melder im Haus und in der Garage. Unter **Regeln → Türen, Kameras und Melder** lassen sich Tor und Garagenmelder aus den gewählten Geräten zuordnen. Ein noch aktiver Melder verzögert die Abwesenheit. Neue Bewegung nach Torschluss kann eine längere Ruhezeit starten. Bei fahrendem Saugroboter zählen diese Bewegungsmelder nicht.
- **Nach bestätigter Abwesenheit** lösen Bewegungen allein keine Heimkehr aus. Dafür muss ein Bewohner erkannt werden oder ein neuer Besuch vorliegen. Die Alarmbewertung bleibt bei IQAlarm.
- **Neustart:** Nicht erreichbare Sensoren bedeuten nie „weg“, „ruhig“ oder „aufgestanden“. IQHome merkt sich den letzten Stand.

## Besuch

Ein beendeter Besuch beginnt weder durch die Uhrzeit noch durch eine alte Meldung erneut. Ein Besuchsschalter muss erst aus- und wieder einschalten. Das Protokoll nennt die aktive Quelle und zeigt an, wenn sie nicht mehr erreichbar ist.

- **Bekannter Besuch** wird unter **Regeln** mit Namen eingetragen und wie eine Person erkannt, mit oder ohne App.
- **Besuch von Hand** ist der Schalter auf der Startseite. Er endet von selbst nach der Nacht um 10 Uhr oder an dem Tag, den du einträgst. Schaltest du ihn erst nach Mitternacht ein, ist das noch derselbe Morgen. Sind alle weg und niemand kommt ins Haus, endet er schon nach 15 Minuten.

## Zustände des Hauses

| Zustand | Beginnt, wenn | Endet, wenn |
|---|---|---|
| Abwesend | alle Personen weg sind und kein Besuch da ist | der Erste wieder da ist |
| Nacht | ab 21 Uhr zuletzt Bewegung am Bett war und danach 9 Minuten Ruhe im übrigen Haus, oder Knopf „Gute Nacht“ | ab 5 Uhr jemand aufsteht, oder Knopf „Aufgestanden“ |
| Urlaub | um 22 Uhr alle über 70 km weg sind, ganz von allein | der Erste wieder da ist, oder Knopf „Urlaub beenden“ |

Vor 5 Uhr zählt Aufstehen nur als kurzer Gang. Sind Aufstehmelder ausgewählt, beendet morgens nur eine neue Bewegung an einem dieser Melder die Nacht. Ohne Auswahl zählt Bewegung im übrigen Haus. Der Knopf „Aufgestanden“ bleibt unabhängig davon verfügbar.

**Ersatzmelder bei Ausfall** werden einzeln für die abendliche Ruhe ausgewählt. Nur einen Melder angeben, der denselben Bereich zuverlässig erfasst. Ohne Abdeckung startet die volle Ruhezeit erst wieder, sobald der Bereich erfasst ist. Das Protokoll nennt die fehlenden Melder.

## Die Seite

- **Start:** Zustand des Hauses mit Begründung, Personen, Besuch, Urlaub, IQLight und IQAlarm.
- **Geräte:** Gruppen mit einer Einstellung für Verlassen, Nacht und Urlaub, dazu, wann sie wieder angehen. Neue Geräte stehen unter „Noch nicht eingeteilt“ und werden nie angefasst, bis du sie einteilst.
- **Regeln:** Personen, bekannter Besuch, Autos, Türen, Kameras und Melder, WLAN, Zeiten, Kinder, Fenster. Hier lassen sich die Einstellungen auch sichern und einlesen.
- **Vergleich:** wer etwas zuerst gemerkt hat, IQHome oder die bisherige Automatik. Getrennt für das Haus, den Besuch und jede Person, auf die Sekunde genau.
- **Protokoll:** was in den letzten 35 Tagen war, nach Themen gefiltert: Haus, Personen, Besuch, Nacht und Kinder, Urlaub, Türen und Alarm, Geräte. Bei jedem Wechsel steht, was IQHome getan hätte und was eure Automatisierungen wirklich geschaltet haben.

Zwei offene Fenster stören sich nicht: Gespeichert wird nur, was in diesem Fenster geändert wurde. Wurde dieselbe Einstellung inzwischen woanders geändert, fragt IQHome nach. Die letzten fünf Fassungen bleiben erhalten und lassen sich unter **Regeln → Einstellungen sichern und einlesen** zurückholen. Ist die Datei mit den Einstellungen beschädigt, nimmt IQHome beim Start diese Sicherung.

Eine Datei mit `"partial": true` ergänzt beim Einlesen nur, was in ihr steht, und lässt den Rest, wie er ist. Das gilt auch innerhalb einer Person oder einer Gruppe: Was den gleichen Namen hat, wird ergänzt, nicht ersetzt. Passt ein Teil der Datei nicht, sagt die Seite welcher, und übernimmt nichts.

## Entitäten und Aktionen

| Entität | Bedeutung |
|---|---|
| `sensor.iqhome_haus` | `zu_hause`, `abwesend`, `nacht`, `urlaub`, mit Begründung im Attribut `grund` |
| `binary_sensor.iqhome_<name>_da` | je Person |
| `binary_sensor.iqhome_<name>_schlaft` | je Kind |
| `binary_sensor.iqhome_besuch` | Besuch, mit Begründung |

Aktionen: `iqhome.good_night`, `iqhome.good_morning`, `iqhome.set_guest`, `iqhome.end_vacation`. `set_guest` nimmt auf Wunsch einen Tag, bis zu dem der Besuch bleibt. Alle ändern nur, was IQHome denkt. Auslösen darf sie, wer `sensor.iqhome_haus` steuern darf: der ganze Haushalt, aber kein Benutzer, der nur lesen darf. Die Seite selbst ist für Administratoren.

Läuft Home Assistant auf Englisch, heißen neue Entitäten `sensor.iqhome_house` und `binary_sensor.iqhome_guests`. Vorhandene behalten ihren Namen.

### Beispiele für Automatisierungen

Die automatische Auswertung schaltet selbst nichts, deine Automatisierungen können sich aber schon nach ihm richten. Der Zustand des Hauses ist dafür besser als eine einzelne Person, denn er kennt auch Besuch und Bewegung im Haus.

Eine Nachricht, wenn niemand mehr da ist und ein Fenster offen steht:

```yaml
alias: Fenster offen, niemand da
triggers:
  - trigger: state
    entity_id: sensor.iqhome_haus
    to: abwesend
conditions:
  - condition: state
    entity_id: binary_sensor.fenster_kueche
    state: "on"
actions:
  - action: notify.notify
    data:
      message: "Das Küchenfenster ist noch offen ({{ state_attr('sensor.iqhome_haus', 'grund') }})."
```

Ein Taster am Bett, der die Nacht beginnt:

```yaml
alias: Gute Nacht am Bett
triggers:
  - trigger: state
    entity_id: input_button.gute_nacht
actions:
  - action: iqhome.good_night
```

Besuch bis zu einem festen Tag:

```yaml
alias: Besuch bis übermorgen
triggers:
  - trigger: state
    entity_id: input_button.besuch
actions:
  - action: iqhome.set_guest
    data:
      present: true
      until: "{{ (now() + timedelta(days=2)).date() }}"
```

## Was IQHome nicht wissen kann

- **Das Handy ist die Person.** Bleibt es zu Hause liegen, gilt die Person als da. Wer kein Handy hat, zählt nur über einen anderen Sensor, zum Beispiel ein Kind über seine Schlafzeichen.
- **Ein Handy mit App, das zu Hause ausgeht,** meldet sich nicht ab. Die Person bleibt da, bis das Handy wieder etwas sagt oder du es auf der Startseite korrigierst.
- **Der Standort kommt vom Handy.** Schickt es ihn selten, merkt IQHome das Heimkommen und Wegfahren später. Im Auto hilft das Bluetooth.
- **Urlaub** braucht Handys, die ihre Entfernung oder Koordinaten senden, und zwar von allen Personen.
- **Türen und Alarm** werden nie automatisch geschaltet. Über die IQAlarm-Tasten kannst du die Anlage von Hand bedienen.

## Hilfe bei Problemen

| Was du siehst | Was hilft |
|---|---|
| Jemand ist da oder weg, und es stimmt nicht | Auf der Startseite die Person antippen. Dort steht, welches Zeichen den Ausschlag gibt. „Stimmt nicht“ korrigiert es, bis die Zeichen etwas Neues sagen |
| „noch kein Handy gewählt“ oder ein Hinweis auf einen fehlenden Sensor | Unter **Regeln** das Handy wählen und den genannten Sensor in der App einschalten: **Einstellungen → Companion App → Sensoren verwalten** |
| Im Protokoll steht „Zeichen nicht lesbar“ | Die Bedingung passt nicht zu dem, was die Entität meldet. Unter **Regeln** ansehen |
| Die Seite bleibt nach einem Update leer oder alt | Den Browser neu laden, am Handy die App ganz schließen und wieder öffnen |
| Home Assistant meldet, dass die Einstellungen nicht lesbar sind | Eine Sicherung von Home Assistant einspielen, oder IQHome entfernen und neu hinzufügen |

Für eine Fehlermeldung gibt es unter **Einstellungen → Geräte & Dienste → IQHome** im Menü mit den drei Punkten **Diagnosedaten herunterladen**. In der Datei stehen Einstellungen, Zustand und die letzten 300 Einträge aus dem Protokoll. Namen, WLAN, Adressen und Entitäten sind darin durch Nummern ersetzt. Bitte trotzdem kurz ansehen, bevor du sie weitergibst. Fehler meldest du unter [Issues](https://github.com/marcohildebrandtmail-hub/IQHome/issues).

**Debug-Protokoll aktivieren** im selben Menü schreibt jeden Eintrag zusätzlich in das Protokoll von Home Assistant. Dort stehen auch Namen.

## Entfernen

1. Wer sie behalten will, sichert zuerst die Einstellungen: **Regeln → Einstellungen sichern und einlesen**.
2. **Einstellungen → Geräte & Dienste → IQHome**, im Menü mit den drei Punkten **Löschen**. Damit verschwinden die Seite, die Entitäten, alle Einstellungen und das Protokoll.
3. Bietet Home Assistant dabei an, auch die Dateien zu entfernen, **Deinstallieren** wählen. Sonst IQHome danach im Marketplace deinstallieren. Zum Schluss neu starten.

Automatisierungen, die Entitäten oder Aktionen von IQHome verwenden, laufen danach nicht mehr richtig.

## Datenschutz

Alles bleibt in Home Assistant. IQHome fragt keinen Dienst im Internet ab. Namen, WLAN und Geräte stehen nur in den eigenen Einstellungen, nie im Code. Die gesicherten Einstellungen enthalten Namen, WLAN und Adressen von Handys, also nicht öffentlich teilen.

## Entwicklung

Mit Python 3.14 und Node 24:

```bash
python -m pip install ruff mypy "pytest-homeassistant[bluetooth]"
constraints=$(python -c "import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / 'package_constraints.txt')")
python -m pip install -c "$constraints" home-assistant-frontend hassil home-assistant-intents habluetooth
python -m ruff check .
python -m mypy
python -m pytest -q
node --test tests/frontend/*.test.mjs
```

Die Versionsnummer steht nur in `manifest.json`. Kommt eine neue auf `main` an und sind alle Tests grün, entsteht das Release von selbst. Getestet wird mit der ältesten Version von Home Assistant aus `hacs.json` und mit der neuesten.
