import assert from "node:assert/strict";
import test from "node:test";
import {
  companionState, completeSettings, dateText, dayLabel, durationText, getPath, liveSubscription,
  networkValue, parseSettings, removePath, searchEntities, setPath, sinceText, unassigned,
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
  assert.match(dayLabel(at(3, 12), NOW), /03\.01\./);
  assert.equal(sinceText(at(10, 14, 32), NOW), "seit 14:32 Uhr");
  assert.equal(sinceText(at(9, 22, 10), NOW), "seit gestern, 22:10 Uhr");
  assert.equal(sinceText(null), "");
  assert.equal(durationText(290), "5 Min.");
  assert.equal(durationText(3900), "1 Std. 5 Min.");
  assert.equal(durationText(3 * 86400), "3 Tage");
  assert.equal(dateText("2026-01-14"), "14.01.2026");
  assert.equal(dateText(""), "");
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

test("network values that say nothing are refused", () => {
  assert.equal(networkValue(hass, "sensor.wlan"), "Heimnetz");
  for (const id of ["sensor.weg", "sensor.aus", "sensor.leer", "sensor.fehlt"]) assert.equal(networkValue(hass, id), "");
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
  persons: [], children: [], guest_signs: [], openings: [], groups: [],
  rules: { away_minutes: 2, night_from: "21:00" },
  night: { bed_sensors: [], quiet_sensors: [], wake_sensors: [], charging: [], awake: [] },
  compare: { away: [], night: [], vacation: [] },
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
  assert.deepEqual(full.persons[0].wifi_names, []);
  assert.equal(full.groups[0].actions.nacht, "keep");
  assert.deepEqual(CURRENT.persons, []);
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
