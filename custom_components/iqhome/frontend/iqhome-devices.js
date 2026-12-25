/* IQHome 0.1.0 · Geräte: what goes off when, and how it comes back */
import { box, entityList, field, selectField } from "./iqhome-form.js?v=0.1.0";
import {
  ACTIONS, DEVICE_DOMAINS, PLANNED, RETURNS, escapeHtml, icon, options, stateText, unassigned,
} from "./iqhome-utils.js?v=0.1.0";

const SHOWN = 30;

export function groupMeta(group) {
  const count = group.entities.length;
  const devices = count === 1 ? "1 Gerät" : count ? `${count} Geräte` : "noch keine Geräte";
  const actions = Object.entries(PLANNED).map(([state, name]) => `${name}: ${ACTIONS[group.actions[state]] || "?"}`);
  const same = new Set(Object.values(group.actions)).size === 1;
  return `${devices} · ${same ? ACTIONS[group.actions.abwesend] : actions.join(" · ")}`;
}

const PICK = [...DEVICE_DOMAINS, "input_boolean", "binary_sensor"];

function groupBody(panel, group, index) {
  // Some devices only have a sensor that says "läuft". Enough to report them.
  const domains = Object.values(group.actions).includes("notify") ? [...PICK, "sensor"] : PICK;
  const at = `groups.${index}`;
  return `<div class="form-grid">
      ${Object.entries(PLANNED).map(([state, name]) => selectField(name, `${at}.actions.${state}`, ACTIONS, group.actions[state])).join("")}
      ${selectField("Wieder an", `${at}.returns`, RETURNS, group.returns)}
    </div>
    <h4>Geräte</h4>
    ${entityList(panel, `${at}.entities`, domains, "Gerät suchen")}
    <h4>Name und Notiz</h4>
    <div class="form-grid">
      ${field("Name", `${at}.name`, group.name)}
      ${field("Symbol", `${at}.icon`, group.icon, { attrs: 'autocapitalize="off"' })}
      ${field("Notiz", `${at}.note`, group.note)}
    </div>
    <div class="btn-row"><button class="btn btn-sm btn-danger" data-remove="${at}">${icon("mdi:delete-outline")} Gruppe entfernen</button></div>`;
}

function restHtml(panel) {
  const all = unassigned(panel._hass, panel._draft.groups);
  const words = (panel._restQuery || "").toLowerCase().split(/\s+/).filter(Boolean);
  const hits = all.filter(({ id, name }) => words.every((word) => `${name} ${id}`.toLowerCase().includes(word)));
  const shown = hits.slice(0, panel._restShown || SHOWN);
  const groups = { "": "Gruppe wählen", ...Object.fromEntries(panel._draft.groups.map((group) => [group.id, group.name])) };
  const rows = shown.map(({ id, name }) => `<div class="entity rest"><span>${escapeHtml(name)}<small>${escapeHtml(id)} · ${escapeHtml(stateText(panel._hass, id))}</small></span>
    <select data-assign="${escapeHtml(id)}" aria-label="Gruppe für ${escapeHtml(name)}">${options(groups, "")}</select></div>`);
  return { count: all.length, html: `${rows.join("") || `<div class="empty">${icon("mdi:check-all")} ${all.length ? "Nichts gefunden" : "Alle Geräte sind eingeteilt"}</div>`}
    ${hits.length > shown.length ? `<button class="btn" id="rest-more">Weitere anzeigen (noch ${hits.length - shown.length})</button>` : ""}` };
}

export function renderDevices(panel) {
  const { groups } = panel._draft;
  const rest = restHtml(panel);
  return `<div class="notice">${icon("mdi:information-outline")}<div>Hier legst du fest, was IQHome später mit den Geräten tut. In dieser Version steht es nur im Protokoll, geschaltet wird nichts.</div></div>
    ${groups.map((group, index) => box(panel, `group-${group.id}`, {
      icon: group.icon, title: group.name, meta: escapeHtml(groupMeta(group)), body: () => groupBody(panel, group, index),
    })).join("")}
    <button class="btn" data-new="groups">${icon("mdi:plus")} Neue Gruppe</button>
    <section class="section rest-section"><div class="page-head"><h2>Noch nicht eingeteilt <span class="badge" id="rest-count">${rest.count}</span></h2></div>
      <p class="meta">Diese Geräte rührt IQHome auch später nicht an, bis du sie einteilst.</p>
      <label class="search">${icon("mdi:magnify")}<input id="rest-search" type="search" placeholder="Gerät suchen" aria-label="Nicht eingeteilte Geräte durchsuchen" value="${escapeHtml(panel._restQuery || "")}"></label>
      <div id="rest-list" class="entities">${rest.html}</div></section>`;
}

export function bindDevices(panel, root) {
  const list = root.querySelector("#rest-list");
  const draw = () => {
    list.innerHTML = restHtml(panel).html;
    bindRest();
  };
  const bindRest = () => {
    list.querySelectorAll("[data-assign]").forEach((el) =>
      el.addEventListener("change", () => {
        panel._draft.groups.find((group) => group.id === el.value)?.entities.push(el.dataset.assign);
        panel._changed(true);
      }));
    list.querySelector("#rest-more")?.addEventListener("click", () => {
      panel._restShown = (panel._restShown || SHOWN) + 100;
      draw();
    });
  };
  root.querySelector("#rest-search").addEventListener("input", (event) => {
    panel._restQuery = event.target.value;
    panel._restShown = SHOWN;
    draw();
  });
  bindRest();
}

export const DEVICES_CSS = `
.rest-section { margin-top: 20px; }
.rest-section .search { margin: 12px 0 10px; }
.entity.rest { padding-right: 6px; }
.entity.rest select { width: min(46%, 230px); background: var(--iq-surface); min-height: 38px; padding: 6px 8px; font-size: 13px; }
#rest-more { margin-top: 8px; }
`;
