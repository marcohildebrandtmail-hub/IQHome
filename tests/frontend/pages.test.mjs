import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import { groupMeta } from "../../custom_components/iqhome/frontend/iqhome-devices.js";
import { FILTERS, differenceHtml, entriesHtml, kindsOf, renderCompare } from "../../custom_components/iqhome/frontend/iqhome-history.js";
import { companionHtml, needsWifi, renderStart, stepsHtml } from "../../custom_components/iqhome/frontend/iqhome-start.js";

const FOLDER = new URL("../../custom_components/iqhome/", import.meta.url);
const NOW = new Date(2026, 0, 10, 20, 0);
const ts = NOW.getTime() / 1000;
const name = (id) => ({ "light.a": "Decke <1>" })[id] || id;

function state(extra = {}) {
  return {
    version: "0.1.0", ready: true, revision: 0, old_state: "zu_hause",
    house: { state: "zu_hause", since: ts, why: "", walk_since: null },
    persons: [{ id: "anna", name: "Anna", state: "da", since: ts, why: "im WLAN", conflict: false }],
    children: [], companions: [], last_change: null,
    guest: { on: false, manual: false, signal: false, since: null },
    vacation: { planned: false, until: "" },
    comparison: { since: ts, seconds: 7200, same_percent: 99.5, differences: [] },
    config: {
      persons: [{ name: "Anna", wifi_entity: "sensor.w", wifi_names: ["Heim"], router_ids: [] }],
      rules: { vacation_time: "22:00", vacation_km: 70 }, compare: { away: [{ entity_id: "a.b" }] },
    },
    ...extra,
  };
}
const panel = (extra) => ({ _state: state(extra), _hass: { states: {} } });

test("one version everywhere", () => {
  const { version } = JSON.parse(readFileSync(new URL("manifest.json", FOLDER)));
  assert.match(readFileSync(new URL("const.py", FOLDER), "utf8"), new RegExp(`^VERSION = "${version}"$`, "m"));
  for (const file of readdirSync(new URL("frontend/", FOLDER)).filter((item) => item.endsWith(".js"))) {
    const text = readFileSync(new URL(`frontend/${file}`, FOLDER), "utf8");
    assert.ok(text.startsWith(`/* IQHome ${version} ·`), `${file}: Kopfzeile`);
    for (const [, used] of text.matchAll(/from "\.\/[\w-]+\.js(.*?)"/g)) assert.equal(used, `?v=${version}`, file);
  }
  const main = readFileSync(new URL("frontend/iqhome-panel.js", FOLDER), "utf8");
  assert.ok(main.includes(`"iqhome-panel-${version.replaceAll(".", "-")}"`));
  assert.ok(main.includes(`FRONTEND_VERSION = "${version}"`));
});

test("translations are the same as strings.json", () => {
  const strings = readFileSync(new URL("strings.json", FOLDER), "utf8");
  for (const lang of ["de", "en"]) assert.equal(readFileSync(new URL(`translations/${lang}.json`, FOLDER), "utf8"), strings);
});

test("start says that nothing is switched and offers the fitting button", () => {
  const day = renderStart(panel());
  assert.match(day, /Liest nur mit, schaltet nichts/);
  assert.match(day, /data-button="good_night"/);
  assert.doesNotMatch(day, /Erste Schritte|wifi-alert/);
  const night = renderStart(panel({ house: { state: "nacht", since: ts, why: "Knopf", walk_since: ts }, old_state: "zu_hause" }));
  assert.match(night, /data-button="good_morning"/);
  assert.match(night, /Kurzer Gang in der Nacht seit 20:00 Uhr/);
  assert.match(night, /Bisherige Automatik: Zu Hause, also anders/);
  const away = renderStart(panel({ house: { state: "abwesend", since: ts, why: "", walk_since: null } }));
  assert.doesNotMatch(away, /data-button/);
});

test("start leads through the first steps", () => {
  const empty = state();
  empty.config.persons = [];
  assert.match(renderStart({ _state: empty, _hass: {} }), /Erste Schritte/);
  const open = state();
  open.config.persons[0].wifi_names = [];
  assert.match(renderStart({ _state: open, _hass: {} }), /Es fehlt noch der Name eures WLANs/);
  assert.equal(needsWifi({ wifi_entity: "device_tracker.a", wifi_names: [], router_ids: [] }), false);
  assert.equal(needsWifi({ wifi_entity: "sensor.a", wifi_names: [], router_ids: ["aa"] }), false);
});

test("names are escaped", () => {
  const html = renderStart(panel({ persons: [{ id: "x", name: "<b>", state: "weg", since: ts, why: "<i>", conflict: true }] }));
  assert.doesNotMatch(html, /<b>|<i>/);
  assert.match(stepsHtml({ steps: [{ group: "Licht", text: "Aus", entities: ["light.a"], missing: ["light.b"] }] }, name), /Decke &lt;1&gt;[\s\S]*nicht erreichbar: light\.b/);
  assert.equal(stepsHtml({}, name), "");
});

test("tiles open the page, or GitHub when it is not installed", () => {
  const tile = { domain: "iqalarm", name: "IQAlarm", icon: "mdi:x", installed: true, loaded: true, version: "2.0", new_version: "v2.1", state: "disarmed", path: "/iqalarm", url: "https://x" };
  assert.match(companionHtml(tile), /data-path="\/iqalarm"[\s\S]*Version 2\.0 · Unscharf[\s\S]*Update v2\.1/);
  const missing = companionHtml({ ...tile, installed: false, path: "" });
  assert.match(missing, /href="https:\/\/x"[\s\S]*nicht installiert/);
});

test("a group tells in one line what happens", () => {
  const actions = { abwesend: "off", nacht: "off", urlaub: "off" };
  assert.equal(groupMeta({ entities: ["a"], actions }), "1 Gerät · Aus");
  assert.equal(groupMeta({ entities: [], actions: { ...actions, nacht: "keep" } }), "noch keine Geräte · Haus verlassen: Aus · Nacht: Nicht ändern · Urlaub: Aus");
});

test("comparison shows a number only when there is one", () => {
  assert.match(renderCompare(panel()), /99,5 %/);
  assert.match(renderCompare(panel({ comparison: { since: ts, seconds: 60, same_percent: null, differences: [] } })), /Noch keine Zahl/);
  const nothing = state();
  nothing.config.compare.away = [];
  assert.match(renderCompare({ _state: nothing }), /Noch nichts zu vergleichen/);
  assert.match(differenceHtml({ start: ts - 1200, end: ts, old: "zu_hause", new: "abwesend", why: "" }), /20 Min\.[\s\S]*Zu Hause[\s\S]*Abwesend/);
  assert.match(differenceHtml({ start: ts - 600, end: null, old: "nacht", new: "zu_hause" }, ts), /läuft noch, 10 Min\./);
});

test("the journal has days, reasons and filters for every kind", () => {
  const entries = [
    { id: 2, ts, kind: "house", text: "Haus: Nacht", why: "Knopf", steps: [{ group: "Licht", text: "Ausschalten", entities: ["light.a"], missing: [] }] },
    { id: 1, ts: ts - 86400, kind: "check", text: "Kontrolle", steps: [{ group: "Licht", text: "Noch an", entities: ["light.a"], missing: [] }] },
  ];
  assert.match(entriesHtml(entries, name, NOW), /Heute[\s\S]*Das hätte IQHome getan:[\s\S]*Gestern[\s\S]*Noch offen:/);
  const journal = readFileSync(new URL("journal.py", FOLDER), "utf8").match(/KINDS = \(([\s\S]*?)\)/)[1];
  const kinds = [...journal.matchAll(/"(\w+)"/g)].map((hit) => hit[1]).sort();
  assert.deepEqual(Object.keys(FILTERS).flatMap(kindsOf).sort(), kinds);
});
