/* IQHome · Start: how the house is right now, and why */
import {
  HOUSE, PLACES, clock, companionState, dayLabel, escapeHtml, icon, joinNames, nameOf,
  shortList, sinceText,
} from "./iqhome-utils.js";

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
    <div class="banner-label">${icon("mdi:eye-outline")} Hauszustand nur zum Vergleich · IQHome schaltet nicht automatisch</div>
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
  if (blind.length && st.ready) {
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
  for (const [index, name] of found.wifi_questions.entries()) {
    out.push(notice("mdi:wifi-star", `Ist „${escapeHtml(name)}“ euer WLAN? Ein Handy war damit am Haus verbunden.
      <div class="btn-row"><button class="btn btn-sm btn-primary" data-wifi="${index}" data-ours="true">Ja, unseres</button><button class="btn btn-sm" data-wifi="${index}" data-ours="false">Nein</button></div>`));
  }
  if (!config.house.wifi_names.length && !config.house.router_ids.length && !found.wifi_questions.length) {
    out.push(notice("mdi:wifi-star", "IQHome kennt euer WLAN noch nicht. War ein Handy 10 Minuten damit am Haus verbunden, fragt IQHome hier nach."));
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
      <span class="who-text"><span class="who-name"><strong>${escapeHtml(person.name)}</strong>${person.device
    ? `<span class="who-device">${icon("mdi:cellphone")}${escapeHtml(person.device)}</span>` : ""}</span>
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

const today = () => {
  const day = new Date();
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
  const others = st.guests.filter((person) => person.state !== "da")
    .map((person) => (person.device ? `${person.name} (${person.device})` : person.name));
  const ask = panel._askGuest && !guest.manual;
  return `<div class="switch-row"><div>${icon("mdi:account-group")} <strong>Besuch von Hand</strong>
        <div class="meta indent">${escapeHtml(guestText(st))}</div></div>
      <button class="switch" role="switch" aria-checked="${guest.manual}" aria-label="Besuch von Hand" data-guest="${guest.manual ? "off" : away ? "ask" : "on"}" ${st.ready ? "" : "disabled"}></button>
    </div>
    ${ask ? notice("mdi:help-circle-outline", `Ihr seid gerade alle weg. Kommt wirklich Besuch ins Haus?
      <div class="btn-row"><button class="btn btn-sm" data-guest="on">Ja, Besuch kommt</button><button class="btn btn-sm btn-primary" data-guest="no">Nein</button></div>`, "warn") : ""}
    ${guest.manual ? `<div class="date-form indent"><label class="field">Endet von selbst: ${escapeHtml(`${dayLabel(guest.until)}, ${clock(guest.until)} Uhr`)}. Länger bis:
        <input type="date" id="guest-until" min="${today()}" value=""></label></div>` : ""}
    ${known.length ? `<div class="known">${known.map((person) => personHtml(panel, person)).join("")}</div>` : ""}
    ${others.length ? `<p class="meta indent known-away">Bekannt, aber nicht da: ${escapeHtml(joinNames(others))}</p>` : ""}`;
}

function extrasHtml(panel) {
  const st = panel._state;
  const running = st.house.state === "urlaub";
  return `<section class="section"><h2>Besuch und Urlaub</h2>${guestHtml(panel)}
    <div class="vacation">
      ${icon("mdi:palm-tree")}
      <div><strong>${running ? "Urlaub läuft" : "Urlaub"}</strong>
        <div class="meta">${running
          ? "Von allein erkannt. Endet, wenn der Erste heimkommt."
          : `Beginnt von allein, wenn um ${escapeHtml(st.config.rules.vacation_time)} Uhr alle über ${Number(st.config.rules.vacation_km)} km weg sind.`}</div>
        ${running ? '<div class="btn-row"><button class="btn btn-sm" id="end-vacation">Urlaub beenden</button></div>' : ""}
      </div>
    </div></section>`;
}

function formatTimer(seconds) {
  const s = Math.max(0, Math.ceil(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${String(m).padStart(2, "0")}:${sec}`;
}

function lightChipText(room, nowSec) {
  if (room.source === "switch") return "Schalter";
  if (room.source === "contact") return "Kontakt";
  if (room.source === "mode") return "Modus";
  if (room.source === "scene") return "Szene";
  if (room.source === "motion") {
    if (room.motion) return "Automatik";
    if (Number.isFinite(room.off_at)) return formatTimer(room.off_at - nowSec);
  }
  return "An";
}

function iqlightCockpitHtml(item, nowSec) {
  const live = item.live;
  const enabled = live.enabled !== false;
  const canActivate = Boolean(live.can_activate ?? enabled);
  const lit = live.lit_rooms || [];
  const base = live.base_rooms || [];
  const roomChips = [
    ...lit.map((r) => {
      const hasCountdown = r.source === "motion" && !r.motion && Number.isFinite(r.off_at);
      const detail = escapeHtml(lightChipText(r, nowSec));
      return `<span class="sign-chip good">${icon("mdi:lightbulb-on")}${escapeHtml(r.name)} · <span${hasCountdown ? ` data-until="${Number(r.off_at)}"` : ""}>${detail}</span></span>`;
    }),
    ...(base.length ? [`<span class="sign-chip">${icon("mdi:weather-night")}Grundlicht: ${escapeHtml(shortList(base, 3))}</span>`] : []),
  ];
  return `<div class="comp-live">
    <div class="comp-bar">
      <button type="button" class="btn btn-sm ${enabled ? "btn-primary" : ""}" data-iqlight-enabled="${!enabled}"
        role="switch" aria-checked="${enabled}" aria-label="IQLight-Hauptschalter" title="Hauptschalter ${enabled ? "ausschalten" : "einschalten"}">
        ${icon(enabled ? "mdi:power" : "mdi:pause-circle-outline")} Hauptschalter ${enabled ? "an" : "aus"}
      </button>
      ${live.lights_on > 0 ? `<button type="button" class="btn btn-sm" data-iqlight-all="false">${icon("mdi:lightbulb-off-outline")} Alle aus (${Number(live.lights_on)})</button>` : ""}
    </div>
    ${roomChips.length ? `<div class="signs comp-rooms">${roomChips.join("")}</div>` : '<p class="meta comp-empty">Gerade ist in keinem Raum Licht an.</p>'}
    ${(live.profiles || []).length ? `<div class="comp-modes">${live.profiles.map((p) => {
      const active = p.id === live.active_profile_id;
      return `<button type="button" class="comp-mode ${active ? "active" : ""}" data-iqlight-profile="${escapeHtml(p.id)}" aria-pressed="${active}" ${canActivate ? "" : "disabled"}>
        ${icon(p.icon)}<span>${escapeHtml(p.name)}</span></button>`;
    }).join("")}</div>` : ""}
  </div>`;
}

// A PIN authorizes exactly the selected action in the state in which it was requested.
function alarmContext(live) {
  if (!live || typeof live.active !== "boolean") return null;
  return JSON.stringify([live.active, live.profile_id, live.pin_required, live.alarm,
    live.arming_until, live.pending_until, live.profiles?.map((p) => [p.id, p.reactions_enabled])]);
}

function alarmStatus(live, nowSec) {
  if (live.alarm) return "Alarm ausgelöst";
  const timer = (until) => `<span data-until="${until}">${formatTimer(until - nowSec)}</span>`;
  if (Number.isFinite(live.pending_until)) return `Alarmprüfung läuft · ${timer(live.pending_until)}`;
  if (Number.isFinite(live.arming_until)) return `Scharfschaltung läuft · ${timer(live.arming_until)}`;
  if (live.active === false) return "Anlage aus · Live-Beobachtung aktiv";
  if (!live.active || !live.profile_id) return "Alarmstatus unklar · In IQAlarm prüfen";
  const stage = live.stage_name ? ` · ${live.stage_name} (LVL ${Number(live.level || 0)})` : "";
  return escapeHtml(`Scharf: ${live.profile_name || live.profile_id}${stage}`);
}

function iqalarmCockpitHtml(item, panel, nowSec) {
  const live = item.live;
  const pendingPin = panel?._alarmPinTarget;
  const locked = !alarmContext(live) || Boolean(pendingPin);
  const changing = live.alarm || Number.isFinite(live.pending_until) || Number.isFinite(live.arming_until);
  return `<div class="comp-live">
    <p class="meta comp-status" role="status">${alarmStatus(live, nowSec)}${live.active === true && live.warnings > 0 ? ` · <span class="conflict">${Number(live.warnings)} ${live.warnings === 1 ? "Fensterhinweis" : "Fensterhinweise"}</span>` : ""}</p>
    <div class="comp-modes">
      <button type="button" class="comp-mode ${live.active === false && !changing ? "active" : ""}" data-iqalarm-disarm="true" aria-pressed="${live.active === false && !changing}" ${locked || !live.active ? "disabled" : ""}>
        ${icon("mdi:shield-off-outline")}<span>Aus</span></button>
      ${(live.profiles || []).map((p) => {
        const selected = live.profile_id === p.id;
        const disabled = locked || selected || changing || (live.active && (!live.profile_id || p.reactions_enabled === false));
        return `<button type="button" class="comp-mode ${selected ? "active" : ""}" data-iqalarm-profile="${escapeHtml(p.id)}" aria-pressed="${selected}" ${disabled ? "disabled" : ""}>
          ${icon(p.icon)}<span>${escapeHtml(p.name)}</span></button>`;
      }).join("")}
    </div>
    ${pendingPin ? `<form class="comp-pin" id="iqalarm-pin-form">
      <label for="iqalarm-pin">${pendingPin.disarm ? "Anlage entschärfen" : `Profil wechseln zu „${escapeHtml(pendingPin.name)}“`}</label>
      <input id="iqalarm-pin" type="password" inputmode="numeric" placeholder="IQAlarm-PIN eingeben" aria-label="IQAlarm-PIN" autocomplete="off" required>
      <button type="submit" class="btn btn-sm btn-primary">Bestätigen</button>
      <button type="button" class="btn btn-sm" id="iqalarm-pin-cancel">Abbrechen</button>
    </form>` : ""}
  </div>`;
}

export function companionHtml(item, panel = null, nowSec = Date.now() / 1000) {
  const state = item.live ? "" : companionState(item.domain, item.state);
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
  if (!item.live) {
    return item.path
      ? `<button class="section companion" data-path="${escapeHtml(item.path)}">${body}</button>`
      : `<a class="section companion" href="${escapeHtml(item.url)}" target="_blank" rel="noreferrer">${body}</a>`;
  }
  const openBtn = item.path
    ? `<button type="button" class="btn btn-sm" data-path="${escapeHtml(item.path)}">Öffnen ${icon("mdi:arrow-right")}</button>`
    : "";
  const cockpit = item.domain === "iqlight"
    ? iqlightCockpitHtml(item, nowSec)
    : iqalarmCockpitHtml(item, panel, nowSec);
  const busy = panel?._pendingCompanions?.has(item.domain);
  return `<section class="section companion-card">
    <div class="comp-head">${body}${openBtn}</div>
    <p class="meta">Diese Tasten schalten ${escapeHtml(item.name)} direkt.</p>
    <fieldset class="comp-controls" aria-label="${escapeHtml(item.name)} bedienen" ${busy ? "disabled" : ""}>${cockpit}</fieldset>
    ${busy ? '<p class="meta" role="status">Befehl wird übermittelt …</p>' : ""}
  </section>`;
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
  if (panel._offline) {
    return '<section class="section" role="status">Verbindung unterbrochen. Warte auf aktuelle Haus-, Licht- und Alarmdaten …</section>';
  }
  const st = panel._state;
  const name = (id) => nameOf(panel._hass, id);
  const nowSec = Date.now() / 1000;
  return `${bannerHtml(st)}${setupHtml(st)}
    <div class="grid">${personsHtml(panel)}${extrasHtml(panel)}</div>
    <div class="grid">${st.companions.map((item) => companionHtml(item, panel, nowSec)).join("")}</div>
    ${lastChangeHtml(st, name)}`;
}

async function callCompanion(panel, message) {
  const domain = message.type.split("/")[0];
  const pending = panel._pendingCompanions ??= new Set();
  if (pending.has(domain) || panel._offline) return;
  pending.add(domain);
  const started = Date.now();
  panel._render();
  try {
    const response = await panel._hass.callWS(message);
    if (response?.result?.errors?.length || response?.result?.skipped) {
      panel._toast("Nicht alle Aktionen wurden ausgeführt. Bitte IQLight prüfen.", true);
    }
    // A successful WebSocket reply only acknowledges the request.
    // Only the companion's live update may change the displayed device state.
  } catch (err) {
    panel._toast(domain === "iqalarm" ? "Befehl nicht bestätigt. Bitte IQAlarm prüfen."
      : err?.message || String(err), true);
  } finally {
    // A very fast reply could otherwise let the second half of a double click toggle back.
    const remaining = 500 - (Date.now() - started);
    if (remaining > 0) await new Promise((resolve) => setTimeout(resolve, remaining));
    pending.delete(domain);
    if (panel._tab === "start") panel._render();
  }
}

export function checkAlarmTarget(panel) {
  const target = panel._alarmPinTarget;
  if (!target) return true;
  const live = panel._state.companions.find((item) => item.domain === "iqalarm")?.live;
  if (target.context === alarmContext(live)) return true;
  panel._alarmPinTarget = null;
  panel._toast("Alarmstatus geändert. Bitte Aktion erneut wählen.", true);
  return false;
}

export function tickStart(root) {
  if (!root) return;
  const nowSec = Date.now() / 1000;
  root.querySelectorAll("[data-until]").forEach((el) => {
    el.textContent = formatTimer(Number(el.dataset.until) - nowSec);
  });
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
  root.querySelectorAll("[data-wifi]").forEach((el) =>
    el.addEventListener("click", () => panel._press({
      button: "wifi", name: panel._state.found.wifi_questions[Number(el.dataset.wifi)], on: el.dataset.ours === "true",
    })));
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
  root.querySelector("#end-vacation")?.addEventListener("click", () => panel._press({ button: "end_vacation" }));
  root.querySelectorAll("[data-path]").forEach((el) =>
    el.addEventListener("click", () => panel._navigate(el.dataset.path)));
  root.querySelectorAll("[data-iqlight-enabled]").forEach((el) =>
    el.addEventListener("click", () => callCompanion(panel, {
      type: "iqlight/set_enabled", enabled: el.dataset.iqlightEnabled === "true",
    })));
  root.querySelectorAll("[data-iqlight-all]").forEach((el) =>
    el.addEventListener("click", () => callCompanion(panel, {
      type: "iqlight/lights/switch_all", on: el.dataset.iqlightAll === "true",
    })));
  root.querySelectorAll("[data-iqlight-profile]").forEach((el) =>
    el.addEventListener("click", () => callCompanion(panel, {
      type: "iqlight/profile/activate", profile_id: el.dataset.iqlightProfile,
    })));
  const alarmLive = panel._state?.companions?.find((c) => c.domain === "iqalarm")?.live;
  const context = alarmContext(alarmLive);
  const current = () => context && !panel._alarmPinTarget && !panel._pendingCompanions?.has("iqalarm")
    && context === alarmContext(panel._state.companions.find((c) => c.domain === "iqalarm")?.live);
  root.querySelectorAll("[data-iqalarm-disarm]").forEach((el) =>
    el.addEventListener("click", () => {
      if (!alarmLive?.active || !current()) return;
      if (alarmLive.pin_required) {
        panel._alarmPinTarget = { disarm: true, context };
        panel._render();
        panel.shadowRoot?.getElementById("iqalarm-pin")?.focus();
        return;
      }
      callCompanion(panel, { type: "iqalarm/set_mode", mode: "inactive" });
    }));
  root.querySelectorAll("[data-iqalarm-profile]").forEach((el) =>
    el.addEventListener("click", () => {
      const profileId = el.dataset.iqalarmProfile;
      if (!current() || el.disabled || alarmLive.profile_id === profileId) return;
      const switching = Boolean(alarmLive?.active && alarmLive.profile_id !== profileId);
      if (switching && alarmLive?.pin_required) {
        const name = alarmLive.profiles.find((p) => p.id === profileId)?.name || profileId;
        panel._alarmPinTarget = { profileId, name, context };
        panel._render();
        panel.shadowRoot?.getElementById("iqalarm-pin")?.focus();
        return;
      }
      panel._alarmPinTarget = null;
      callCompanion(panel, {
        type: "iqalarm/arm_profile", profile_id: profileId, switch_active: switching,
      });
    }));
  root.querySelector("#iqalarm-pin-cancel")?.addEventListener("click", () => {
    panel._alarmPinTarget = null;
    panel._render();
  });
  root.querySelector("#iqalarm-pin-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!checkAlarmTarget(panel)) {
      panel._render();
      return;
    }
    const code = root.querySelector("#iqalarm-pin")?.value?.trim();
    const target = panel._alarmPinTarget;
    if (!code || !target) return;
    panel._alarmPinTarget = null;
    if (target.disarm) {
      await callCompanion(panel, { type: "iqalarm/set_mode", mode: "inactive", code });
    } else {
      await callCompanion(panel, {
        type: "iqalarm/arm_profile", profile_id: target.profileId, switch_active: true, code,
      });
    }
  });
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
.who-name { display: flex; flex-wrap: wrap; align-items: center; gap: 1px 8px; }
.who-device { display: inline-flex; align-items: center; gap: 3px; font-size: 13px; color: var(--iq-muted); overflow-wrap: anywhere; }
.who-device ha-icon { --mdc-icon-size: 15px; }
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
.date-form { display: flex; gap: 8px; align-items: flex-end; margin-top: 10px; }
.date-form .field { flex: 1; }
.companion { display: flex; align-items: center; gap: 12px; text-align: left; text-decoration: none; color: inherit; width: 100%; }
.companion:hover { border-color: var(--iq-link); }
.companion .meta { display: block; }
.companion-card { display: flex; flex-direction: column; gap: 12px; }
.comp-controls { min-width: 0; padding: 0; margin: 0; border: 0; }
.comp-controls:disabled { opacity: .65; }
.comp-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.comp-head .meta { display: block; }
.comp-live { display: flex; flex-direction: column; gap: 10px; padding-top: 10px; border-top: 1px solid var(--iq-line); }
.comp-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.comp-rooms { margin-bottom: 0; }
.comp-empty, .comp-status { margin: 0; }
.comp-modes { display: flex; flex-wrap: wrap; gap: 6px; }
.comp-mode {
  appearance: none; border: 1px solid var(--iq-line); background: var(--iq-soft); color: var(--iq-ink);
  border-radius: 10px; padding: 6px 10px; min-height: 36px; font-size: 12.5px; font-weight: 600;
  display: inline-flex; align-items: center; gap: 6px;
}
.comp-mode ha-icon { --mdc-icon-size: 16px; }
.comp-mode:hover:not(:disabled) { border-color: var(--iq-link); }
.comp-mode.active { background: var(--iq-tint); border-color: var(--iq-link); color: var(--iq-link); }
.comp-pin { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 4px; }
.comp-pin input { flex: 1; min-width: 150px; min-height: 36px; padding: 6px 10px; border-radius: 9px; border: 1px solid var(--iq-line); background: var(--iq-soft); }
.would { margin-top: 10px; font-weight: 600; }
.steps { margin: 8px 0 0; padding: 0; list-style: none; display: grid; gap: 7px; }
.steps .meta { display: block; }
.missing { color: var(--iq-warn); }
@container panel (max-width: 760px) {
  .banner { padding: 20px; border-radius: 18px; min-height: 0; }
  .banner-art { --mdc-icon-size: 120px; right: -10px; top: 38%; }
}
`;
