import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import { groupMeta } from "../../custom_components/iqhome/frontend/iqhome-devices.js";
import { TOPICS, entriesHtml, recordHtml, renderCompare, scoreText, verdictOf } from "../../custom_components/iqhome/frontend/iqhome-history.js";
import { bindStart, companionHtml, guestText, realHtml, renderStart, stepsHtml, withoutSigns } from "../../custom_components/iqhome/frontend/iqhome-start.js";

import { bindRules, refreshRules, renderRules, versionsHtml } from "../../custom_components/iqhome/frontend/iqhome-rules.js";
import { newCar, newPerson } from "../../custom_components/iqhome/frontend/iqhome-utils.js";

const FOLDER = new URL("../../custom_components/iqhome/", import.meta.url);
const NOW = new Date(2026, 0, 10, 20, 0);
const ts = NOW.getTime() / 1000;
const name = (id) => ({ "light.a": "Decke <1>" })[id] || id;

const anna = {
  id: "anna", name: "Anna", device: "Klapphandy", state: "da", place: "im_haus", since: ts, why: "im WLAN", odd: "", fixed: false,
  evidence: [{ kind: "wifi", text: "euer Router", good: true }], phones: [{ name: "Annas Handy", missing: [] }], trackers: 0,
};
const gast = { ...anna, id: "gast", name: "Gast", device: "", state: "weg", place: "unterwegs", why: "nicht mehr im WLAN", phones: [], trackers: 1 };

function state(extra = {}) {
  return {
    version: "1.2.3", ready: true, revision: 0, old_states: { house: "zu_hause" },
    house: { state: "zu_hause", since: ts, why: "", walk_since: null },
    persons: [anna], guests: [gast],
    children: [], companions: [], last_change: null,
    guest: { on: false, manual: false, signal: false, since: null, why: "", until: null },
    comparison: { since: ts, topics: [{ key: "house", same_percent: 99.5 }], records: [] },
    found: { phones: [{ id: "p1", name: "Annas Handy" }], network: [], bluetooth: [], wifi_questions: [], routers: 1 },
    config: {
      persons: [{ ...newPerson(), id: "anna", name: "Anna", phones: ["p1"] }], guests: [], cars: [], children: [],
      house: { wifi_names: ["Heim"], router_ids: [], doors: [], cameras: [], motion: [], robots: [] },
      guest_signs: [], openings: [], groups: [],
      night: { bed_sensors: [], quiet_sensors: [], wake_sensors: [], charging: [], awake: [] },
      rules: { vacation_time: "22:00", vacation_km: 70 }, compare: { away: [{ entity_id: "a.b" }], night: [], vacation: [], guest: [] },
    },
    ...extra,
  };
}
const panel = (extra) => ({ _state: state(extra), _hass: { states: {} }, _open: new Set(), _queries: {} });

test("the version only stands in the manifest", () => {
  for (const file of readdirSync(new URL("frontend/", FOLDER)).filter((item) => item.endsWith(".js"))) {
    const text = readFileSync(new URL(`frontend/${file}`, FOLDER), "utf8");
    assert.doesNotMatch(text, /\d+\.\d+\.\d+(?!\d*[.\d]*px)/, file);
    for (const [, used] of text.matchAll(/from "(.*?)"/g)) assert.match(used, /^\.\/iqhome-[a-z]+\.js$/, file);
  }
});

test("both languages have the same texts", () => {
  const read = (file) => JSON.parse(readFileSync(new URL(file, FOLDER), "utf8"));
  const keys = (data, path = "") => Object.entries(data).flatMap(([key, value]) =>
    (typeof value === "object" ? keys(value, `${path}.${key}`) : [`${path}.${key}`]));
  const [de, en, strings] = ["translations/de.json", "translations/en.json", "strings.json"].map(read);
  assert.deepEqual(strings, en);
  assert.deepEqual(keys(de).sort(), keys(en).sort());
  assert.match(en.services.good_night.description, /Nothing is switched/);
  assert.match(de.services.good_night.description, /Es wird nichts geschaltet/);
  const { version } = read("manifest.json");
  assert.match(version, /^\d+\.\d+\.\d+$/);
});

test("start separates the comparison from manual commands", () => {
  const day = renderStart(panel());
  assert.match(day, /Hauszustand nur zum Vergleich · IQHome schaltet nicht automatisch/);
  assert.match(day, /data-button="good_night"/);
  assert.doesNotMatch(day, /Erste Schritte|class="notice/);
  const night = renderStart(panel({ house: { state: "nacht", since: ts, why: "Knopf", walk_since: ts }, old_states: { house: "zu_hause" } }));
  assert.match(night, /data-button="good_morning"/);
  assert.match(night, /Kurzer Gang in der Nacht seit 20:00 Uhr/);
  assert.match(night, /Bisherige Automatik: Zu Hause, also anders/);
  const away = renderStart(panel({ house: { state: "abwesend", since: ts, why: "", walk_since: null } }));
  assert.doesNotMatch(away, /data-button/);
});

test("vacation starts by itself and can only be ended", () => {
  const day = renderStart(panel());
  assert.match(day, /Beginnt von allein, wenn um 22:00 Uhr alle über 70 km weg sind/);
  assert.doesNotMatch(day, /end-vacation|Eintragen|Rückkehr/);
  const running = renderStart(panel({ house: { state: "urlaub", since: ts, why: "", walk_since: null } }));
  assert.match(running, /Urlaub läuft[\s\S]*Endet, wenn der Erste heimkommt[\s\S]*id="end-vacation"/);
});

test("start leads through the first steps", () => {
  const empty = panel();
  empty._state.config.persons = [];
  assert.match(renderStart(empty), /Erste Schritte/);
  const blind = panel({ persons: [{ ...anna, phones: [] }] });
  assert.match(renderStart(blind), /Anna: Es ist noch kein Handy gewählt/);
  assert.equal(withoutSigns({ phones: [], trackers: 1 }, newPerson()), false);
  const off = panel({ persons: [{ ...anna, phones: [{ name: "Annas Handy", missing: ["WLAN-BSSID"] }] }] });
  assert.match(renderStart(off), /in der App noch aus[\s\S]*Annas Handy<\/strong> \(Anna\): WLAN-BSSID/);
  blind._state.ready = false; // nobody knows yet, Home Assistant is still starting
  assert.doesNotMatch(renderStart(blind), /noch kein Handy gewählt/);
  const learning = panel();
  learning._state.config.house.wifi_names = [];
  assert.match(renderStart(learning), /kennt euer WLAN noch nicht/);
});

test("a new WLAN is a question with two answers", () => {
  const asked = panel({ found: { ...state().found, wifi_questions: ["Neu", "<b>Böse</b>"] } });
  asked._state.config.house.wifi_names = [];
  const html = renderStart(asked);
  assert.match(html, /Ist „Neu“ euer WLAN\?[\s\S]*data-wifi="0" data-ours="true">Ja, unseres[\s\S]*data-wifi="0" data-ours="false">Nein/);
  assert.match(html, /&lt;b&gt;Böse/);
  assert.doesNotMatch(html, /<b>|kennt euer WLAN noch nicht/);
  const sent = [];
  asked._press = (message) => sent.push(message);
  const buttons = [["0", "true"], ["1", "false"]].map(([wifi, ours]) => ({ dataset: { wifi, ours }, addEventListener: (_, run) => run() }));
  bindStart(asked, { querySelectorAll: (what) => (what === "[data-wifi]" ? buttons : []), querySelector: () => null });
  assert.deepEqual(sent, [
    { button: "wifi", name: "Neu", on: true },
    { button: "wifi", name: "<b>Böse</b>", on: false },
  ]);
});

test("a person shows the place and, when opened, every sign", () => {
  const garden = panel({ persons: [{ ...anna, place: "am_haus", why: "ohne WLAN, aber nur 40 m vom Haus" }] });
  assert.match(renderStart(garden), /ohne WLAN, aber nur 40 m[\s\S]*badge good">draußen am Haus/);
  assert.doesNotMatch(renderStart(garden), /euer Router|Stimmt nicht/);
  garden._open.add("who-anna");
  assert.match(renderStart(garden), /sign-chip good[\s\S]*euer Router[\s\S]*data-correct="anna" data-on="false"[\s\S]*Stimmt nicht, Anna ist weg/);
});

test("every person shows the phone, also visitors who are away", () => {
  const html = renderStart(panel({ guests: [{ ...gast, device: "Tante <1>" }, { ...gast, id: "g2", name: "Opa" }] }));
  assert.match(html, /<strong>Anna<\/strong><span class="who-device">.*?Klapphandy<\/span>/);
  assert.match(html, /Bekannt, aber nicht da: Gast \(Tante &lt;1&gt;\) und Opa</);
  assert.doesNotMatch(renderStart(panel({ persons: [{ ...anna, device: "" }] })), /who-device/);
  const there = renderStart(panel({ guests: [{ ...gast, state: "da", place: "im_haus", device: "Altes" }] }));
  assert.match(there, /class="known"[\s\S]*<strong>Gast<\/strong><span class="who-device">.*?Altes/);
});

test("guests: only the switch reacts, and it asks when everybody is away", () => {
  const day = renderStart(panel());
  assert.match(day, /<button class="switch" role="switch" aria-checked="false"[^>]*data-guest="on"/);
  assert.match(day, /Bekannt, aber nicht da: Gast/);
  const away = panel({ house: { state: "abwesend", since: ts, why: "" } });
  assert.match(renderStart(away), /data-guest="ask"/);
  away._askGuest = true;
  assert.match(renderStart(away), /Ihr seid gerade alle weg[\s\S]*Ja, Besuch kommt/);
  const on = state({ guest: { on: true, manual: true, since: ts, why: "von Hand eingeschaltet (Anna)", until: ts + 50400 } });
  assert.match(guestText(on), /von Hand eingeschaltet \(Anna\), seit /);
  assert.match(renderStart({ ...panel(), _state: on }), /Endet von selbst: [^<]*10:00 Uhr/);
  assert.match(guestText(state({ guest: { on: false, manual: true } })), /Zählt erst, wenn jemand ins Haus kommt/);
});

test("names are escaped", () => {
  const html = renderStart(panel({ persons: [{ ...anna, name: "<b>", device: "<b>", why: "<i>", odd: "<i>" }], guests: [{ ...gast, name: "<b>" }] }));
  assert.doesNotMatch(html, /<b>|<i>/);
  assert.match(stepsHtml({ steps: [{ group: "Licht", text: "Aus", entities: ["light.a"], missing: ["light.b"] }] }, name), /Decke &lt;1&gt;[\s\S]*nicht erreichbar: light\.b/);
  assert.equal(stepsHtml({}, name), "");
});

test("tiles open the page, or GitHub when it is not installed", () => {
  const tile = { domain: "iqalarm", name: "IQAlarm", icon: "mdi:x", installed: true, loaded: true, version: "2.0", new_version: "v2.1", state: "disarmed", path: "/iqalarm", url: "https://x" };
  assert.match(companionHtml(tile), /data-path="\/iqalarm"[\s\S]*Version 2\.0 · Unscharf[\s\S]*Update v2\.1/);
  const missing = companionHtml({ ...tile, installed: false, path: "" });
  assert.match(missing, /href="https:\/\/x"[\s\S]*nicht installiert/);

  const liveLight = companionHtml({
    domain: "iqlight", name: "IQLight", icon: "mdi:lightbulb-group", installed: true, loaded: true,
    version: "0.49", new_version: "", state: "Natürliches Licht", path: "/iqlight", url: "https://x",
    live: {
      enabled: true, can_activate: true, active_profile_id: "normal", active_profile_name: "Natürliches Licht",
      lights_on: 2, lit_rooms: [{ id: "k", name: "Küche", source: "switch", motion: false, off_at: null }],
      base_rooms: ["Flur"], profiles: [{ id: "normal", name: "Natürliches Licht", icon: "mdi:sun", color: "#3b82f6" }],
    },
  });
  assert.match(liveLight, /Küche · <span>Schalter<\/span>/);
  assert.match(liveLight, /Grundlicht: Flur/);
  assert.match(liveLight, /data-iqlight-profile="normal"/);
  assert.match(liveLight, /Diese Tasten schalten IQLight direkt/);

  const liveAlarm = companionHtml({
    ...tile,
    live: {
      active: true, profile_id: "armed_night", profile_name: "Nacht", level: 1, stage_name: "Sicher",
      pin_required: true, warnings: 1, profiles: [{ id: "armed_night", name: "Nacht", icon: "mdi:weather-night" }],
    },
  });
  assert.match(liveAlarm, /Scharf: Nacht · Sicher \(LVL 1\)/);
  assert.match(liveAlarm, /1 Fensterhinweis/);
  assert.match(liveAlarm, /data-iqalarm-profile="armed_night"/);
});

test("a group tells in one line what happens", () => {
  const actions = { abwesend: "off", nacht: "off", urlaub: "off" };
  assert.equal(groupMeta({ entities: ["a"], actions }), "1 Gerät · Aus");
  assert.equal(groupMeta({ entities: [], actions: { ...actions, nacht: "keep" } }), "noch keine Geräte · Haus verlassen: Aus · Nacht: Nicht ändern · Urlaub: Aus");
});

const RECORD = { id: 7, key: "house", to: "abwesend", other: "zu_hause", start: ts, iq: ts, old: ts + 745, end: ts + 745, why: "Anna ist weg", devices: [] };

test("comparison tells who noticed first", () => {
  assert.deepEqual(verdictOf(RECORD), { kind: "faster", text: "IQHome 12 Min. früher" });
  assert.deepEqual(verdictOf({ ...RECORD, old: ts - 40 }), { kind: "slower", text: "IQHome 40 Sek. später" });
  assert.equal(verdictOf({ ...RECORD, old: ts + 5 }).kind, "same");
  assert.equal(verdictOf({ ...RECORD, iq: null, end: ts + 12600 }).text, "Nur die bisherige Automatik, 3 Std. 30 Min. lang");
  assert.equal(verdictOf({ ...RECORD, old: null, end: null }).text, "Nur IQHome, läuft noch");
  assert.equal(scoreText([RECORD, RECORD, { ...RECORD, iq: null }]), "2 gemeinsame Wechsel, IQHome 2-mal früher. 1-mal waren sich beide nicht einig");
  assert.equal(scoreText([RECORD]), "1 gemeinsamer Wechsel, IQHome 1-mal früher");
});

test("comparison has a tile for every topic and filters by it", () => {
  const comparison = {
    since: ts, topics: [{ key: "house", same_percent: 99.5 }, { key: "person:anna", same_percent: null }],
    records: [RECORD, { ...RECORD, id: 8, key: "person:anna", to: "weg" }],
  };
  const view = panel({ comparison });
  assert.match(renderCompare(view), /99,5 %[\s\S]*noch offen[\s\S]*Haus: Abwesend[\s\S]*Anna: weg/);
  view._topic = "person:anna";
  assert.doesNotMatch(renderCompare(view), /Haus: Abwesend/);
  assert.match(renderCompare(panel({ comparison: { since: null, topics: [], records: [] } })), /Noch nichts zu vergleichen/);
});

const DEVICES = [{ group: "Licht", group_id: "l", action: "off", back: false, items: [
  { id: "light.a", ts: ts + 60, by: "Alles aus" }, { id: "light.b", ts: null, by: "" },
] }];

test("what really happened is part of a change", () => {
  assert.match(realHtml(DEVICES, name), /Licht:<\/strong>\s*1 von 2 um 20:01 Uhr[\s\S]*durch Alles aus[\s\S]*nicht geschaltet: light\.b/);
  assert.equal(realHtml([], name), "");
  const record = { ...RECORD, devices: DEVICES };
  assert.doesNotMatch(recordHtml(record, state(), name), /nicht geschaltet/);
  assert.match(recordHtml(record, state(), name, true), /nicht geschaltet/);
});

test("the journal has days, reasons, trails and a filter for every topic", () => {
  const entries = [
    { id: 4, ts, kind: "house", text: "Haus: Nacht", why: "Knopf", real: DEVICES, steps: [{ group: "Licht", text: "Ausschalten", entities: ["light.a"], missing: [] }] },
    { id: 3, ts, kind: "person", text: "Anna ist weg", why: "", trail: [{ ts, text: "Anna: WLAN weg" }] },
    { id: 2, ts, kind: "real", text: "Licht aus (1)", why: "Alles aus", groups: [{ group: "Licht", on: [], off: ["light.a"], words: ["an", "aus"] }] },
    { id: 1, ts: ts - 86400, kind: "check", text: "Kontrolle", steps: [{ group: "Licht", text: "Noch an", entities: ["light.a"], missing: [] }] },
  ];
  const html = entriesHtml(entries, name, NOW);
  assert.match(html, /Heute[\s\S]*Das hätte IQHome getan:[\s\S]*Das ist wirklich passiert:[\s\S]*Anna: WLAN weg[\s\S]*Geschaltet durch Alles aus[\s\S]*Licht aus: Decke &lt;1&gt;[\s\S]*Gestern[\s\S]*Noch offen:/);
  const journal = readFileSync(new URL("journal.py", FOLDER), "utf8").match(/TOPICS = \{([\s\S]*?)\n\}/)[1];
  const topics = [...journal.matchAll(/^ {4}"(\w+)":/gm)].map((hit) => hit[1]).sort();
  assert.deepEqual(Object.keys(TOPICS).sort(), topics);
});

test("every box of the rules can be drawn", () => {
  const view = panel();
  view._draft = structuredClone(view._state.config);
  view._draft.guests = [{ ...newPerson(), id: "gast", name: "Gast", macs: ["aa:bb:cc:00:11:22"] }];
  view._draft.cars = [{ ...newCar(), id: "rot", name: "Rotes Auto", drivers: ["anna"] }];
  view._draft.children = [{ id: "kim", name: "Kim", signs: [{ entity_id: "switch.kim", test: "contains", value: "x" }] }];
  view._draft.rules = { ...view._draft.rules, yard_m: 100, away_distance_m: 500, guest_ends: "10:00" };
  for (const key of ["persons", "guests", "cars", "house", "wifi", "distance", "night", "children", "guest", "vacation", "openings", "compare", "backup", ...["app", "wifi", "position", "car", "here"].flatMap((sign) => [`sign-anna-${sign}`, `sign-gast-${sign}`]), "more-anna", "more-gast"]) view._open.add(key);
  const html = renderRules(view);
  assert.doesNotMatch(html, /undefined|NaN|\[object/);
  assert.match(html, /Annas Handy<small>liefert WLAN, Standort und Auto-Bluetooth/);
  assert.match(html, /aa:bb:cc:00:11:22, vom Router noch nicht gemeldet/);
  assert.match(html, /data-path="persons\.0\.device_name" value="" placeholder="Klapphandy"/);
  assert.match(html, /data-member="cars\.0\.drivers" value="anna" checked/);
  assert.match(html, /Euer WLAN<\/strong><span class="meta">Heim</);
  assert.match(html, /bisher 1 Kennung\./);
  assert.match(html, /data-picker="guests\.0\.old_signs"/);
});

/** The signs in the box of one person: what is used, and what is only offered. */
function signsOf(view, id) {
  const html = renderRules(view);
  const rows = [...html.matchAll(new RegExp(`data-box="sign-${id}-(\\w+)"[\\s\\S]*?<strong>(.*?)</strong>[\\s\\S]*?</summary>`, "g"))];
  return {
    html,
    used: Object.fromEntries(rows.map(([all, sign, value]) => [sign, [value, all.match(/class="badge[^>]*>(.*?)</)?.[1] || ""]])),
    offered: [...html.matchAll(new RegExp(`data-show="sign-${id}-(\\w+)"`, "g"))].map((hit) => hit[1]),
  };
}

function rulesPanel({ person = {}, seen = {}, guest = {}, seenGuest = {} } = {}) {
  const view = panel({ persons: [{ ...anna, ...seen }], guests: [{ ...gast, ...seenGuest }] });
  const { config } = view._state;
  Object.assign(config.persons[0], person);
  config.guests = [{ ...newPerson(), id: "gast", name: "Gast", network_signs: [{ entity_id: "binary_sensor.ping", test: "on" }], ...guest }];
  config.cars = [{ ...newCar(), id: "rot", name: "Rotes Auto", drivers: ["anna"] }];
  view._draft = structuredClone(config);
  view._hass.states["binary_sensor.ping"] = { state: "off", attributes: { friendly_name: "Ping <1>" } };
  view._open = new Set(["persons", "guests"]);
  view._render = () => {};
  view._changed = (redraw) => { view._redraw = redraw; };
  return view;
}

test("a person shows what is used and what it says, the rest is only offered", () => {
  const lan = (good) => [{ kind: "lan", text: "…", good }];
  const view = rulesPanel({ seenGuest: { evidence: lan(null) } });
  const home = signsOf(view, "anna");
  assert.deepEqual(home.used, { app: ["Annas Handy", "meldet sich"], car: ["Rotes Auto", ""] });
  assert.deepEqual(home.offered, ["wifi", "position", "here"]);
  const visit = signsOf(view, "gast");
  assert.deepEqual(visit.used, { wifi: ["Ping &lt;1&gt;", "nicht im WLAN"] });
  assert.deepEqual(visit.offered, ["app", "position", "car", "here"]);
  assert.deepEqual(signsOf(rulesPanel({ seenGuest: { evidence: lan(true) } }), "gast").used.wifi[1], "im WLAN");
  assert.deepEqual(signsOf(rulesPanel({ seen: { evidence: [] } }), "anna").used.app[1], "meldet nichts");
  const off = rulesPanel({ seen: { phones: [{ name: "Annas Handy", missing: ["Standort"] }] } });
  assert.match(signsOf(off, "anna").html, /in der App noch aus: Standort/);
});

test("a single sensor is no phone with the app, and nothing of it gets lost", () => {
  const view = rulesPanel({
    person: { phones: [], wifi_entity: "sensor.wlan", location_entity: "sensor.weit", here_signs: [{ entity_id: "sensor.tuer", test: "on" }] },
    seen: { evidence: [{ kind: "wifi", text: "euer Router", good: true }, { kind: "position", text: "40 m (auf 50 m genau)", good: true }, { kind: "here", text: "Tür", good: true }] },
  });
  const { used, offered } = signsOf(view, "anna");
  assert.deepEqual(used, {
    wifi: ["sensor.wlan", "euer Router"], position: ["sensor.weit", "40 m"], car: ["Rotes Auto", ""], here: ["sensor.tuer", "gerade erkannt"],
  });
  assert.deepEqual(offered, ["app"]);
  // With the app both signs come from there. The page does not claim that they are these sensors.
  const both = signsOf(rulesPanel({ person: { wifi_entity: "sensor.wlan", location_entity: "sensor.weit" } }), "anna").used;
  assert.deepEqual([both.wifi[1], both.position[1]], ["meldet nichts", ""]);
});

test("a new person is asked for a sign", () => {
  const view = rulesPanel();
  view._draft.guests.push({ ...newPerson(), id: "neu" });
  const { html, used, offered } = signsOf(view, "neu");
  assert.deepEqual([used, offered], [{}, ["wifi", "app", "position", "car", "here"]]);
  assert.match(html, /Woran soll IQHome diese Person erkennen\?/);
});

test("a sign is added with its button, and a car from the person", () => {
  const view = rulesPanel();
  const press = (dataset, extra = {}) => ({ dataset, ...extra, addEventListener: (_, run) => run() });
  const bind = (what, el) => bindRules(view, { querySelector: () => null, querySelectorAll: (query) => (query === what ? [el] : []) });
  bind("[data-show]", press({ show: "sign-gast-car" }));
  assert.deepEqual(signsOf(view, "gast").used.car, ["noch nichts gewählt", ""]);
  bind("[data-drives]", press({ drives: "0" }, { value: "gast", checked: true }));
  assert.deepEqual(view._draft.cars[0].drivers, ["anna", "gast"]);
  assert.equal(view._redraw, true);
  bind("[data-drives]", press({ drives: "0" }, { value: "anna", checked: false }));
  assert.deepEqual(view._draft.cars[0].drivers, ["gast"]);
});

test("what a sign says follows the house while the settings are open", () => {
  const view = rulesPanel();
  const el = { dataset: { live: "wifi", kind: "guests", id: "gast" }, outerHTML: "" };
  view.shadowRoot = { querySelectorAll: () => [el] };
  for (const [good, text] of [[true, "im WLAN"], [null, "nicht im WLAN"]]) {
    view._state.guests[0].evidence = [{ kind: "lan", text: "", good }];
    refreshRules(view);
    assert.match(el.outerHTML, new RegExp(`data-live="wifi" data-kind="guests" data-id="gast"><span class="badge [a-z]*">${text}<`));
  }
  el.dataset = { live: "all", kind: "persons", id: "gelöscht" };
  refreshRules(view);
  assert.doesNotMatch(el.outerHTML, /badge/);
});

test("earlier settings can be chosen by their time", () => {
  assert.match(versionsHtml(null), /id="versions-show"/);
  assert.match(versionsHtml([]), /Noch keine/);
  const html = versionsHtml([{ saved_at: ts, config: {} }, { saved_at: ts - 90000, config: {} }]);
  assert.match(html, /data-version="0".*10\.01\., 20:00:00 Uhr.*data-version="1".*09\.01\., 19:00:00 Uhr/s);
});
