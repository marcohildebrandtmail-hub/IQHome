/* IQHome 0.1.0 · Regeln: who lives here, and which signs mean what */
import { box, entityList, field, oneEntity, signList } from "./iqhome-form.js?v=0.1.0";
import {
  completeSettings, escapeHtml, getPath, icon, networkValue, parseSettings, setPath,
} from "./iqhome-utils.js?v=0.1.0";

const MOTION = ["binary_sensor"];
const number = (min, step = 1) => ({ type: "number", attrs: `min="${min}" step="${step}" inputmode="decimal"` });

function countText(count, one, many) {
  return count === 0 ? `noch keine ${many}` : `${count} ${count === 1 ? one : many}`;
}

function listField(label, path, values, hint) {
  return `<label class="field">${escapeHtml(label)}
    <input type="text" data-path="${path}" data-list value="${escapeHtml(values.join(", "))}" autocapitalize="off" autocomplete="off">
    <small>${escapeHtml(hint)}</small></label>`;
}

function takeButton(path, entityId, label) {
  return `<button class="btn btn-sm" data-take="${path}" data-from="${escapeHtml(entityId)}" ${entityId ? "" : "disabled"}>${icon("mdi:wifi-plus")} ${label}</button>`;
}

function personHtml(panel, person, index) {
  const at = `persons.${index}`;
  const seen = panel._state.persons.find((item) => item.id === person.id);
  return `<div class="sub"><div class="sub-head">${field("Name", `${at}.name`, person.name)}
      <button class="btn btn-sm btn-danger" data-remove="${at}" aria-label="Person entfernen">${icon("mdi:delete-outline")}</button></div>
    ${seen ? `<p class="meta seen">Zurzeit: ${escapeHtml(seen.state)}${seen.why ? `, ${escapeHtml(seen.why)}` : ""}</p>` : ""}
    <h4>WLAN des Handys</h4>
    <p class="meta">Der Sensor „WLAN-Verbindung“ der Home-Assistant-App oder das Gerät aus dem Router.</p>
    ${oneEntity(panel, `${at}.wifi_entity`, ["sensor", "device_tracker", "binary_sensor"], "WLAN-Sensor suchen")}
    ${person.wifi_entity.startsWith("sensor.") || !person.wifi_entity ? `<div class="take">${listField("Name eures WLANs", `${at}.wifi_names`, person.wifi_names, "Mehrere mit Komma trennen")}
      ${takeButton(`${at}.wifi_names`, person.wifi_entity, "Aktuelles WLAN übernehmen")}</div>` : ""}
    <h4>Kennung des Routers (empfohlen)</h4>
    <p class="meta">Der Sensor „WLAN-BSSID“ der App. Daran erkennt IQHome euren echten Router. Ein Hotspot mit gleichem Namen zählt dann nicht.</p>
    ${oneEntity(panel, `${at}.router_entity`, ["sensor"], "BSSID-Sensor suchen")}
    <div class="take">${listField("Kennungen eurer Router", `${at}.router_ids`, person.router_ids, "Jeder Zugangspunkt und jedes Frequenzband hat eine eigene")}
      ${takeButton(`${at}.router_ids`, person.router_entity, "Aktuellen Router übernehmen")}</div>
    <h4>Entfernung</h4>
    <p class="meta">Ein Sensor mit der Entfernung nach Hause oder das Handy mit seinem Standort.</p>
    ${oneEntity(panel, `${at}.location_entity`, ["sensor", "device_tracker", "person"], "Entfernung oder Standort suchen")}
  </div>`;
}

function childHtml(panel, child, index) {
  const at = `children.${index}`;
  return `<div class="sub"><div class="sub-head">${field("Name", `${at}.name`, child.name)}
      <button class="btn btn-sm btn-danger" data-remove="${at}" aria-label="Kind entfernen">${icon("mdi:delete-outline")}</button></div>
    <h4>Schläft, wenn eines davon zutrifft</h4>
    ${signList(panel, `${at}.signs`, "Babyphone oder Nachtlicht suchen")}</div>`;
}

function sections(panel) {
  const d = panel._draft;
  const { rules, night, compare } = d;
  const signs = compare.away.length + compare.night.length + compare.vacation.length;
  return [
    ["persons", {
      icon: "mdi:account-multiple", title: "Personen",
      meta: d.persons.length ? escapeHtml(d.persons.map((p) => p.name || "ohne Namen").join(", ")) : "noch keine Personen",
      body: () => `${d.persons.map((person, i) => personHtml(panel, person, i)).join("")}
        <button class="btn" data-new="persons">${icon("mdi:account-plus")} Person hinzufügen</button>`,
    }],
    ["distance", {
      icon: "mdi:map-marker-distance", title: "Kommen und gehen",
      meta: `da bis ${escapeHtml(rules.home_radius_km)} km · weg ab ${escapeHtml(rules.away_distance_m)} m nach ${escapeHtml(rules.away_minutes)} Min.`,
      body: () => `<div class="form-grid">
        ${field("„Da“ nur bis (km)", "rules.home_radius_km", rules.home_radius_km, { ...number(0.1, 0.1), hint: "Im WLAN, aber weiter weg: Das ist ein Widerspruch, und nichts ändert sich." })}
        ${field("„Weg“ ab (m)", "rules.away_distance_m", rules.away_distance_m, { ...number(50, 10), hint: "Näher am Haus zählt niemand als weg, auch ohne WLAN." })}
        ${field("und nicht im WLAN seit (Min.)", "rules.away_minutes", rules.away_minutes, { ...number(0), hint: "Überbrückt kurze Aussetzer des Handys." })}
        ${field("Ankunft auch ohne WLAN bis (m)", "rules.arrival_radius_m", rules.arrival_radius_m, { ...number(0, 10), hint: "0 = aus. Sonst zählt schon der Standort am Haus, bevor das Handy im WLAN ist." })}
      </div>`,
    }],
    ["night", {
      icon: "mdi:weather-night", title: "Nacht",
      meta: `ab ${escapeHtml(rules.night_from)} Uhr · aufstehen ab ${escapeHtml(rules.wake_from)} Uhr · ${escapeHtml(rules.quiet_minutes)} Min. Ruhe`,
      body: () => `<p class="meta">Nacht ist, wenn sich zuletzt jemand am Bett bewegt hat und danach im übrigen Haus Ruhe war.</p>
        <div class="form-grid gap">
        ${field("Frühestens ab", "rules.night_from", rules.night_from, { type: "time" })}
        ${field("Aufstehen ab", "rules.wake_from", rules.wake_from, { type: "time", hint: "Vorher zählt Bewegung nur als kurzer Gang." })}
        ${field("Ruhe im Haus (Min.)", "rules.quiet_minutes", rules.quiet_minutes, number(1))}</div>
        <h4>Melder am Bett</h4>${entityList(panel, "night.bed_sensors", MOTION, "Melder suchen")}
        <h4>Melder im übrigen Haus</h4><p class="meta">Hier muss Ruhe sein.</p>${entityList(panel, "night.quiet_sensors", MOTION, "Melder suchen")}
        <h4>Melder auf dem Weg nach unten</h4><p class="meta">Bewegung hier heißt aufgestanden. Ohne Auswahl zählen alle Melder im übrigen Haus.</p>${entityList(panel, "night.wake_sensors", MOTION, "Melder suchen")}
        <h4>Handy lädt</h4><p class="meta">Hilft, wenn der Melder am Bett nichts gesehen hat.</p>${signList(panel, "night.charging", "Ladezustand suchen", { persons: true })}
        <h4>Jemand ist noch wach</h4><p class="meta">Zum Beispiel ein laufender Fernseher. Dann zählt das ladende Handy nicht.</p>${signList(panel, "night.awake", "Gerät suchen")}`,
    }],
    ["children", {
      icon: "mdi:teddy-bear", title: "Kinder",
      meta: d.children.length ? escapeHtml(d.children.map((c) => c.name || "ohne Namen").join(", ")) : "noch keine Kinder",
      body: () => `<p class="meta">Schläft ein Kind, geht nichts aus. Das Haus soll später nur leiser werden.</p>
        ${d.children.map((child, i) => childHtml(panel, child, i)).join("")}
        <button class="btn" data-new="children">${icon("mdi:plus")} Kind hinzufügen</button>`,
    }],
    ["guest", {
      icon: "mdi:account-group", title: "Besuch", meta: countText(d.guest_signs.length, "Zeichen", "Zeichen"),
      body: () => `<p class="meta">Trifft eines davon zu, ist Besuch da. Der Knopf auf der Startseite geht immer.</p>${signList(panel, "guest_signs", "Helfer oder Sensor suchen")}`,
    }],
    ["vacation", {
      icon: "mdi:palm-tree", title: "Urlaub",
      meta: `um ${escapeHtml(rules.vacation_time)} Uhr alle über ${escapeHtml(rules.vacation_km)} km weg`,
      body: () => `<div class="form-grid">${field("Uhrzeit", "rules.vacation_time", rules.vacation_time, { type: "time" })}
        ${field("Alle weiter weg als (km)", "rules.vacation_km", rules.vacation_km, { ...number(1), hint: "Seid ihr wieder näher, gilt das als Rückweg." })}</div>`,
    }],
    ["openings", {
      icon: "mdi:window-open-variant", title: "Fenster und Türen", meta: countText(d.openings.length, "Kontakt", "Kontakte"),
      body: () => `<p class="meta">Steht beim Verlassen oder Schlafengehen etwas offen, steht es im Protokoll.</p>${entityList(panel, "openings", ["binary_sensor", "sensor", "cover", "lock"], "Fenster oder Tür suchen")}`,
    }],
    ["compare", {
      icon: "mdi:compare", title: "Vergleich mit der bisherigen Automatik",
      meta: compare.away.length ? countText(signs, "Zeichen", "Zeichen") : "noch nicht eingerichtet",
      body: () => `<p class="meta">Woran sieht man heute, in welchem Zustand das Haus ist? IQHome vergleicht das mit seiner eigenen Meinung.</p>
        <h4>Abwesend, wenn</h4>${signList(panel, "compare.away", "Helfer oder Alarm suchen")}
        <h4>Nacht, wenn</h4>${signList(panel, "compare.night", "Helfer oder Alarm suchen")}
        <h4>Urlaub, wenn</h4>${signList(panel, "compare.vacation", "Helfer oder Alarm suchen")}`,
    }],
    ["backup", {
      icon: "mdi:tray-arrow-down", title: "Einstellungen sichern und einlesen", meta: "alles in einem Text",
      body: () => `<h4>Sichern</h4><p class="meta">Enthält auch den Namen eures WLANs und die Kennungen der Router. Bitte nicht öffentlich teilen.</p>
        <textarea id="backup-out" readonly aria-label="Eure Einstellungen">${escapeHtml(JSON.stringify(d, null, 1))}</textarea>
        <div class="btn-row"><button class="btn" id="backup-copy">${icon("mdi:content-copy")} Kopieren</button></div>
        <h4>Einlesen</h4><p class="meta">Text einfügen oder Datei wählen. Gespeichert wird erst, wenn du danach auf „Speichern“ tippst.</p>
        <textarea id="backup-in" aria-label="Einstellungen einfügen" placeholder="Hier einfügen" autocapitalize="off" spellcheck="false"></textarea>
        <div class="btn-row"><button class="btn btn-primary" id="backup-read">Einlesen</button>
        <label class="btn">${icon("mdi:file-outline")} Datei wählen<input id="backup-file" type="file" accept=".json,application/json,text/plain" hidden></label></div>`,
    }],
  ];
}

export function renderRules(panel) {
  return sections(panel).map(([key, content]) => box(panel, key, content)).join("");
}

function readBackup(panel, text) {
  try {
    panel._draft = completeSettings(parseSettings(text), panel._draft);
  } catch (err) {
    panel._toast(err.message, true);
    return;
  }
  panel._open.clear();
  panel._changed(true);
  panel._toast("Eingelesen. Bitte ansehen und dann speichern.");
}

export function bindRules(panel, root) {
  root.querySelectorAll("[data-take]").forEach((el) =>
    el.addEventListener("click", () => {
      const value = networkValue(panel._hass, el.dataset.from);
      if (!value) {
        panel._toast("Der Sensor liefert gerade keinen Wert. Ist das Handy im WLAN und der Sensor in der App an?", true);
        return;
      }
      const list = getPath(panel._draft, el.dataset.take);
      if (!list.includes(value)) setPath(panel._draft, el.dataset.take, [...list, value]);
      panel._changed(true);
      panel._toast("Übernommen. Das stimmt nur, wenn das Handy gerade bei euch zu Hause ist.");
    }));
  root.querySelector("#backup-copy")?.addEventListener("click", async () => {
    const out = root.querySelector("#backup-out");
    out.select();
    try {
      await navigator.clipboard.writeText(out.value);
      panel._toast("Kopiert");
    } catch {
      panel._toast(document.execCommand("copy") ? "Kopiert" : "Bitte von Hand kopieren, der Text ist markiert");
    }
  });
  root.querySelector("#backup-read")?.addEventListener("click", () =>
    readBackup(panel, root.querySelector("#backup-in").value));
  root.querySelector("#backup-file")?.addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (file) readBackup(panel, await file.text());
  });
}

export const RULES_CSS = `
.take { display: flex; flex-wrap: wrap; gap: 8px; align-items: flex-start; margin-top: 10px; }
.take .field { flex: 1 1 220px; }
.take .btn { margin-top: 24px; min-height: 42px; }
.seen { margin: -4px 0 14px; }
.form-grid.gap { margin-top: 12px; }
@container panel (max-width: 560px) { .take .btn { margin-top: 0; width: 100%; } }
`;
