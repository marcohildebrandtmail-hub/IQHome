/* IQHome 0.2.0 · Start: how the house is right now, and why */
import {
  HOUSE, PLACES, clock, companionState, dateText, dayLabel, escapeHtml, icon, joinNames, nameOf,
  shortList, sinceText,
} from "./iqhome-utils.js?v=0.2.0";

function bannerHtml(st) {
  const house = HOUSE[st.house.state] || HOUSE.zu_hause;
  const old = HOUSE[st.old_states.house];
  const same = st.old_states.house === st.house.state;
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

/** Nothing at all could tell IQHome where this person is. */
export function withoutSigns(person, settings) {
  return !person.phones.length && !person.trackers && !settings?.macs.length
    && !settings?.network_signs.length && !settings?.here_signs.length;
}

const notice = (name, html, look = "") => `<div class="notice ${look}">${icon(name)}<div>${html}</div></div>`;

function setupHtml(st) {
  const { config, found } = st;
  if (!config.persons.length) {
    return `<section class="section">
      <h2>Erste Schritte</h2>
      <p class="meta">IQHome weiß noch nicht, wer bei euch wohnt. Trage die Personen mit ihren Handys ein oder lies fertige Einstellungen ein. Bis dahin gilt das Haus nie als leer.</p>
      <div class="btn-row">
        <button class="btn btn-primary" data-goto="rules" data-open="persons">${icon("mdi:account-plus")} Personen eintragen</button>
        <button class="btn" data-goto="rules" data-open="backup">${icon("mdi:tray-arrow-down")} Einstellungen einlesen</button>
      </div>
    </section>`;
  }
  const out = [];
  const settings = Object.fromEntries(config.persons.map((person) => [person.id, person]));
  const blind = st.persons.filter((person) => withoutSigns(person, settings[person.id]));
  if (blind.length) {
    out.push(notice("mdi:cellphone-remove", `${escapeHtml(joinNames(blind.map((p) => p.name)))}: Es ist noch kein Handy gewählt. So weiß IQHome nie, wo ihr seid.<br>
      <button class="btn btn-sm" data-goto="rules" data-open="persons">Handy wählen</button>`, "warn"));
  }
  const missing = st.persons.flatMap((person) => person.phones.slice(0, 1)
    .filter((phone) => phone.missing.length)
    .map((phone) => `<strong>${escapeHtml(phone.name)}</strong> (${escapeHtml(person.name)}): ${escapeHtml(phone.missing.join(", "))}`));
  if (missing.length) {
    out.push(notice("mdi:cellphone-cog", `Diese Sensoren sind in der App noch aus. Mit ihnen erkennt IQHome genauer, wo ihr seid.<br>${missing.join("<br>")}
      <div class="meta">Am Handy in der Home-Assistant-App: Einstellungen, Companion App, Sensoren verwalten.</div>`));
  }
  if (!config.house.wifi_names.length && !config.house.router_ids.length && !found.wifi_names.length && !found.routers) {
    out.push(notice("mdi:wifi-star", "IQHome lernt noch euer WLAN. Das dauert etwa eine Stunde, in der ein Handy zu Hause ist."));
  }
  return out.join("");
}

function evidenceHtml(person) {
  const look = (good) => (good === true ? "good" : good === false ? "against" : "");
  const icons = { wifi: "mdi:wifi", lan: "mdi:router-wireless", position: "mdi:map-marker", car: "mdi:car", here: "mdi:door" };
  if (!person.evidence.length) return '<p class="meta">Zurzeit meldet sich kein Zeichen.</p>';
  return `<div class="signs">${person.evidence.map((item) =>
    `<span class="sign-chip ${look(item.good)}">${icon(icons[item.kind] || "mdi:information-outline")}${escapeHtml(item.text)}</span>`).join("")}</div>`;
}

export function personHtml(panel, person) {
  const look = PLACES[person.place] || PLACES[person.state === "da" ? "im_haus" : "unbekannt"];
  const key = `who-${person.id}`;
  const open = panel._open?.has(key);
  const there = person.state === "da";
  return `<div class="who-box"><button class="who" data-who="${escapeHtml(key)}" aria-expanded="${Boolean(open)}">
      <span class="avatar ${escapeHtml(person.state)}">${escapeHtml(person.name.slice(0, 1).toUpperCase())}</span>
      <span class="who-text"><strong>${escapeHtml(person.name)}</strong>
        <span class="meta">${escapeHtml(person.why || "noch keine Zeichen")}</span>
        ${person.odd ? `<span class="meta conflict">${icon("mdi:alert-outline")} ${escapeHtml(person.odd)}</span>` : ""}
        ${person.since ? `<span class="meta">${escapeHtml(sinceText(person.since))}</span>` : ""}</span>
      <span class="badge ${look.badge}">${look.text}</span></button>
    ${open ? `<div class="who-more">${evidenceHtml(person)}
      <button class="btn btn-sm" data-correct="${escapeHtml(person.id)}" data-on="${!there}">Stimmt nicht, ${escapeHtml(person.name)} ist ${there ? "weg" : "da"}</button></div>` : ""}</div>`;
}

function personsHtml(panel) {
  const st = panel._state;
  if (!st.persons.length && !st.children.length) return "";
  const children = st.children.map((child) => `<div class="who">
      <span class="avatar ${child.asleep ? "schlaeft" : "da"}">${icon(child.asleep ? "mdi:sleep" : "mdi:teddy-bear")}</span>
      <span class="who-text"><strong>${escapeHtml(child.name)}</strong>${child.since ? `<span class="meta">${escapeHtml(sinceText(child.since))}</span>` : ""}</span>
      <span class="badge ${child.asleep ? "info" : ""}">${child.asleep ? "schläft" : "wach"}</span></div>`);
  return `<section class="section"><h2>Wer ist da?</h2>${st.persons.map((person) => personHtml(panel, person)).join("")}${children.join("")}</section>`;
}

const isoDay = (offset) => {
  const day = new Date(Date.now() + offset * 86400000);
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
};

/** One line about „Besuch“: who, since when, and when it ends. */
export function guestText(st) {
  const { guest } = st;
  if (guest.on) return `${guest.why || "Besuch ist da"}, ${sinceText(guest.since)}`;
  if (guest.manual) return "Zählt erst, wenn jemand ins Haus kommt. Ihr seid gerade alle weg.";
  return "Mit Besuch gilt das Haus nicht als leer.";
}

function guestHtml(panel) {
  const st = panel._state;
  const { guest } = st;
  const away = ["abwesend", "urlaub"].includes(st.house.state);
  const known = st.guests.filter((person) => person.state === "da");
  const others = st.guests.filter((person) => person.state !== "da").map((person) => person.name);
  const ask = panel._askGuest && !guest.manual;
  return `<div class="switch-row"><div>${icon("mdi:account-group")} <strong>Besuch von Hand</strong>
        <div class="meta indent">${escapeHtml(guestText(st))}</div></div>
      <button class="switch" role="switch" aria-checked="${guest.manual}" aria-label="Besuch von Hand" data-guest="${guest.manual ? "off" : away ? "ask" : "on"}" ${st.ready ? "" : "disabled"}></button>
    </div>
    ${ask ? notice("mdi:help-circle-outline", `Ihr seid gerade alle weg. Kommt wirklich Besuch ins Haus?
      <div class="btn-row"><button class="btn btn-sm" data-guest="on">Ja, Besuch kommt</button><button class="btn btn-sm btn-primary" data-guest="no">Nein</button></div>`, "warn") : ""}
    ${guest.manual ? `<div class="vacation-form indent"><label class="field">Endet von selbst: ${escapeHtml(`${dayLabel(guest.until)}, ${clock(guest.until)} Uhr`)}. Länger bis:
        <input type="date" id="guest-until" min="${isoDay(0)}" value=""></label></div>` : ""}
    ${known.length ? `<div class="known">${known.map((person) => personHtml(panel, person)).join("")}</div>` : ""}
    ${others.length ? `<p class="meta indent known-away">Bekannt, aber nicht da: ${escapeHtml(joinNames(others))}</p>` : ""}`;
}

function extrasHtml(panel) {
  const st = panel._state;
  const { vacation } = st;
  const running = st.house.state === "urlaub";
  return `<section class="section"><h2>Besuch und Urlaub</h2>${guestHtml(panel)}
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
          : `<div class="vacation-form"><label class="field">Rückkehr am (freiwillig)<input type="date" id="vacation-until" min="${isoDay(1)}" value="${escapeHtml(panel._until || "")}"></label>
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
    const devices = step.entities.map(name);
    const missing = step.missing.map(name);
    return `<li><strong>${escapeHtml(step.group)}:</strong> ${escapeHtml(step.text)}
      ${devices.length ? `<span class="meta">${escapeHtml(shortList(devices, 12))}</span>` : ""}
      ${missing.length ? `<span class="meta missing">nicht erreichbar: ${escapeHtml(shortList(missing))}</span>` : ""}</li>`;
  });
  const hints = (entry.hints || []).map((hint) => `<li class="hint">${icon("mdi:alert-outline")} ${escapeHtml(hint)}</li>`);
  return steps.length || hints.length ? `<ul class="steps">${hints.join("")}${steps.join("")}</ul>` : "";
}

/** What the automations of today really switched, and when. */
export function realHtml(devices, name) {
  const rows = (devices || []).map((group) => {
    const done = group.items.filter((item) => item.ts).sort((a, b) => a.ts - b.ts);
    const open = group.items.filter((item) => !item.ts).map((item) => name(item.id));
    const sources = [...new Set(done.map((item) => item.by))];
    const first = done[0]?.ts;
    const last = done[done.length - 1]?.ts;
    const when = clock(first) === clock(last) ? `um ${clock(first)} Uhr` : `von ${clock(first)} bis ${clock(last)} Uhr`;
    return `<li><strong>${escapeHtml(group.group)}:</strong>
      ${done.length ? `${done.length} von ${group.items.length} ${when}<span class="meta">durch ${escapeHtml(shortList(sources, 3))}</span>` : "bisher nichts geschaltet"}
      ${open.length && done.length ? `<span class="meta missing">nicht geschaltet: ${escapeHtml(shortList(open))}</span>` : ""}</li>`;
  });
  return rows.length ? `<ul class="steps">${rows.join("")}</ul>` : "";
}

function lastChangeHtml(st, name) {
  const entry = st.last_change;
  if (!entry) return "";
  const steps = stepsHtml(entry, name);
  return `<section class="section"><h2>Letzte Änderung</h2>
    <p class="meta">${dayLabel(entry.ts)}, ${clock(entry.ts)} Uhr · ${escapeHtml(entry.text)}${entry.why ? ` · ${escapeHtml(entry.why)}` : ""}</p>
    ${steps ? `<p class="would">Das hätte IQHome getan:</p>${steps}` : '<p class="would">IQHome hätte hier nichts geschaltet.</p>'}
    ${entry.real?.length ? `<p class="would">Das ist wirklich passiert:</p>${realHtml(entry.real, name)}` : ""}</section>`;
}

export function renderStart(panel) {
  const st = panel._state;
  const name = (id) => nameOf(panel._hass, id);
  return `${bannerHtml(st)}${setupHtml(st)}
    <div class="grid">${personsHtml(panel)}${extrasHtml(panel)}</div>
    <div class="grid">${st.companions.map(companionHtml).join("")}</div>
    ${lastChangeHtml(st, name)}`;
}

export function bindStart(panel, root) {
  root.querySelectorAll("[data-button]").forEach((el) =>
    el.addEventListener("click", () => panel._press({ button: el.dataset.button })));
  root.querySelectorAll("[data-who]").forEach((el) =>
    el.addEventListener("click", () => {
      const key = el.dataset.who;
      if (!panel._open.delete(key)) panel._open.add(key);
      panel._render();
    }));
  root.querySelectorAll("[data-correct]").forEach((el) =>
    el.addEventListener("click", () =>
      panel._press({ button: "person", person: el.dataset.correct, on: el.dataset.on === "true" })));
  root.querySelectorAll("[data-guest]").forEach((el) =>
    el.addEventListener("click", () => {
      const wish = el.dataset.guest;
      panel._askGuest = wish === "ask" && !panel._askGuest;
      if (wish === "on" || wish === "off") panel._press({ button: "guest", on: wish === "on" });
      else panel._render();
    }));
  root.querySelector("#guest-until")?.addEventListener("change", (event) => {
    if (event.target.value) panel._press({ button: "guest", on: true, until: event.target.value });
  });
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
.who { display: flex; align-items: center; gap: 12px; width: 100%; padding: 11px 0; border: none; border-top: 1px solid var(--iq-line); background: none; text-align: left; }
.section > h2 + .who, .section > h2 + .who-box .who { border-top: none; }
.who-text { flex: 1; min-width: 0; }
.who-text strong, .who-text .meta { display: block; }
.who-more { padding: 0 0 14px 54px; }
.signs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.sign-chip { display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; border-radius: 99px; background: var(--iq-soft); font-size: 12.5px; }
.sign-chip ha-icon { --mdc-icon-size: 15px; }
.sign-chip.good { background: color-mix(in srgb, #10b981 14%, var(--iq-surface)); color: var(--iq-good); }
.sign-chip.against { background: color-mix(in srgb, #f59e0b 14%, var(--iq-surface)); color: var(--iq-warn); }
.avatar { display: grid; place-items: center; flex: none; width: 42px; height: 42px; border-radius: 50%; font-size: 17px; font-weight: 700; background: var(--iq-soft); color: var(--iq-muted); }
.avatar.da { background: color-mix(in srgb, #10b981 18%, var(--iq-surface)); color: var(--iq-good); }
.avatar.schlaeft { background: var(--iq-tint); color: var(--iq-link); }
.conflict, .hint { color: var(--iq-warn); }
.conflict ha-icon, .hint ha-icon { --mdc-icon-size: 15px; }
.switch-row ha-icon { vertical-align: -4px; margin-right: 6px; color: var(--iq-link); }
.indent { padding-left: 29px; }
.known { margin-top: 6px; }
.known-away { margin-top: 10px; }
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
