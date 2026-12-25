/* IQHome 0.1.0 · Start: how the house is right now, and why */
import {
  HOUSE, clock, companionState, dateText, dayLabel, escapeHtml, icon, nameOf, sinceText,
} from "./iqhome-utils.js?v=0.1.0";

const PERSON = {
  da: { text: "da", badge: "good" },
  weg: { text: "weg", badge: "" },
  unbekannt: { text: "unbekannt", badge: "warn" },
};

function bannerHtml(st) {
  const house = HOUSE[st.house.state] || HOUSE.zu_hause;
  const old = st.old_state && HOUSE[st.old_state];
  const same = st.old_state === st.house.state;
  const button = st.house.state === "zu_hause"
    ? `<button class="btn" data-button="good_night">${icon("mdi:weather-night")} Gute Nacht</button>`
    : st.house.state === "nacht"
      ? `<button class="btn" data-button="good_morning">${icon("mdi:weather-sunset-up")} Aufgestanden</button>`
      : "";
  return `<section class="banner ${escapeHtml(st.house.state)}">
    <ha-icon class="banner-art" icon="${house.icon}"></ha-icon>
    <div class="banner-label">${icon("mdi:eye-outline")} Liest nur mit, schaltet nichts</div>
    <h1>${st.ready ? escapeHtml(house.name) : "Home Assistant startet noch"}</h1>
    <p>${escapeHtml(sinceText(st.house.since))}${st.house.why ? ` · ${escapeHtml(st.house.why)}` : ""}</p>
    ${st.house.walk_since ? `<p class="banner-line">${icon("mdi:walk")} Kurzer Gang in der Nacht seit ${clock(st.house.walk_since)} Uhr. Der Alarm drinnen würde pausieren.</p>` : ""}
    ${old ? `<p class="banner-line">${icon(same ? "mdi:check-circle-outline" : "mdi:not-equal-variant")} Bisherige Automatik: ${escapeHtml(old.name)}${same ? "" : ", also anders"}</p>` : ""}
    ${button && st.ready ? `<div class="btn-row">${button}</div>` : ""}
  </section>`;
}

/** Without a network name or a router IQHome cannot tell the home WLAN from any other. */
export function needsWifi(person) {
  return (!person.wifi_entity || person.wifi_entity.startsWith("sensor.")) && !person.wifi_names.length && !person.router_ids.length;
}

function setupHtml(st) {
  if (st.config.persons.length) {
    const open = st.config.persons.filter(needsWifi);
    if (!open.length) return "";
    return `<div class="notice warn">${icon("mdi:wifi-alert")}<div>${escapeHtml(open.map((p) => p.name).join(" und "))}: Es fehlt noch der Name eures WLANs. Tippe auf „Aktuelles WLAN übernehmen“, während das Handy zu Hause im WLAN ist.<br>
      <button class="btn btn-sm" data-goto="rules" data-open="persons">Jetzt eintragen</button></div></div>`;
  }
  return `<section class="section">
    <h2>Erste Schritte</h2>
    <p class="meta">IQHome weiß noch nicht, wer bei euch wohnt. Trage die Personen mit ihren Handys ein oder lies fertige Einstellungen ein. Bis dahin gilt das Haus nie als leer.</p>
    <div class="btn-row">
      <button class="btn btn-primary" data-goto="rules" data-open="persons">${icon("mdi:account-plus")} Personen eintragen</button>
      <button class="btn" data-goto="rules" data-open="backup">${icon("mdi:tray-arrow-down")} Einstellungen einlesen</button>
    </div>
  </section>`;
}

function personsHtml(st) {
  if (!st.persons.length && !st.children.length) return "";
  const persons = st.persons.map((person) => {
    const look = PERSON[person.state] || PERSON.unbekannt;
    return `<div class="who">
      <span class="avatar ${escapeHtml(person.state)}">${escapeHtml(person.name.slice(0, 1).toUpperCase())}</span>
      <div><strong>${escapeHtml(person.name)}</strong>
        <div class="meta">${escapeHtml(person.why || "noch keine Zeichen")}</div>
        ${person.conflict ? `<div class="meta conflict">${icon("mdi:alert-outline")} Zeichen widersprechen sich, der Stand bleibt</div>` : ""}
        ${person.since ? `<div class="meta">${escapeHtml(sinceText(person.since))}</div>` : ""}</div>
      <span class="badge ${look.badge}">${look.text}</span></div>`;
  });
  const children = st.children.map((child) => `<div class="who">
      <span class="avatar ${child.asleep ? "schlaeft" : "da"}">${icon(child.asleep ? "mdi:sleep" : "mdi:teddy-bear")}</span>
      <div><strong>${escapeHtml(child.name)}</strong>${child.since ? `<div class="meta">${escapeHtml(sinceText(child.since))}</div>` : ""}</div>
      <span class="badge ${child.asleep ? "info" : ""}">${child.asleep ? "schläft" : "wach"}</span></div>`);
  return `<section class="section"><h2>Wer ist da?</h2>${persons.join("")}${children.join("")}</section>`;
}

function extrasHtml(st, until) {
  const { guest, vacation } = st;
  const running = st.house.state === "urlaub";
  const tomorrow = new Date(Date.now() + 86400000);
  const min = `${tomorrow.getFullYear()}-${String(tomorrow.getMonth() + 1).padStart(2, "0")}-${String(tomorrow.getDate()).padStart(2, "0")}`;
  return `<section class="section"><h2>Besuch und Urlaub</h2>
    <button class="switch-row" role="switch" aria-checked="${guest.manual}" data-guest ${st.ready ? "" : "disabled"}>
      <span>${icon("mdi:account-group")} <strong>Besuch ist da</strong>
        <span class="meta block">${guest.signal ? "Euer Sensor meldet gerade Besuch" : guest.on ? escapeHtml(sinceText(guest.since)) : "Mit Besuch gilt das Haus nie als leer"}</span></span>
    </button>
    <div class="vacation">
      ${icon("mdi:palm-tree")}
      <div><strong>${running ? "Urlaub läuft" : vacation.planned ? "Urlaub eingetragen" : "Urlaub"}</strong>
        <div class="meta">${vacation.planned
          ? `${running ? "" : "Beginnt, sobald alle weg sind. "}${vacation.until ? `Rückkehr am ${dateText(vacation.until)}` : "Endet, wenn der Erste heimkommt"}`
          : running
            ? "Von allein erkannt. Endet, wenn der Erste heimkommt."
            : `Beginnt von allein, wenn um ${escapeHtml(st.config.rules.vacation_time)} Uhr alle über ${Number(st.config.rules.vacation_km)} km weg sind.`}</div>
        ${vacation.planned || running
          ? `<div class="btn-row"><button class="btn btn-sm" data-vacation="off">${running ? "Urlaub beenden" : "Doch kein Urlaub"}</button></div>`
          : `<div class="vacation-form"><label class="field">Rückkehr am (freiwillig)<input type="date" id="vacation-until" min="${min}" value="${escapeHtml(until)}"></label>
             <button class="btn" data-vacation="on" ${st.ready ? "" : "disabled"}>Eintragen</button></div>`}
      </div>
    </div></section>`;
}

export function companionHtml(item) {
  const state = companionState(item.domain, item.state);
  const badge = !item.installed
    ? '<span class="badge">nicht installiert</span>'
    : !item.loaded
      ? '<span class="badge warn">nicht geladen</span>'
      : item.new_version
        ? `<span class="badge info">Update ${escapeHtml(item.new_version)}</span>`
        : '<span class="badge good">aktuell</span>';
  const body = `<span class="box-icon">${icon(item.icon)}</span>
    <span class="box-title"><strong>${escapeHtml(item.name)}</strong>
      <span class="meta">${item.installed ? escapeHtml([item.version && `Version ${item.version}`, state].filter(Boolean).join(" · ")) : "Eigene Integration, einzeln installierbar"}</span></span>
    ${badge}`;
  return item.path
    ? `<button class="section companion" data-path="${escapeHtml(item.path)}">${body}</button>`
    : `<a class="section companion" href="${escapeHtml(item.url)}" target="_blank" rel="noreferrer">${body}</a>`;
}

/** The steps IQHome would have taken. */
export function stepsHtml(entry, name) {
  const steps = (entry.steps || []).map((step) => {
    const devices = step.entities.map((id) => escapeHtml(name(id)));
    const missing = step.missing.map((id) => escapeHtml(name(id)));
    return `<li><strong>${escapeHtml(step.group)}:</strong> ${escapeHtml(step.text)}
      ${devices.length ? `<span class="meta">${devices.join(", ")}</span>` : ""}
      ${missing.length ? `<span class="meta missing">nicht erreichbar: ${missing.join(", ")}</span>` : ""}</li>`;
  });
  const hints = (entry.hints || []).map((hint) => `<li class="hint">${icon("mdi:alert-outline")} ${escapeHtml(hint)}</li>`);
  return steps.length || hints.length ? `<ul class="steps">${hints.join("")}${steps.join("")}</ul>` : "";
}

function lastChangeHtml(st, name) {
  const entry = st.last_change;
  if (!entry) return "";
  const steps = stepsHtml(entry, name);
  return `<section class="section"><h2>Letzte Änderung</h2>
    <p class="meta">${dayLabel(entry.ts)}, ${clock(entry.ts)} Uhr · ${escapeHtml(entry.text)}${entry.why ? ` · ${escapeHtml(entry.why)}` : ""}</p>
    ${steps ? `<p class="would">Das hätte IQHome getan:</p>${steps}` : '<p class="would">IQHome hätte hier nichts geschaltet.</p>'}</section>`;
}

export function renderStart(panel) {
  const st = panel._state;
  const name = (id) => nameOf(panel._hass, id);
  return `${bannerHtml(st)}${setupHtml(st)}
    <div class="grid">${personsHtml(st)}${extrasHtml(st, panel._until || "")}</div>
    <div class="grid">${st.companions.map(companionHtml).join("")}</div>
    ${lastChangeHtml(st, name)}`;
}

export function bindStart(panel, root) {
  root.querySelectorAll("[data-button]").forEach((el) =>
    el.addEventListener("click", () => panel._press({ button: el.dataset.button })));
  root.querySelector("[data-guest]")?.addEventListener("click", () =>
    panel._press({ button: "guest", on: !panel._state.guest.manual }));
  root.querySelector("[data-vacation]")?.addEventListener("click", (event) => {
    const on = event.currentTarget.dataset.vacation === "on";
    panel._press({ button: "vacation", on, until: on ? panel._until || "" : "" });
    panel._until = "";
  });
  // Remembered in the panel: a live update draws the field again.
  root.querySelector("#vacation-until")?.addEventListener("input", (event) => {
    panel._until = event.target.value;
  });
  root.querySelectorAll("[data-path]").forEach((el) =>
    el.addEventListener("click", () => panel._navigate(el.dataset.path)));
}

export const START_CSS = `
.banner {
  position: relative; isolation: isolate; overflow: hidden; color: white; border-radius: 22px;
  padding: 26px 32px; margin-bottom: 16px; min-height: 190px;
  display: flex; flex-direction: column; justify-content: center; align-items: flex-start;
  background: linear-gradient(120deg, #17305f, #2a5fb4 62%, #6a9cf0);
}
.banner.nacht { background: linear-gradient(120deg, #0b1026, #1d2557 62%, #4b4f9c); }
.banner.abwesend { background: linear-gradient(120deg, #1d2733, #3b4d63 62%, #7e93ab); }
.banner.urlaub { background: linear-gradient(120deg, #073b46, #0d7480 62%, #45b8a5); }
.banner-art { position: absolute; z-index: -1; right: 3%; top: 50%; transform: translateY(-50%); --mdc-icon-size: 170px; opacity: .2; }
.banner-label { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; padding: 4px 11px 4px 8px; border-radius: 99px; background: #ffffff24; }
.banner-label ha-icon { --mdc-icon-size: 16px; }
.banner h1 { font-size: clamp(30px, 4cqi, 42px); line-height: 1.14; letter-spacing: -.035em; font-weight: 600; margin: 12px 0 6px; }
.banner p { color: #e5edfb; }
.banner-line { display: flex; align-items: flex-start; gap: 6px; margin-top: 6px; }
.banner .btn { color: white; background: #ffffff1f; border-color: #ffffff5c; }
.banner .btn:hover { background: #ffffff38; }
.who { display: flex; align-items: center; gap: 12px; padding: 11px 0; border-top: 1px solid var(--iq-line); }
.section > h2 + .who { border-top: none; }
.who > div { flex: 1; min-width: 0; }
.avatar { display: grid; place-items: center; flex: none; width: 42px; height: 42px; border-radius: 50%; font-size: 17px; font-weight: 700; background: var(--iq-soft); color: var(--iq-muted); }
.avatar.da { background: color-mix(in srgb, #10b981 18%, var(--iq-surface)); color: var(--iq-good); }
.avatar.schlaeft { background: var(--iq-tint); color: var(--iq-link); }
.conflict, .hint { color: var(--iq-warn); }
.conflict ha-icon, .hint ha-icon { --mdc-icon-size: 15px; }
.block { display: block; }
.switch-row ha-icon { vertical-align: -4px; margin-right: 6px; color: var(--iq-link); }
.switch-row .block { padding-left: 29px; }
.section > h2 + .switch-row { margin-top: 8px; }
.vacation { display: flex; gap: 10px; margin-top: 14px; padding-top: 16px; border-top: 1px solid var(--iq-line); }
.vacation > ha-icon { color: var(--iq-link); }
.vacation > div { flex: 1; min-width: 0; }
.vacation-form { display: flex; gap: 8px; align-items: flex-end; margin-top: 10px; }
.vacation-form .field { flex: 1; }
.companion { display: flex; align-items: center; gap: 12px; text-align: left; text-decoration: none; color: inherit; width: 100%; }
.companion:hover { border-color: var(--iq-link); }
.companion .meta { display: block; }
.would { margin-top: 10px; font-weight: 600; }
.steps { margin: 8px 0 0; padding: 0; list-style: none; display: grid; gap: 7px; }
.steps .meta { display: block; }
.missing { color: var(--iq-warn); }
@container panel (max-width: 760px) {
  .banner { padding: 20px; border-radius: 18px; min-height: 0; }
  .banner-art { --mdc-icon-size: 120px; right: -10px; top: 38%; }
}
`;
