/* IQHome 0.2.2 · helpers without a page, all testable with Node */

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

/** "2026-01-14" → "14.01.2026" */
export function dateText(iso) {
  const [year, month, day] = String(iso || "").split("-");
  return day ? `${day}.${month}.${year}` : "";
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

/** Text from a file or the clipboard → settings. Throws a readable error. */
export function parseSettings(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("Das ist kein gültiger Text. Bitte die ganze Datei einfügen.");
  }
  const known = [
    "persons", "guests", "cars", "house", "children", "guest_signs", "openings", "rules", "night", "compare", "groups",
    "partial",
  ];
  if (!data || typeof data !== "object" || Array.isArray(data) || !known.some((key) => key in data)) {
    throw new Error("Darin stehen keine Einstellungen von IQHome.");
  }
  return Object.fromEntries(known.filter((key) => key in data).map((key) => [key, data[key]]));
}

export function newPerson() {
  return {
    id: newId(), name: "", phones: [], macs: [], network_signs: [], here_signs: [], old_signs: [],
    wifi_entity: "", router_entity: "", location_entity: "",
  };
}

export function newCar() {
  return { id: newId(), name: "", bluetooth: [], driving: [], location_entity: "", drivers: [] };
}

/** A file marked "partial" only adds to what is there: same id or same name is the same thing. */
function addTo(current, incoming) {
  const out = clone(current);
  for (const item of incoming) {
    const name = String(item.name || "").toLowerCase();
    const index = out.findIndex((other) => other.id === item.id || (name && other.name.toLowerCase() === name));
    if (index < 0) out.push(item);
    else out[index] = { ...out[index], ...item, id: out[index].id };
  }
  return out;
}

/** What the page needs to draw a form, also when an imported file leaves parts out. */
export function completeSettings({ partial, ...data }, current) {
  const merged = { ...clone(current), ...clone(data) };
  for (const part of ["rules", "night", "compare", "house"]) {
    merged[part] = { ...clone(current[part]), ...(data[part] || {}) };
  }
  for (const list of ["persons", "guests", "cars", "children", "guest_signs", "openings", "groups"]) {
    if (!Array.isArray(merged[list])) merged[list] = [];
    else if (partial && ["persons", "guests", "cars", "children", "groups"].includes(list) && data[list]) {
      merged[list] = addTo(current[list], clone(data[list]));
    }
  }
  if (partial) {
    // The file may know people by another id than the page does.
    const known = {};
    for (const list of ["persons", "guests"]) {
      for (const { id, name } of data[list] || []) {
        known[id] = merged[list].find((other) => other.id === id || (name && other.name.toLowerCase() === name.toLowerCase()))?.id;
      }
    }
    merged.cars = merged.cars.map((car) => ({ ...car, drivers: (car.drivers || []).map((id) => known[id] || id) }));
    for (const [key, values] of Object.entries(data.house || {})) {
      merged.house[key] = [...new Set([...current.house[key], ...values])];
    }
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
          { type: "iqhome/subscribe" },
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
