import assert from "node:assert/strict";
import test from "node:test";

// Just enough of a browser to load the page. Drawing is left out, saving is what counts here.
let Panel;
globalThis.HTMLElement = class {
  attachShadow() { this.shadowRoot = { activeElement: null, querySelectorAll: () => [] }; }
};
globalThis.customElements = { get: () => undefined, define: (tag, cls) => { Panel = cls; } };
await import("../../custom_components/iqhome/frontend/iqhome-panel.js");

const settings = (yard, away = 500) => ({ rules: { yard_m: yard, away_distance_m: away }, persons: [] });
const state = (revision, config) => ({ version: "1.2.3", revision, config });

function open(answer) {
  const panel = new Panel();
  const log = { sent: [], toasts: [], drawn: 0, asked: [] };
  panel._render = () => { log.drawn += 1; };
  panel._renderSaveBar = () => {};
  panel._toast = (text, error = false) => log.toasts.push([text, error]);
  panel._hass = { callWS: async (msg) => { log.sent.push(structuredClone(msg)); return answer(msg, log.sent.length); } };
  panel._receive(state(1, settings(100)));
  log.drawn = 0;
  return { panel, log };
}

function edit(panel, yard) {
  panel._draft.rules.yard_m = yard;
  panel._changed(false);
}

test("the page sends what it started from, also when another window saved meanwhile", async () => {
  const { panel, log } = open(() => state(3, settings(120, 800)));
  edit(panel, 120);
  panel._receive(state(2, settings(100, 800)));
  assert.equal(panel._draft.rules.yard_m, 120); // still being edited
  await panel._save();
  assert.deepEqual(log.sent, [{ type: "iqhome/config/save", config: settings(120), base: settings(100) }]);
  assert.equal(panel._dirty, false);
  assert.deepEqual(panel._draft, settings(120, 800));
  assert.deepEqual(panel._base, settings(120, 800));
  assert.deepEqual(log.toasts, [["Gespeichert", false]]);
});

test("without edits the page follows the other window", () => {
  const { panel, log } = open();
  panel._tab = "rules";
  panel._receive(state(2, settings(150)));
  assert.deepEqual([panel._draft, panel._base], [settings(150), settings(150)]);
  assert.equal(log.drawn, 1);
});

test("an update only brings what changed, the rest stays", () => {
  const { panel, log } = open();
  panel._receive({ house: { state: "nacht" } });
  assert.deepEqual(panel._state, { ...state(1, settings(100)), house: { state: "nacht" } });
  assert.equal(log.drawn, 1);
  panel._receive({ revision: 2, config: settings(150) });
  assert.deepEqual(panel._draft, settings(150));
  assert.equal(panel._state.house.state, "nacht");
});

test("what is typed while saving stays and is saved the next time", async () => {
  let done;
  const { panel, log } = open((msg, count) => (count === 1 ? new Promise((resolve) => { done = resolve; }) : state(3, msg.config)));
  panel._tab = "rules";
  edit(panel, 120);
  const saving = panel._save();
  edit(panel, 125);
  panel._receive(state(2, settings(120))); // the live update comes before the answer
  done(state(2, settings(120)));
  await saving;
  assert.equal(panel._draft.rules.yard_m, 125);
  assert.equal(panel._dirty, true);
  assert.equal(log.drawn, 0); // the cursor stays where it is
  await panel._save();
  assert.deepEqual(log.sent[1], { type: "iqhome/config/save", config: settings(125), base: settings(120) });
  assert.equal(panel._dirty, false);
});

test("the page asks before it replaces the same setting of another window", async () => {
  const conflict = { code: "conflict", message: "Inzwischen woanders geändert: Garten." };
  const answer = (msg) => { if (!msg.overwrite) throw conflict; return state(3, msg.config); };
  for (const yes of [false, true]) {
    const { panel, log } = open(answer);
    globalThis.window = { confirm: (text) => { log.asked.push(text); return yes; } };
    edit(panel, 120);
    await panel._save();
    assert.deepEqual(log.asked, ["Inzwischen woanders geändert: Garten. Trotzdem deine Änderungen speichern?"]);
    assert.equal(log.sent.length, yes ? 2 : 1);
    assert.equal(panel._dirty, !yes);
    assert.equal(panel._saving, false);
    assert.equal(panel._draft.rules.yard_m, 120);
    assert.deepEqual(log.toasts, [yes ? ["Gespeichert", false] : ["Deine Änderungen sind noch nicht gespeichert.", true]]);
  }
});

test("a refused save keeps everything and says why", async () => {
  const { panel, log } = open(() => { throw new Error("Zum Haus gehört alles bis: Hier fehlt eine Zahl"); });
  edit(panel, 120);
  await panel._save();
  assert.deepEqual([panel._dirty, panel._saving, panel._draft.rules.yard_m], [true, false, 120]);
  assert.deepEqual(panel._base, settings(100));
  assert.deepEqual(log.toasts, [["Zum Haus gehört alles bis: Hier fehlt eine Zahl", true]]);
});
