/* IQHome 0.2.0 · Vergleich and Protokoll */
import { realHtml, stepsHtml } from "./iqhome-start.js?v=0.2.0";
import {
  HOUSE, clock, clockSeconds, dayLabel, durationText, escapeHtml, icon, nameOf, shortList,
} from "./iqhome-utils.js?v=0.2.0";

const PAGE = 60;

const KIND = {
  house: "mdi:home-switch-outline",
  person: "mdi:account",
  place: "mdi:map-marker-outline",
  child: "mdi:sleep",
  guest: "mdi:account-group",
  walk: "mdi:walk",
  still: "mdi:motion-sensor",
  approach: "mdi:map-marker-path",
  check: "mdi:clipboard-check-outline",
  real: "mdi:power-plug-outline",
  secure: "mdi:lock-outline",
  old: "mdi:history",
  conflict: "mdi:alert-outline",
  reminder: "mdi:bell-outline",
  hint: "mdi:alert-outline",
  system: "mdi:information-outline",
};
/** The topics of the journal, same names as in journal.py. */
export const TOPICS = {
  house: "Haus",
  persons: "Personen",
  guest: "Besuch",
  night: "Nacht und Kinder",
  vacation: "Urlaub",
  secure: "Türen und Alarm",
  devices: "Geräte",
  system: "Hinweise",
};

/* ------------------------------------------------------------ Vergleich */
export function topicName(key, st) {
  if (key === "house") return "Haus";
  if (key === "guest") return "Besuch";
  const id = key.replace("person:", "");
  return [...st.persons, ...st.guests].find((person) => person.id === id)?.name || "Frühere Person";
}

function stateName(record) {
  if (record.key === "house") return HOUSE[record.to]?.name || record.to;
  return record.to === "da" ? "da" : "weg";
}

/** Who noticed it first? */
export function verdictOf(record) {
  if (record.iq && record.old) {
    const seconds = record.old - record.iq;
    if (Math.abs(seconds) < 20) return { kind: "same", text: "gleichzeitig" };
    const time = Math.abs(seconds) < 90 ? `${Math.round(Math.abs(seconds))} Sek.` : durationText(Math.abs(seconds));
    return seconds > 0 ? { kind: "faster", text: `IQHome ${time} früher` } : { kind: "slower", text: `IQHome ${time} später` };
  }
  const only = record.iq ? "Nur IQHome" : "Nur die bisherige Automatik";
  return record.end
    ? { kind: "single", text: `${only}, ${durationText(record.end - record.start)} lang` }
    : { kind: "open", text: `${only}, läuft noch` };
}

export function recordHtml(record, st, name, open = false) {
  const verdict = verdictOf(record);
  const look = { faster: "good", slower: "warn", single: "warn", open: "info", same: "" }[verdict.kind];
  const real = realHtml(record.devices, name);
  return `<article class="diff"><div class="diff-head"><strong>${escapeHtml(topicName(record.key, st))}: ${escapeHtml(stateName(record))}</strong>
      <span class="badge ${look}">${escapeHtml(verdict.text)}</span></div>
    <div class="meta">${dayLabel(record.start)}</div>
    <div class="diff-sides"><span><small>IQHome</small>${record.iq ? `${clockSeconds(record.iq)}` : "nicht"}</span>
      <span><small>Bisherige Automatik</small>${record.old ? `${clockSeconds(record.old)}` : "nicht"}</span></div>
    ${record.why ? `<div class="meta">IQHome: ${escapeHtml(record.why)}</div>` : ""}
    ${real ? `<button class="link" data-record="record-${record.id}" aria-expanded="${open}">${icon(open ? "mdi:chevron-up" : "mdi:chevron-down")} Was die Geräte wirklich taten</button>${open ? real : ""}` : ""}</article>`;
}

/** "14 Wechsel: IQHome 11-mal früher, 1-mal später" */
export function scoreText(records) {
  const count = { faster: 0, slower: 0, same: 0, single: 0, open: 0 };
  for (const record of records) count[verdictOf(record).kind] += 1;
  const parts = [
    count.faster && `${count.faster}-mal früher`, count.slower && `${count.slower}-mal später`,
    count.same && `${count.same}-mal gleichzeitig`,
  ].filter(Boolean);
  const both = count.faster + count.slower + count.same;
  return [
    both ? `${both} ${both === 1 ? "gemeinsamer" : "gemeinsame"} Wechsel, IQHome ${parts.join(", ")}` : "",
    count.single ? `${count.single}-mal waren sich beide nicht einig` : "",
  ].filter(Boolean).join(". ");
}

export function renderCompare(panel) {
  const st = panel._state;
  const { comparison: result } = st;
  if (!result.topics.length) {
    return `<section class="section"><div class="empty">${icon("mdi:compare")}<strong>Noch nichts zu vergleichen</strong>
      <span>Sag IQHome, woran man heute „Abwesend“, „Nacht“ und die Personen sieht.</span>
      <button class="btn btn-primary" data-goto="rules" data-open="compare">Vergleich einrichten</button></div></section>`;
  }
  const topic = result.topics.some((item) => item.key === panel._topic) ? panel._topic : "all";
  const records = result.records.filter((record) => topic === "all" || record.key === topic);
  const percent = (value) => (value == null ? "noch offen" : `${String(value).replace(".", ",")} %`);
  return `<section class="section"><h2>Wer merkt es zuerst?</h2>
      <p class="meta">IQHome neben der bisherigen Automatik${result.since ? `, seit ${dayLabel(result.since).replace(/^(Heute|Gestern)$/, (day) => day.toLowerCase())}` : ""}. Die Prozentzahl sagt, wie lange beide derselben Meinung waren.</p>
      <div class="topics">${result.topics.map((item) => `<button class="topic" data-topic="${escapeHtml(item.key)}" aria-pressed="${topic === item.key}">
        <strong>${escapeHtml(topicName(item.key, st))}</strong><span>${percent(item.same_percent)}</span></button>`).join("")}</div></section>
    <section class="section"><h2>${topic === "all" ? "Alle Wechsel" : `Wechsel: ${escapeHtml(topicName(topic, st))}`}</h2>
      ${records.length ? `<p class="meta">${escapeHtml(scoreText(records))}</p>${records.map((record) =>
        recordHtml(record, st, (id) => nameOf(panel._hass, id), panel._open?.has(`record-${record.id}`))).join("")}` : `<div class="empty">${icon("mdi:timer-sand")} Noch kein Wechsel</div>`}</section>`;
}

export function bindCompare(panel, root) {
  root.querySelectorAll("[data-topic]").forEach((el) =>
    el.addEventListener("click", () => {
      panel._topic = panel._topic === el.dataset.topic ? "all" : el.dataset.topic;
      panel._render();
    }));
  root.querySelectorAll("[data-record]").forEach((el) =>
    el.addEventListener("click", () => {
      if (!panel._open.delete(el.dataset.record)) panel._open.add(el.dataset.record);
      panel._render();
    }));
}

/* ------------------------------------------------------------- Protokoll */
function trailHtml(entry) {
  if (!entry.trail?.length) return "";
  return `<div class="trail">${entry.trail.map((item) => `<span><time>${clockSeconds(item.ts)}</time> ${escapeHtml(item.text)}</span>`).join("")}</div>`;
}

function groupsHtml(entry, name) {
  return (entry.groups || []).map((group) => ["on", "off"].map((side, index) => group[side].length
    ? `<div class="meta">${escapeHtml(group.group)} ${group.words[index]}: ${escapeHtml(shortList(group[side].map(name)))}</div>` : "").join("")).join("");
}

export function entriesHtml(entries, name, now = new Date()) {
  let day = "";
  return entries.map((entry) => {
    const label = dayLabel(entry.ts, now);
    const head = label === day ? "" : `<h3 class="log-day">${label}</h3>`;
    day = label;
    const steps = stepsHtml(entry, name);
    const real = realHtml(entry.real, name);
    const why = entry.why && (entry.kind === "real" || entry.kind === "secure") ? `Geschaltet durch ${entry.why}` : entry.why;
    return `${head}<article class="log-entry ${entry.kind === "old" ? "faded" : ""}"><time>${clock(entry.ts)}</time>${icon(KIND[entry.kind] || KIND.system)}
      <div><strong>${escapeHtml(entry.text)}</strong>${why ? `<div class="meta">${escapeHtml(why)}</div>` : ""}
      ${trailHtml(entry)}${groupsHtml(entry, name)}
      ${steps && entry.steps ? `<div class="meta would-small">${entry.kind === "check" ? "Noch offen:" : "Das hätte IQHome getan:"}</div>` : ""}${steps}
      ${real ? `<div class="meta would-small">Das ist wirklich passiert:</div>${real}` : ""}</div></article>`;
  }).join("");
}

function log(panel) {
  panel._log ??= { filter: "all", entries: null, more: false, error: "" };
  return panel._log;
}

function listHtml(panel) {
  const state = log(panel);
  if (state.error) return `<div class="notice warn">${icon("mdi:alert-outline")}<div>${escapeHtml(state.error)}</div></div>`;
  if (!state.entries) return '<p class="meta" role="status">Wird geladen…</p>';
  if (!state.entries.length) return `<div class="empty">${icon("mdi:history")} Noch keine Einträge</div>`;
  return `${entriesHtml(state.entries, (id) => nameOf(panel._hass, id))}
    ${state.more ? '<button class="btn" id="log-more">Ältere laden</button>' : ""}`;
}

export function renderLog(panel) {
  const state = log(panel);
  return `<section class="section"><div class="page-head"><h2>Protokoll</h2></div>
    <div class="chips" role="group" aria-label="Filter">${Object.entries({ all: "Alles", ...TOPICS }).map(([key, label]) =>
      `<button class="chip" data-filter="${key}" aria-pressed="${state.filter === key}">${label}</button>`).join("")}</div>
    <div id="log-list">${listHtml(panel)}</div>
    <p class="meta log-foot">IQHome merkt sich die letzten 35 Tage und schaltet selbst nichts. „Geschaltet durch“ zeigt, was deine Automatisierungen wirklich getan haben.</p></section>`;
}

async function load(panel, { older = false } = {}) {
  const state = log(panel);
  const run = (state.run = (state.run || 0) + 1);
  const shown = state.entries || [];
  const message = { type: "iqhome/log", limit: older ? PAGE : Math.min(500, Math.max(PAGE, shown.length)) };
  if (state.filter !== "all") message.topics = [state.filter];
  if (older && shown.length) message.before = Math.min(...shown.map((entry) => entry.id));
  try {
    const { entries } = await panel._hass.callWS(message);
    if (run !== state.run) return; // a newer request is on its way
    // What devices did is written down a little later than it happened.
    state.entries = (older ? [...shown, ...entries] : entries).sort((a, b) => b.ts - a.ts || b.id - a.id);
    state.more = entries.length >= message.limit;
    state.error = "";
  } catch (err) {
    if (run !== state.run) return;
    state.error = `Protokoll nicht verfügbar: ${err?.message || err}`;
  }
  const list = panel.shadowRoot.getElementById("log-list");
  if (!list) return;
  list.innerHTML = listHtml(panel);
  bindMore(panel);
}

function bindMore(panel) {
  panel.shadowRoot.getElementById("log-more")?.addEventListener("click", () => load(panel, { older: true }));
}

/** After a live update: new entries appear, the filters keep their focus. */
export function refreshLog(panel) {
  load(panel);
}

export function bindLog(panel, root) {
  root.querySelectorAll("[data-filter]").forEach((el) =>
    el.addEventListener("click", () => {
      const state = log(panel);
      state.filter = el.dataset.filter;
      state.entries = null;
      root.querySelectorAll("[data-filter]").forEach((other) => other.setAttribute("aria-pressed", String(other === el)));
      load(panel);
    }));
  bindMore(panel);
  load(panel);
}

export const HISTORY_CSS = `
.topics { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 8px; }
.topic { display: grid; gap: 2px; text-align: left; padding: 10px 14px; border-radius: 13px; border: 1px solid var(--iq-line); background: var(--iq-soft); }
.topic span { font-size: 19px; font-weight: 700; color: var(--iq-link); }
.topic[aria-pressed="true"] { border-color: var(--iq-link); background: var(--iq-tint); }
.diff { padding: 14px 0; border-top: 1px solid var(--iq-line); }
.diff-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; }
.diff-head strong { font-size: 15px; margin-right: auto; }
.diff-sides { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 8px 0 6px; font-variant-numeric: tabular-nums; }
.diff-sides span { padding: 8px 12px; border-radius: 11px; background: var(--iq-soft); font-weight: 600; }
.diff-sides span:first-child { background: var(--iq-tint); }
.diff-sides small { display: block; font-weight: 400; color: var(--iq-muted); }
.link { display: inline-flex; align-items: center; gap: 4px; min-height: 38px; padding: 0; border: none; background: none; color: var(--iq-link); font-weight: 600; font-size: 13px; }
.trail { display: grid; gap: 1px; margin-top: 5px; padding-left: 10px; border-left: 2px solid var(--iq-line); font-size: 12.5px; color: var(--iq-muted); }
.trail time { font-variant-numeric: tabular-nums; }
.log-entry.faded > div > strong { font-weight: 500; color: var(--iq-muted); }
.chips { display: flex; gap: 6px; flex-wrap: wrap; }
.chip { min-height: 38px; padding: 6px 13px; border-radius: 99px; border: 1px solid var(--iq-line); background: transparent; font-size: 13px; }
.chip[aria-pressed="true"] { background: var(--iq-primary); border-color: transparent; color: white; }
.log-day { font-size: 14px; margin: 20px 0 4px; color: var(--iq-muted); }
.log-entry { display: grid; grid-template-columns: auto auto minmax(0, 1fr); gap: 10px; padding: 11px 0; border-top: 1px solid var(--iq-line); }
.log-entry time { font-variant-numeric: tabular-nums; font-size: 13px; color: var(--iq-muted); line-height: 21px; }
.log-entry > ha-icon { color: var(--iq-link); }
.would-small { margin-top: 6px; }
#log-more { margin-top: 14px; width: 100%; }
.log-foot { margin-top: 16px; }
`;
