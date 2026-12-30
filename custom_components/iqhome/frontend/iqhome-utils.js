/* IQHome · helpers without a page, all testable with Node */

export const HOUSE = {
  zu_hause: { name: "Zu Hause", icon: "mdi:home-heart" },
  abwesend: { name: "Abwesend", icon: "mdi:home-export-outline" },
  nacht: { name: "Nacht", icon: "mdi:weather-night" },
  urlaub: { name: "Urlaub", icon: "mdi:palm-tree" },
};
/** The states a device group can be planned for. */
export const PLANNED = { abwesend: "Haus verlassen", nacht: "Nacht", urlaub: "Urlaub" };

export const ACTIONS = {
  off: "Aus",
  keep: "Nicht ändern",
  close: "Zu",
  arm: "Scharf",
  lower: "Absenken",
  schedule: "Nach Uhrzeit",
  start: "Starten",
  notify: "Nur melden",
  never: "Nie anfassen",
};
export const RETURNS = {
  none: "Von Hand",
  arrival: "Beim Heimkommen",
  previous: "Beim Heimkommen, wenn es vorher an war",
  approach: "Auf dem Rückweg",
  motion: "Bei Bewegung (IQLight)",
  other: "Macht eine andere Automatik",
};
export const TESTS = {
  on: "ist an",
  off: "ist aus",
  is: "ist",
  is_not: "ist nicht",
  above: "über",
  below: "unter",
  contains: "enthält",
};
/** Where a person is. Badge: short, look: colour. */
export const PLACES = {
  im_haus: { text: "da", badge: "good" },
  am_haus: { text: "draußen am Haus", badge: "good" },
  in_der_naehe: { text: "in der Nähe", badge: "info" },
  kommt_heim: { text: "gleich da", badge: "info" },
  unterwegs: { text: "weg", badge: "" },
  unbekannt: { text: "unbekannt", badge: "warn" },
};
export const NOT_READABLE = ["unavailable", "unknown"];

const ALARM = {
  disarmed: "Unscharf",
  armed_home: "Scharf, jemand ist da",
  armed_away: "Scharf, alle weg",
  armed_night: "Scharf für die Nacht",
  armed_vacation: "Scharf im Urlaub",
  arming: "Wird scharf",
  pending: "Wartet auf Eingabe",
  triggered: "Alarm!",
  unavailable: "Nicht erreichbar",
};

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function icon(name) {
  return `<ha-icon icon="${escapeHtml(name)}"></ha-icon>`;
}

export function options(map, current) {
  return Object.entries(map)
    .map(([value, label]) =>
      `<option value="${escapeHtml(value)}" ${value === String(current ?? "") ? "selected" : ""}>${escapeHtml(label)}</option>`)
    .join("");
}

/** "Anna, Ben und Kim" */
export function joinNames(names) {
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} und ${names[names.length - 1]}`;
}

export function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

/* ---------------------------------------------------------------- time */
function startOfDay(date, offset = 0) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + offset);
}

export function clock(ts) {
  if (!ts) return "–";
  return new Date(ts * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
}

/** "Heute", "Gestern", "Morgen" or "Sa., 19.12." */
export function dayLabel(ts, now = new Date()) {
  const date = new Date(ts * 1000);
  const day = startOfDay(date).getTime();
  if (day === startOfDay(now).getTime()) return "Heute";
  if (day === startOfDay(now, -1).getTime()) return "Gestern";
  if (day === startOfDay(now, 1).getTime()) return "Morgen";
  return date.toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit" });
}

/** "seit 14:32 Uhr", "seit gestern, 22:10 Uhr", "seit Sa., 19.12., 08:00 Uhr" */
export function sinceText(ts, now = new Date()) {
  if (!ts) return "";
  const day = dayLabel(ts, now);
  if (day === "Heute") return `seit ${clock(ts)} Uhr`;
  return `seit ${day === "Gestern" ? "gestern" : day}, ${clock(ts)} Uhr`;
}

export function durationText(seconds) {
  const minutes = Math.max(0, Math.round(seconds / 60));
  if (minutes < 60) return minutes ? `${minutes} Min.` : "unter 1 Min.";
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return minutes % 60 ? `${hours} Std. ${minutes % 60} Min.` : `${hours} Std.`;
  return `${Math.round(hours / 24)} Tage`;
}

/* ------------------------------------------------------------ entities */
export function domainOf(entityId) {
  return String(entityId).split(".")[0];
}

export function nameOf(hass, entityId) {
  return hass?.states?.[entityId]?.attributes?.friendly_name || entityId;
}

export function stateText(hass, entityId) {
  const state = hass?.states?.[entityId];
  if (!state) return "gibt es nicht";
  if (state.state === "unavailable") return "nicht erreichbar";
  if (state.state === "unknown") return "unbekannt";
  try {
    return hass.formatEntityState?.(state) ?? state.state;
  } catch {
    return state.state;
  }
}

export function companionState(domain, state) {
  if (!state) return "";
  if (domain === "iqalarm") return ALARM[state] || state;
  return state === "unavailable" ? ALARM.unavailable : state;
}

const collator = new Intl.Collator("de", { numeric: true, sensitivity: "base" });

/** Every word has to appear in the name or the id. */
export function searchEntities(hass, { query = "", domains = null, exclude = [], filter = null, limit = 100 } = {}) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const skip = new Set(exclude);
  const hits = [];
  for (const [id, state] of Object.entries(hass?.states || {})) {
    if (skip.has(id) || (domains && !domains.includes(domainOf(id)))) continue;
    if (filter && !filter(state, id)) continue;
    const name = state.attributes?.friendly_name || id;
    const text = `${name} ${id}`.toLowerCase();
    if (words.every((word) => text.includes(word))) hits.push({ id, name });
  }
  hits.sort((a, b) => collator.compare(a.name, b.name) || collator.compare(a.id, b.id));
  return { hits: hits.slice(0, limit), total: hits.length };
}

export const DEVICE_DOMAINS = [
  "light", "switch", "fan", "media_player", "remote", "climate", "water_heater", "humidifier",
  "cover", "valve", "lock", "vacuum", "lawn_mower", "siren", "alarm_control_panel",
];

/** Devices that could be switched but belong to no group yet. */
export function unassigned(hass, groups) {
  const taken = groups.flatMap((group) => group.entities);
  return searchEntities(hass, {
    domains: DEVICE_DOMAINS,
    exclude: taken,
    limit: Infinity,
    filter: (state, id) => {
      const entry = hass.entities?.[id];
      if (entry?.hidden || entry?.entity_category) return false; // settings of a device
      const ours = ["iqhome", "iqlight", "marketplace", "hacs"].includes(entry?.platform);
      return !(ours && domainOf(id) === "switch");
    },
  }).hits;
}

/* ------------------------------------------------------------ settings */
/** "night.bed_sensors.2" → value */
export function getPath(object, path) {
  return path ? path.split(".").reduce((value, key) => value?.[key], object) : object;
}

export function setPath(object, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  getPath(object, keys.join("."))[last] = value;
}

export function removePath(object, path) {
  const keys = path.split(".");
  const index = Number(keys.pop());
  getPath(object, keys.join(".")).splice(index, 1);
}

export function newId() {
  return Array.from({ length: 10 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
}

/** "14:32:05" */
export function clockSeconds(ts) {
  if (!ts) return "–";
  return new Date(ts * 1000).toLocaleTimeString("de-DE");
}

/** "Licht, Küche und 3 weitere" */
export function shortList(names, limit = 6) {
  if (names.length <= limit + 1) return names.join(", ");
  return `${names.slice(0, limit).join(", ")} und ${names.length - limit} weitere`;
}

/** Save the settings. Asks before it replaces what another window changed in the same place. */
export async function callSave(hass, msg) {
  try {
    return await hass.callWS(msg);
  } catch (err) {
    if (err?.code !== "conflict") throw err;
    if (!window.confirm(`${err.message} Trotzdem deine Änderungen speichern?`)) {
      throw new Error("Deine Änderungen sind noch nicht gespeichert.");
    }
    return hass.callWS({ ...msg, overwrite: true });
  }
}

const focusable = "button, input, select, textarea, summary, a[href]";
const focusName = (el) => JSON.stringify([
  el.tagName, el.id, { ...el.dataset }, el.closest("[data-box]")?.dataset.box, el.getAttribute("type"),
]);

/** Who works with the keyboard must not start at the top again whenever the page is drawn anew. */
export function rememberFocus(content, el) {
  const name = focusName(el);
  const same = [...content.querySelectorAll(focusable)].filter((other) => focusName(other) === name);
  return { name, index: same.indexOf(el), label: el.getAttribute("aria-label") };
}

export function restoreFocus(content, { name, index, label }) {
  const all = [...content.querySelectorAll(focusable)];
  // A switch that was pressed means something else now, but it is still called the same.
  const el = all.filter((other) => focusName(other) === name)[index]
    || (label && all.find((other) => other.getAttribute("aria-label") === label));
  if (el) el.focus({ preventScroll: true });
}

/** Text from a file or the clipboard → settings. Throws a readable error. */
export function parseSettings(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("Das ist kein gültiger Text. Bitte die ganze Datei einfügen.");
  }
  const known = [...Object.keys(SHAPE), "partial"];
  if (!isObject(data) || !known.some((key) => key in data)) {
    throw new Error("Darin stehen keine Einstellungen von IQHome.");
  }
  for (const [key, shape] of Object.entries(SHAPE)) {
    if (key in data && !fits(data[key], shape)) {
      throw new Error(`In der Datei stimmt der Teil „${PART_NAMES[key]}“ (${key}) nicht. Es wurde nichts übernommen.`);
    }
  }
  return Object.fromEntries(known.filter((key) => key in data).map((key) => [key, data[key]]));
}

export function newPerson() {
  return {
    id: newId(), name: "", device_name: "", phones: [], macs: [], network_signs: [], here_signs: [], old_signs: [],
    wifi_entity: "", router_entity: "", location_entity: "",
  };
}

export function newCar() {
  return { id: newId(), name: "", bluetooth: [], driving: [], location_entity: "", drivers: [] };
}

const TEXTS = [""];
const SIGN = { entity_id: "", test: "", value: "", attribute: "", person: "" };
const PERSON = { ...newPerson(), phones: TEXTS, macs: TEXTS, network_signs: [SIGN], here_signs: [SIGN], old_signs: [SIGN] };
/** What belongs where. Lists show one item. */
const SHAPE = {
  persons: [PERSON], guests: [PERSON],
  cars: [{ ...newCar(), bluetooth: TEXTS, driving: [SIGN], drivers: TEXTS }],
  children: [{ id: "", name: "", signs: [SIGN] }],
  guest_signs: [SIGN], openings: TEXTS,
  groups: [{ id: "", name: "", icon: "", returns: "", note: "", entities: TEXTS, actions: {} }],
  house: { wifi_names: TEXTS, router_ids: TEXTS, doors: TEXTS, cameras: TEXTS, motion: TEXTS, robots: TEXTS },
  rules: {},
  night: { bed_sensors: TEXTS, quiet_sensors: TEXTS, quiet_backups: {}, wake_sensors: TEXTS, charging: [SIGN], awake: [SIGN] },
  compare: { away: [SIGN], night: [SIGN], vacation: [SIGN], guest: [SIGN] },
};
const PART_NAMES = {
  persons: "Personen", guests: "Bekannter Besuch", cars: "Autos", children: "Kinder", guest_signs: "Zeichen für Besuch",
  openings: "Fenster und Türen", groups: "Geräte", house: "Türen, Kameras, Melder und WLAN", rules: "Zeiten und Entfernungen",
  night: "Nacht", compare: "Vergleich",
};
const isObject = (value) => Boolean(value) && typeof value === "object" && !Array.isArray(value);

function fits(value, shape) {
  if (Array.isArray(shape)) {
    return Array.isArray(value) && value.every((item) => (shape === TEXTS ? typeof item === "string" : fits(item, shape[0])));
  }
  if (isObject(shape)) return isObject(value) && Object.entries(value).every(([key, item]) => (key in shape ? fits(item, shape[key]) : !isObject(item)));
  return typeof value !== "object";
}

function sameItem(one, other) {
  if (!isObject(one) || !isObject(other)) return one === other;
  if ("entity_id" in one) {
    return Object.keys(SIGN).every((key) => String(one[key] ?? (key === "test" ? "on" : "")) === String(other[key] ?? (key === "test" ? "on" : "")));
  }
  const name = String(other.name || "").toLowerCase();
  return (Boolean(other.id) && one.id === other.id) || (Boolean(name) && String(one.name || "").toLowerCase() === name);
}

/**
 * A file marked "partial" only adds to what is there, on every level. Same id or same name is
 * the same thing. A single value in the file replaces the old one, an empty one does not.
 */
function addTo(current, incoming) {
  if (Array.isArray(incoming)) {
    const out = [...(current || [])];
    for (const item of incoming) {
      const index = out.findIndex((other) => sameItem(other, item));
      if (index < 0) out.push(item);
      else if (isObject(item)) out[index] = { ...addTo(out[index], item), ...("id" in out[index] ? { id: out[index].id } : {}) };
    }
    return out;
  }
  if (isObject(incoming)) {
    const out = { ...current };
    for (const [key, value] of Object.entries(incoming)) out[key] = addTo(out[key], value);
    return out;
  }
  return incoming === "" ? current ?? "" : incoming;
}

/** What the page needs to draw a form, also when an imported file leaves parts out. */
export function completeSettings({ partial, ...data }, current) {
  const merged = partial ? addTo(clone(current), clone(data)) : { ...clone(current), ...clone(data) };
  if (partial) {
    // The file may know people by another id than the page does.
    const known = {};
    for (const list of ["persons", "guests"]) {
      for (const person of data[list] || []) {
        if (person.id) known[person.id] = merged[list].find((other) => sameItem(other, person)).id;
      }
    }
    merged.cars = merged.cars.map((car) => ({ ...car, drivers: [...new Set((car.drivers || []).map((id) => known[id] || id))] }));
  } else {
    for (const part of ["rules", "night", "compare", "house"]) merged[part] = { ...clone(current[part]), ...clone(data[part] || {}) };
  }
  merged.persons = merged.persons.map((person) => ({ ...newPerson(), ...person }));
  merged.guests = merged.guests.map((person) => ({ ...newPerson(), ...person }));
  merged.cars = merged.cars.map((car) => ({ ...newCar(), ...car }));
  merged.children = merged.children.map((child) => ({ id: newId(), name: "", signs: [], ...child }));
  merged.groups = merged.groups.map((group) => ({
    id: newId(), name: "", icon: "mdi:power-socket-de", entities: [], returns: "none", note: "", ...group,
    actions: { abwesend: "keep", nacht: "keep", urlaub: "keep", ...group.actions },
  }));
  return merged;
}

/**
 * Live updates that survive a restart of Home Assistant.
 *
 * After a restart the browser reconnects before IQHome is loaded. The connection's own
 * resubscribe fails once and never tries again. So subscribe anew until it works.
 */
export function liveSubscription(connection, { onState, onError, retryMs = 3000 }) {
  let stopped = false;
  let unsub = null;
  let timer = null;
  let run = 0;
  const quietly = (fn) => Promise.resolve().then(fn).catch(() => {});
  const open = async () => {
    const mine = ++run;
    let failures = 0;
    clearTimeout(timer);
    const attempt = async () => {
      try {
        const sub = await connection.subscribeMessage(
          (msg) => {
            if (!stopped && mine === run) onState(msg);
          },
          { type: "iqhome/subscribe", changes: true },
          { resubscribe: false }
        );
        if (stopped || mine !== run) quietly(sub);
        else unsub = sub;
      } catch (err) {
        if (stopped || mine !== run) return;
        failures += 1;
        if (failures === 1) onError?.(err);
        timer = setTimeout(attempt, retryMs);
      }
    };
    await attempt();
  };
  const onReady = () => {
    unsub = null; // the old subscription died with the old connection
    open();
  };
  connection.addEventListener?.("ready", onReady);
  open();
  return () => {
    stopped = true;
    clearTimeout(timer);
    connection.removeEventListener?.("ready", onReady);
    if (unsub) quietly(unsub);
  };
}
