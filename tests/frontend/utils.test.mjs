import assert from "node:assert/strict";
import test from "node:test";
import {
  companionState, completeSettings, dayLabel, durationText, getPath, liveSubscription, rememberFocus, restoreFocus,
  joinNames, newPerson, parseSettings, removePath, searchEntities, setPath, shortList, sinceText, unassigned,
} from "../../custom_components/iqhome/frontend/iqhome-utils.js";

const NOW = new Date(2026, 0, 10, 20, 0);
const at = (day, hour, minute = 0) => new Date(2026, 0, day, hour, minute).getTime() / 1000;
const hass = {
  states: {
    "light.decke": { state: "on", attributes: { friendly_name: "Decke Wohnzimmer" } },
    "light.flur": { state: "off", attributes: { friendly_name: "Flur" } },
    "switch.kindersicherung": { state: "on", attributes: { friendly_name: "Kindersicherung" } },
    "switch.modus": { state: "on", attributes: { friendly_name: "IQLight" } },
    "sensor.wlan": { state: "Heimnetz", attributes: {} },
    "sensor.weg": { state: "<not connected>", attributes: {} },
    "sensor.aus": { state: "unavailable", attributes: {} },
    "sensor.leer": { state: "02:00:00:00:00:00", attributes: {} },
  },
  entities: {
    "switch.kindersicherung": { entity_category: "config" },
    "switch.modus": { platform: "iqlight" },
  },
};

test("times are easy to read", () => {
  assert.equal(dayLabel(at(10, 1), NOW), "Heute");
  assert.equal(dayLabel(at(9, 23, 59), NOW), "Gestern");
  assert.equal(dayLabel(at(11, 10), NOW), "Morgen");
  assert.match(dayLabel(at(3, 12), NOW), /03\.01\./);
  assert.equal(sinceText(at(10, 14, 32), NOW), "seit 14:32 Uhr");
  assert.equal(sinceText(at(9, 22, 10), NOW), "seit gestern, 22:10 Uhr");
  assert.equal(sinceText(null), "");
  assert.equal(durationText(290), "5 Min.");
  assert.equal(durationText(20), "unter 1 Min.");
  assert.equal(durationText(3900), "1 Std. 5 Min.");
  assert.equal(durationText(3 * 86400), "3 Tage");
});

test("search needs every word and respects domains and limits", () => {
  assert.deepEqual(searchEntities(hass, { query: "wohn DECKE" }).hits.map((hit) => hit.id), ["light.decke"]);
  assert.equal(searchEntities(hass, { domains: ["light"], exclude: ["light.flur"] }).total, 1);
  const limited = searchEntities(hass, { limit: 2 });
  assert.equal(limited.hits.length, 2);
  assert.equal(limited.total, 8);
});

test("unassigned devices leave out settings and what is already in a group", () => {
  const left = unassigned(hass, [{ entities: ["light.decke"] }]).map((hit) => hit.id);
  assert.deepEqual(left, ["light.flur"]);
});

test("lists of names stay short", () => {
  assert.equal(joinNames(["Anna", "Ben", "Kim"]), "Anna, Ben und Kim");
  assert.equal(shortList(["a", "b", "c"], 2), "a, b, c");
  assert.equal(shortList(["a", "b", "c", "d"], 2), "a, b und 2 weitere");
});

test("paths read, write and remove", () => {
  const data = { night: { bed: ["a", "b", "c"] }, list: [{ x: 1 }], top: 1 };
  assert.equal(getPath(data, "night.bed.1"), "b");
  assert.equal(getPath(data, "nichts.da"), undefined);
  setPath(data, "list.0.x", 2);
  setPath(data, "top", 3);
  removePath(data, "night.bed.1");
  removePath(data, "list.0");
  assert.deepEqual(data, { night: { bed: ["a", "c"] }, list: [], top: 3 });
});

const CURRENT = {
  persons: [], guests: [], cars: [], children: [], guest_signs: [], openings: [], groups: [],
  house: { wifi_names: [], router_ids: [], doors: [], cameras: [], motion: [], robots: [] },
  rules: { away_minutes: 2, night_from: "21:00" },
  night: { bed_sensors: [], quiet_sensors: [], wake_sensors: [], charging: [], awake: [] },
  compare: { away: [], night: [], vacation: [], guest: [] },
};

test("settings from a file are checked and completed", () => {
  assert.throws(() => parseSettings("{ kaputt"), /kein gültiger Text/);
  assert.throws(() => parseSettings('{"a": 1}'), /keine Einstellungen/);
  assert.throws(() => parseSettings("[1]"), /keine Einstellungen/);
  const data = parseSettings('{"persons":[{"name":"Anna"}],"rules":{"away_minutes":5},"groups":[{"name":"Licht"}],"fremd":1}');
  assert.ok(!("fremd" in data));
  const full = completeSettings(data, CURRENT);
  assert.deepEqual(full.rules, { away_minutes: 5, night_from: "21:00" });
  assert.deepEqual(full.night, CURRENT.night);
  assert.equal(full.persons[0].name, "Anna");
  assert.deepEqual(full.persons[0].phones, []);
  assert.equal(full.groups[0].actions.nacht, "keep");
  assert.deepEqual(CURRENT.persons, []);
});

test("a partial file adds to the settings and keeps what is there", () => {
  const current = structuredClone(CURRENT);
  current.persons = [{ ...newPerson(), id: "x1", name: "Anna", phones: ["p1"] }];
  current.house.doors = ["binary_sensor.haustuer"];
  current.guest_signs = [{ entity_id: "binary_sensor.ping" }];
  const text = JSON.stringify({
    partial: true,
    persons: [{ id: "anna", name: "anna", old_signs: [{ entity_id: "input_boolean.anna" }] }],
    guests: [{ name: "Gast" }],
    cars: [{ name: "Rotes Auto", drivers: ["anna"] }],
    house: { doors: ["binary_sensor.haustuer", "binary_sensor.garage"] },
    guest_signs: [],
  });
  const full = completeSettings(parseSettings(text), current);
  assert.equal(full.persons.length, 1);
  assert.deepEqual([full.persons[0].id, full.persons[0].phones, full.persons[0].old_signs.length], ["x1", ["p1"], 1]);
  assert.equal(full.guests[0].name, "Gast");
  assert.deepEqual(full.cars[0].drivers, ["x1"]);
  assert.deepEqual(full.house.doors, ["binary_sensor.haustuer", "binary_sensor.garage"]);
  assert.deepEqual(full.house.robots, []);
  assert.deepEqual(full.guest_signs, current.guest_signs);
  assert.ok(!("partial" in full));
});

test("a partial file only adds, on every level", () => {
  const current = structuredClone(CURRENT);
  current.openings = ["binary_sensor.kueche"];
  current.night.bed_sensors = ["binary_sensor.bett"];
  current.groups = [{ id: "g1", name: "Licht", entities: ["light.a"], actions: { nacht: "off" }, note: "wichtig" }];
  current.persons = [{ ...newPerson(), id: "x1", name: "Anna", phones: ["p1"], old_signs: [{ entity_id: "input_boolean.a", test: "on", value: "" }] }];
  const file = {
    partial: true,
    openings: ["binary_sensor.bad"],
    night: { bed_sensors: ["binary_sensor.bett", "binary_sensor.bett2"] },
    groups: [{ name: "licht", entities: ["light.b"], actions: { abwesend: "off" }, note: "" }],
    persons: [{ name: "Anna", phones: ["p2"], old_signs: [{ entity_id: "input_boolean.a" }, { entity_id: "input_boolean.b" }] }],
    rules: { away_minutes: 5 },
  };
  const full = completeSettings(parseSettings(JSON.stringify(file)), current);
  assert.deepEqual(full.openings, ["binary_sensor.kueche", "binary_sensor.bad"]);
  assert.deepEqual(full.night.bed_sensors, ["binary_sensor.bett", "binary_sensor.bett2"]);
  assert.deepEqual(full.groups[0].entities, ["light.a", "light.b"]);
  assert.deepEqual([full.groups[0].id, full.groups[0].note], ["g1", "wichtig"]);
  assert.deepEqual(full.groups[0].actions, { abwesend: "off", nacht: "off", urlaub: "keep" });
  assert.deepEqual(full.persons[0].phones, ["p1", "p2"]);
  assert.deepEqual(full.persons[0].old_signs.map((sign) => sign.entity_id), ["input_boolean.a", "input_boolean.b"]);
  assert.deepEqual(full.rules, { away_minutes: 5, night_from: "21:00" });
  assert.deepEqual(completeSettings(parseSettings(JSON.stringify(file)), full), full); // twice changes nothing
});

test("a file with the wrong things in it is refused with a readable reason", () => {
  for (const [data, part] of [
    [{ persons: "Anna" }, "Personen"],
    [{ persons: ["Anna"] }, "Personen"],
    [{ persons: [{ name: "Anna", phones: "p1" }] }, "Personen"],
    [{ guest_signs: ["binary_sensor.x"] }, "Zeichen für Besuch"],
    [{ house: { doors: "binary_sensor.x" } }, "Türen, Kameras, Melder und WLAN"],
    [{ rules: [] }, "Zeiten und Entfernungen"],
    [{ groups: [{ name: "Licht", actions: "off" }] }, "Geräte"],
    [{ openings: [null] }, "Fenster und Türen"],
    [{ openings: ["binary_sensor.bad", 7] }, "Fenster und Türen"],
    [{ persons: [{ name: "Anna", phones: [["p1"]] }] }, "Personen"],
  ]) {
    assert.throws(() => parseSettings(JSON.stringify(data)), new RegExp(`Teil „${part}“`), JSON.stringify(data));
  }
});

test("the cursor stays on the same button when the page is drawn anew", () => {
  const button = (dataset, label = null) => ({
    tagName: "BUTTON", id: "", dataset, closest: () => null, focused: 0,
    getAttribute: (name) => (name === "aria-label" ? label : null), focus() { this.focused += 1; },
  });
  const page = (...all) => ({ querySelectorAll: () => all });
  const [first, second] = [button({ who: "anna" }), button({ who: "ben" })];
  const place = rememberFocus(page(first, second), second);
  const drawn = [button({ who: "anna" }), button({ who: "ben" })];
  restoreFocus(page(...drawn), place);
  assert.deepEqual(drawn.map((el) => el.focused), [0, 1]);
  // A switch means something else after it was pressed, but it is still called the same.
  const pressed = rememberFocus(page(button({ guest: "on" }, "Besuch")), button({ guest: "on" }, "Besuch"));
  const now = button({ guest: "off" }, "Besuch");
  restoreFocus(page(now), pressed);
  assert.equal(now.focused, 1);
  restoreFocus(page(), pressed); // gone: nothing happens
});

test("alarm states are translated, modes are shown as they are", () => {
  assert.equal(companionState("iqalarm", "armed_night"), "Scharf für die Nacht");
  assert.equal(companionState("iqlight", "Besuch"), "Besuch");
  assert.equal(companionState("iqlight", ""), "");
});

test("the live connection comes back after a restart of Home Assistant", async () => {
  const listeners = {};
  let calls = 0;
  let send;
  const connection = {
    addEventListener: (name, fn) => { listeners[name] = fn; },
    removeEventListener: () => {},
    subscribeMessage: async (onMessage) => {
      calls += 1;
      if (calls === 2) throw new Error("not_loaded"); // IQHome is not there yet
      send = onMessage;
      return () => {};
    },
  };
  const seen = [];
  const errors = [];
  const stop = liveSubscription(connection, {
    onState: (state) => seen.push(state), onError: (err) => errors.push(err.message), retryMs: 5,
  });
  await new Promise((done) => setTimeout(done, 2));
  send("vorher");
  const old = send;
  listeners.ready();
  await new Promise((done) => setTimeout(done, 30));
  old("zu spät");
  send("nachher");
  stop();
  send("nach dem Schließen");
  assert.deepEqual(seen, ["vorher", "nachher"]);
  assert.deepEqual(errors, ["not_loaded"]);
  assert.equal(calls, 3);
});
