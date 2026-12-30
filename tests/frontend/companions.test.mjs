import assert from "node:assert/strict";
import test from "node:test";
import {
  bindStart, checkAlarmTarget, companionHtml, renderStart, tickStart,
} from "../../custom_components/iqhome/frontend/iqhome-start.js";

const active = {
  active: true, profile_id: "night", profile_name: "Nacht", pin_required: true,
  profiles: [{ id: "away", name: "Abwesend", icon: "mdi:shield" }],
};
const alarm = (live) => ({
  domain: "iqalarm", name: "IQAlarm", installed: true, loaded: true,
  icon: "mdi:shield", state: "disarmed", path: "/iqalarm", live,
});

function cockpit() {
  const sent = [], notices = [], events = {};
  const panel = {
    _tab: "start", _state: { companions: [alarm({ ...active })] },
    _hass: { callWS: async (message) => { sent.push(message); } },
    _toast: (text) => notices.push(text),
    _render: () => {},
  };
  const selectors = {
    "[data-iqalarm-disarm]": {}, "[data-iqalarm-profile]": { iqalarmProfile: "away" },
    "[data-iqlight-all]": { iqlightAll: "false" }, "[data-iqlight-enabled]": { iqlightEnabled: "false" },
    "[data-iqlight-profile]": { iqlightProfile: "evening" },
    "#iqalarm-pin-form": {}, "#iqalarm-pin-cancel": {},
  };
  const element = (selector) => selectors[selector] && ({
    dataset: selectors[selector],
    addEventListener(_type, fn) { events[selector] = () => fn({ preventDefault() {} }); },
  });
  const root = {
    querySelectorAll: (s) => element(s) ? [element(s)] : [],
    querySelector: (s) => s === "#iqalarm-pin" ? { value: "0000" } : element(s),
  };
  bindStart(panel, root);
  return { sent, notices, panel, events, root };
}

test("the alarm shows the live phase instead of a stale disarmed state", () => {
  const html = (extra) => companionHtml(alarm({ ...active, ...extra }), null, 100);
  for (const extra of [{ active: null }, { profile_id: "" }]) {
    assert.match(html(extra), /Alarmstatus unklar/);
    assert.doesNotMatch(html(extra), /Anlage aus|Unscharf/);
  }
  assert.match(html({ arming_until: 165 }), /Scharfschaltung läuft.*01:05/);
  assert.match(html({ pending_until: 107 }), /Alarmprüfung läuft.*00:07/);
  assert.match(html({ alarm: true, pending_until: 107 }), /Alarm ausgelöst/);
  assert.match(renderStart({ _offline: true }), /Verbindung unterbrochen/);
});

test("handle information is shown only while IQAlarm is active", () => {
  for (const armed of [false, null, true]) {
    const html = companionHtml(alarm({ ...active, active: armed, warnings: 9 }));
    assert.equal(html.includes("9 Fensterhinweise"), armed === true);
    assert.doesNotMatch(html, /Manuelle Steuerung/);
  }
});

test("the IQLight master switch shows its state and sends the opposite action", () => {
  for (const enabled of [true, false]) {
    const html = companionHtml({ domain: "iqlight", name: "IQLight", live: { enabled } });
    assert.ok(html.includes(`aria-checked="${enabled}"`));
    assert.ok(html.includes(`data-iqlight-enabled="${!enabled}"`));
    assert.ok(html.includes(`Hauptschalter ${enabled ? "an" : "aus"}`));
    assert.doesNotMatch(html, /Manuelle Steuerung/);
  }
});

test("drawing, updates, timer ticks and cancelling a PIN never send commands", () => {
  const { sent, events, panel, root } = cockpit();
  companionHtml(panel._state.companions[0], panel);
  tickStart(root);
  events["[data-iqalarm-disarm]"]();
  assert.match(companionHtml(panel._state.companions[0], panel), /Anlage entschärfen/);
  events["#iqalarm-pin-cancel"]();
  events["#iqalarm-pin-form"]();
  events["[data-iqalarm-profile]"]();
  panel._state.companions[0].live.profile_id = "other";
  assert.equal(checkAlarmTarget(panel), false);
  events["#iqalarm-pin-form"]();
  assert.deepEqual(sent, []);
});

test("a confirmed PIN only sends one explicit profile switch", async () => {
  const { sent, events, notices } = cockpit();
  events["[data-iqalarm-profile]"]();
  events["[data-iqalarm-disarm]"]();
  assert.deepEqual(sent, []);
  await Promise.all([events["#iqalarm-pin-form"](), events["#iqalarm-pin-form"]()]);
  assert.deepEqual(sent, [
    { type: "iqalarm/arm_profile", profile_id: "away", switch_active: true, code: "0000" },
  ]);
  assert.deepEqual(notices, []);
});

test("IQAlarm errors never expose a PIN or imply disarming", async () => {
  const { panel, events, notices } = cockpit();
  panel._hass.callWS = async () => { throw new Error("invalid code 0000"); };
  events["[data-iqalarm-disarm]"]();
  await events["#iqalarm-pin-form"]();
  assert.match(notices[0], /nicht bestätigt/);
  assert.doesNotMatch(notices[0], /0000|entschärft/);
  assert.equal(panel._state.companions[0].live.active, true);
});

test("a double click sends one command and a reply cannot certify that lights are off", async () => {
  const { events, sent, notices } = cockpit();
  const press = events["[data-iqlight-all]"];
  await Promise.all([press(), press()]);
  assert.deepEqual(sent, [{ type: "iqlight/lights/switch_all", on: false }]);
  assert.deepEqual(notices, []);
});
