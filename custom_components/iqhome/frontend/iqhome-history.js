/* IQHome 0.1.0 · Vergleich and Protokoll */
import { stepsHtml } from "./iqhome-start.js?v=0.1.0";
import {
  HOUSE, clock, dayLabel, durationText, escapeHtml, icon, nameOf,
} from "./iqhome-utils.js?v=0.1.0";

const PAGE = 60;

const KIND = {
  house: { icon: "mdi:home-switch-outline", group: "house" },
  person: { icon: "mdi:account", group: "people" },
  child: { icon: "mdi:sleep", group: "people" },
  guest: { icon: "mdi:account-group", group: "people" },
  walk: { icon: "mdi:walk", group: "house" },
  approach: { icon: "mdi:map-marker-path", group: "house" },
  conflict: { icon: "mdi:alert-outline", group: "warn" },
  reminder: { icon: "mdi:bell-outline", group: "warn" },
  check: { icon: "mdi:clipboard-check-outline", group: "warn" },
  old: { icon: "mdi:history", group: "old" },
  system: { icon: "mdi:information-outline", group: "old" },
};
export const FILTERS = {
  all: "Alles",
  house: "Haus",
  people: "Personen",
  warn: "Hinweise",
  old: "Bisherige Automatik",
};

export function kindsOf(filter) {
  return Object.keys(KIND).filter((kind) => KIND[kind].group === filter);
}

/* ------------------------------------------------------------ Vergleich */
const houseName = (state) => HOUSE[state]?.name || state;

export function differenceHtml(item, now = Date.now() / 1000) {
  const end = item.end ? `bis ${clock(item.end)} Uhr` : "läuft noch";
  return `<div class="diff"><div class="diff-when"><strong>${dayLabel(item.start)}</strong> <span class="meta">${clock(item.start)} Uhr ${end}, ${durationText((item.end || now) - item.start)}</span></div>
    <div class="diff-sides"><span><small>Bisher</small>${escapeHtml(houseName(item.old))}</span>
      <span><small>IQHome</small>${escapeHtml(houseName(item.new))}</span></div>
    ${item.why ? `<div class="meta">IQHome: ${escapeHtml(item.why)}</div>` : ""}</div>`;
}

export function renderCompare(panel) {
  const { comparison: result, config } = panel._state;
  if (!config.compare.away.length) {
    return `<section class="section"><div class="empty">${icon("mdi:compare")}<strong>Noch nichts zu vergleichen</strong>
      <span>Sag IQHome, woran man heute „Abwesend“ und „Nacht“ sieht.</span>
      <button class="btn btn-primary" data-goto="rules" data-open="compare">Vergleich einrichten</button></div></section>`;
  }
  const items = result.differences;
  return `<section class="section score">
      ${result.same_percent == null ? "" : `<div class="score-number">${String(result.same_percent).replace(".", ",")} %</div>`}
      <div><h2>${result.same_percent == null ? "Noch keine Zahl" : "gleich wie die bisherige Automatik"}</h2>
        <p class="meta">${result.same_percent == null ? "Die erste kommt nach einer Stunde." : `Verglichen über ${durationText(result.seconds)}${result.since ? `, seit ${dayLabel(result.since)}` : ""}.`} Unterschiede unter 5 Minuten stehen nicht in der Liste.</p></div></section>
    <section class="section"><h2>Unterschiede</h2>
      ${items.length ? items.map((item) => differenceHtml(item)).join("") : `<div class="empty">${icon("mdi:check-all")} Bisher keine</div>`}</section>`;
}

/* ------------------------------------------------------------- Protokoll */
export function entriesHtml(entries, name, now = new Date()) {
  let day = "";
  return entries.map((entry) => {
    const label = dayLabel(entry.ts, now);
    const head = label === day ? "" : `<h3 class="log-day">${label}</h3>`;
    day = label;
    const steps = stepsHtml(entry, name);
    return `${head}<article class="log-entry"><time>${clock(entry.ts)}</time>${icon((KIND[entry.kind] || KIND.system).icon)}
      <div><strong>${escapeHtml(entry.text)}</strong>${entry.why ? `<div class="meta">${escapeHtml(entry.why)}</div>` : ""}
      ${steps && entry.steps ? `<div class="meta would-small">${entry.kind === "check" ? "Noch offen:" : "Das hätte IQHome getan:"}</div>` : ""}${steps}</div></article>`;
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
    <div class="chips" role="group" aria-label="Filter">${Object.entries(FILTERS).map(([key, label]) =>
      `<button class="chip" data-filter="${key}" aria-pressed="${state.filter === key}">${label}</button>`).join("")}</div>
    <div id="log-list">${listHtml(panel)}</div>
    <p class="meta log-foot">IQHome merkt sich die letzten 35 Tage. Was hier steht, wurde nicht geschaltet.</p></section>`;
}

async function load(panel, { older = false } = {}) {
  const state = log(panel);
  const run = (state.run = (state.run || 0) + 1);
  const shown = state.entries || [];
  const message = { type: "iqhome/log", limit: older ? PAGE : Math.min(500, Math.max(PAGE, shown.length)) };
  if (state.filter !== "all") message.kinds = kindsOf(state.filter);
  if (older && shown.length) message.before = shown[shown.length - 1].id;
  try {
    const { entries } = await panel._hass.callWS(message);
    if (run !== state.run) return; // a newer request is on its way
    state.entries = older ? [...shown, ...entries] : entries;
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
.score { display: flex; align-items: center; gap: 22px; }
.score-number { font-size: clamp(34px, 6cqi, 52px); font-weight: 700; letter-spacing: -.04em; color: var(--iq-link); white-space: nowrap; }
.diff { padding: 14px 0; border-top: 1px solid var(--iq-line); }
.section > h2 + .diff { border-top: none; }
.diff-sides { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 8px 0 6px; }
.diff-sides span { padding: 8px 12px; border-radius: 11px; background: var(--iq-soft); font-weight: 600; }
.diff-sides span:last-child { background: var(--iq-tint); }
.diff-sides small { display: block; font-weight: 400; color: var(--iq-muted); }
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
@container panel (max-width: 560px) { .score { align-items: flex-start; flex-direction: column; gap: 6px; } }
`;
