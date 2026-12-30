/* IQHome · Regeln: who lives here, and which signs mean what */
import {
  box, chooseFrom, entityList, field, members, more, oneEntity, selectField, signList, signRow,
} from "./iqhome-form.js";
import {
  PLACES, clockSeconds, completeSettings, dayLabel, escapeHtml, icon, nameOf, options, parseSettings,
} from "./iqhome-utils.js";

const MOTION = ["binary_sensor"];
const number = (min, step = 1) => ({ type: "number", attrs: `min="${min}" step="${step}" inputmode="decimal"` });

function choices(panel, ids, empty) {
  return Object.fromEntries([["", empty], ...ids.map((id) => [id, nameOf(panel._hass, id)])]);
}

function backups(panel) {
  const {quiet_sensors: ids, quiet_backups: replacements = {}} = panel._draft.night;
  return ids.map((id) => {
    const choicesById = choices(panel, ids.filter((other) => other !== id), "Kein Ersatz");
    return `<label class="field">${escapeHtml(nameOf(panel._hass, id))}
      <select data-backup="${escapeHtml(id)}">${options(choicesById, replacements[id] || "")}</select></label>`;
  }).join("");
}

function countText(count, one, many) {
  return count === 0 ? `noch keine ${many}` : `${count} ${count === 1 ? one : many}`;
}

const namesOr = (items, nothing) => (items.length ? escapeHtml(items.map((item) => item.name || "ohne Namen").join(", ")) : nothing);

function listField(label, path, values, hint) {
  return `<label class="field">${escapeHtml(label)}
    <input type="text" data-path="${path}" data-list value="${escapeHtml(values.join(", "))}" autocapitalize="off" autocomplete="off">
    <small>${escapeHtml(hint)}</small></label>`;
}

function networkText(found, mac) {
  const device = found.network.find((item) => item.mac === mac);
  return `${escapeHtml(mac)}${device ? `, gerade ${device.home ? "im WLAN" : "nicht im WLAN"}` : ", vom Router noch nicht gemeldet"}`;
}

const seenPerson = (panel, kind, id) => panel._state[kind].find((item) => item.id === id);

/** What a kind of sign says right now: [text, look of the badge]. Empty: nothing to say. */
function liveText(seen, what, withApp) {
  const sign = (name) => seen.evidence.find((item) => item.kind === name);
  const nothing = ["meldet nichts", "warn"];
  if (what === "all") {
    const { text, badge } = PLACES[seen.place] || PLACES.unbekannt;
    return [text, badge];
  }
  if (what === "app") return sign("wifi") || sign("position") ? ["meldet sich", "good"] : nothing;
  if (what === "wifi") {
    if (sign("lan")) return sign("lan").good ? ["im WLAN", "good"] : ["nicht im WLAN", ""];
    // With the app the name of the WLAN comes from there and says nothing about this sign.
    return sign("wifi") && !withApp ? [sign("wifi").text, sign("wifi").good ? "good" : ""] : nothing;
  }
  if (what === "position") {
    if (withApp) return ["", ""];
    return sign("position") ? [sign("position").text.split(" (")[0], sign("position").good ? "good" : ""] : nothing;
  }
  if (what === "car") return sign("car") ? ["im Auto", "info"] : ["", ""];
  return sign("here") ? ["gerade erkannt", "good"] : ["", ""];
}

function liveHtml(panel, kind, id, what) {
  const seen = seenPerson(panel, kind, id);
  const withApp = Boolean(panel._state.config[kind].find((item) => item.id === id)?.phones.length);
  const [text, look] = seen ? liveText(seen, what, withApp) : ["", ""];
  return `<span class="live" data-live="${what}" data-kind="${kind}" data-id="${escapeHtml(id)}">${text ? `<span class="badge ${look}">${escapeHtml(text)}</span>` : ""}</span>`;
}

/** The signs of one person, one row each. `value` empty: not used, only offered as a button. */
function signKinds(panel, kind, person, at) {
  const { found } = panel._state;
  const phones = seenPerson(panel, kind, person.id)?.phones || [];
  const names = (ids) => ids.map((id) => nameOf(panel._hass, id));
  const phoneName = (id) => found.phones.find((phone) => phone.id === id)?.name || "Handy";
  const reports = (id) => {
    const phone = phones.find((item) => item.name === phoneName(id));
    if (!phone) return "";
    return phone.missing.length ? `in der App noch aus: ${phone.missing.join(", ")}` : "liefert WLAN, Standort und Auto-Bluetooth";
  };
  const drives = panel._draft.cars.filter((car) => car.drivers.includes(person.id));
  const who = escapeHtml(person.name || "diese Person");
  const app = {
    key: "app", icon: "mdi:home-assistant", title: "Home-Assistant-App", short: "App",
    value: person.phones.map(phoneName).join(", "), note: person.phones.length ? reports(person.phones[0]) : "",
    body: () => `<p class="meta">WLAN, Standort und Auto-Bluetooth holt sich IQHome selbst aus der App. Das erste Handy zählt, weitere nur, wenn es nichts meldet.</p>
      ${chooseFrom(panel, `${at}.phones`, found.phones, person.phones.length ? "Weiteres Handy wählen" : "Handy wählen", { nothing: "Kein Handy mit der App gefunden", note: (id) => escapeHtml(reports(id)) })}`,
  };
  const wifi = {
    key: "wifi", icon: "mdi:wifi", title: "WLAN", short: "WLAN",
    value: [
      ...person.macs.map((mac) => found.network.find((item) => item.mac === mac)?.name || mac),
      ...names([...person.network_signs.map((sign) => sign.entity_id), person.wifi_entity, person.router_entity].filter(Boolean)),
    ].join(", "),
    body: () => `<h4>Gerät am Router</h4>
      <p class="meta">IQHome erkennt das Handy an seiner Adresse (MAC). ${found.network.length ? "" : "Dafür muss der Router in Home Assistant eingebunden sein, bei einer FRITZ!Box mit „FRITZ!Box Tools“."}</p>
      ${chooseFrom(panel, `${at}.macs`, found.network.map((item) => ({ id: item.mac, name: item.name })), "Gerät wählen", { nothing: "Der Router meldet keine Geräte", note: (mac) => networkText(found, mac) })}
      <h4>Oder ein Sensor, zum Beispiel ein Ping</h4>
      ${signList(panel, `${at}.network_signs`, "Sensor suchen")}
      ${more(panel, `more-${person.id}`, "Einzelne Sensoren eines Handys", () => `<p class="meta">Nur nötig, wenn IQHome das Handy nicht kennt.</p>
        <h5>Name des WLANs</h5>${oneEntity(panel, `${at}.wifi_entity`, ["sensor", "device_tracker", "binary_sensor"], "WLAN-Sensor suchen")}
        <h5>Kennung des Routers (BSSID)</h5>${oneEntity(panel, `${at}.router_entity`, ["sensor"], "BSSID-Sensor suchen")}`)}`,
  };
  const position = {
    key: "position", icon: "mdi:map-marker", title: "Standort", short: "Standort",
    value: person.location_entity ? nameOf(panel._hass, person.location_entity) : "",
    body: () => `<p class="meta">Ein Sensor mit dem Ort oder der Entfernung. Mit der App ist er nicht nötig.</p>
      ${oneEntity(panel, `${at}.location_entity`, ["sensor", "device_tracker", "person"], "Entfernung oder Standort suchen")}`,
  };
  const car = {
    key: "car", icon: "mdi:car", title: "Auto", short: "Auto", value: drives.map((item) => item.name).join(", "),
    body: () => (panel._draft.cars.length
      ? `<p class="meta">Damit fährt ${who} meistens. Fährt es los und das WLAN ist weg, ist ${who} weg.</p>
        <div class="checks">${panel._draft.cars.map((item, index) => `<label class="check"><input type="checkbox" data-drives="${index}" value="${escapeHtml(person.id)}" ${drives.includes(item) ? "checked" : ""}> ${escapeHtml(item.name || "ohne Namen")}</label>`).join("")}</div>`
      : `<p class="meta">Noch kein Auto eingetragen.</p>`)
      + `<button class="btn btn-sm" data-goto="rules" data-open="cars">Autos bearbeiten</button>`,
  };
  const here = {
    key: "here", icon: "mdi:door", title: "An der Tür", short: "Tür", value: [...new Set(names(person.here_signs.map((sign) => sign.entity_id)))].join(", "),
    body: () => `<p class="meta">Ein Zeichen, das genau diese Person am Haus erkennt, zum Beispiel ein Bluetooth-Empfänger.</p>
      ${signList(panel, `${at}.here_signs`, "Sensor suchen")}`,
  };
  return kind === "guests" ? [wifi, app, position, car, here] : [app, wifi, position, car, here];
}

/** Who, which phone, and what IQHome recognises them by. Unused signs are only small buttons. */
function personBox(panel, kind, person, index) {
  const at = `${kind}.${index}`;
  const seen = seenPerson(panel, kind, person.id);
  const kinds = signKinds(panel, kind, person, at);
  const keyOf = (item) => `sign-${person.id}-${item.key}`;
  const used = kinds.filter((item) => item.value || panel._open.has(keyOf(item)));
  const left = kinds.filter((item) => !used.includes(item));
  return `<div class="sub person"><div class="person-head">
      ${field("Wer", `${at}.name`, person.name)}
      ${field("Handy", `${at}.device_name`, person.device_name || "", { attrs: `placeholder="${escapeHtml(seen?.device || "Name, freiwillig")}"` })}
      <button class="btn btn-sm btn-danger" data-remove="${at}" aria-label="${escapeHtml(person.name || "Person")} entfernen">${icon("mdi:delete-outline")}</button></div>
    <div class="person-by"><span>${used.length ? "Erkannt an" : "Woran soll IQHome diese Person erkennen?"}</span>${liveHtml(panel, kind, person.id, "all")}</div>
    ${used.map((item) => signRow(panel, keyOf(item), {
    ...item, value: item.value || "noch nichts gewählt", live: item.value ? liveHtml(panel, kind, person.id, item.key) : "",
  })).join("")}
    ${left.length ? `<div class="sign-add">${left.map((item) => `<button class="btn btn-sm" data-show="${escapeHtml(keyOf(item))}">${icon("mdi:plus")} ${item.short}</button>`).join("")}</div>` : ""}
  </div>`;
}

/** The settings are not drawn again while somebody edits them, only what is true right now. */
export function refreshRules(panel) {
  panel.shadowRoot.querySelectorAll("[data-live]").forEach((el) => {
    el.outerHTML = liveHtml(panel, el.dataset.kind, el.dataset.id, el.dataset.live);
  });
}

function carHtml(panel, car, index) {
  const at = `cars.${index}`;
  const found = panel._state.found.bluetooth.map((name) => ({ id: name, name }));
  return `<div class="sub"><div class="sub-head">${field("Name", `${at}.name`, car.name)}
      <button class="btn btn-sm btn-danger" data-remove="${at}" aria-label="${escapeHtml(car.name || "Auto")} entfernen">${icon("mdi:delete-outline")}</button></div>
    <h4>Name im Bluetooth der Handys</h4><p class="meta">Ist ein Handy damit verbunden und das WLAN weg, ist die Person weggefahren.</p>
    ${chooseFrom(panel, `${at}.bluetooth`, found, "Auto in der Liste wählen", { nothing: "Kein Handy meldet Bluetooth-Geräte" })}
    <h4>Fährt, wenn</h4><p class="meta">Zum Beispiel die Zündung.</p>${signList(panel, `${at}.driving`, "Sensor des Autos suchen")}
    <h4>Standort des Autos</h4>${oneEntity(panel, `${at}.location_entity`, ["device_tracker", "sensor"], "Standort suchen")}
    <h4>Damit fährt meistens</h4>${members(panel, `${at}.drivers`, [...panel._draft.persons, ...panel._draft.guests])}</div>`;
}

function childHtml(panel, child, index) {
  const at = `children.${index}`;
  return `<div class="sub"><div class="sub-head">${field("Name", `${at}.name`, child.name)}
      <button class="btn btn-sm btn-danger" data-remove="${at}" aria-label="Kind entfernen">${icon("mdi:delete-outline")}</button></div>
    <h4>Schläft, wenn eines davon zutrifft</h4>
    ${signList(panel, `${at}.signs`, "Babyphone oder Nachtlicht suchen")}</div>`;
}

function sections(panel) {
  const d = panel._draft;
  const { rules, night, compare, house } = d;
  const { found } = panel._state;
  const signs = compare.away.length + compare.night.length + compare.vacation.length + compare.guest.length
    + [...d.persons, ...d.guests].reduce((sum, person) => sum + person.old_signs.length, 0);
  const watched = house.doors.length + house.cameras.length + house.motion.length;
  return [
    ["persons", {
      icon: "mdi:account-multiple", title: "Personen",
      meta: namesOr(d.persons, "noch keine Personen"),
      body: () => `${d.persons.map((person, i) => personBox(panel, "persons", person, i)).join("")}
        <button class="btn" data-new="persons">${icon("mdi:account-plus")} Person hinzufügen</button>`,
    }],
    ["guests", {
      icon: "mdi:account-group", title: "Bekannter Besuch",
      meta: namesOr(d.guests, "noch niemand"),
      body: () => `<p class="meta gap">Wer oft kommt, wird an seinem Handy erkannt. Dafür muss es einmal in eurem WLAN gewesen sein.</p>
        ${d.guests.map((person, i) => personBox(panel, "guests", person, i)).join("")}
        <button class="btn" data-new="guests">${icon("mdi:account-plus")} Besuch hinzufügen</button>`,
    }],
    ["cars", {
      icon: "mdi:car", title: "Autos", meta: namesOr(d.cars, "noch keine Autos"),
      body: () => `<p class="meta">Das beste Zeichen fürs Wegfahren: schneller als der Standort des Handys.</p>
        ${d.cars.map((car, i) => carHtml(panel, car, i)).join("")}
        <button class="btn" data-new="cars">${icon("mdi:plus")} Auto hinzufügen</button>`,
    }],
    ["house", {
      icon: "mdi:door", title: "Türen, Kameras und Melder", meta: watched ? `${watched} Sensoren` : "noch keine Sensoren",
      body: () => `<p class="meta">Daran sieht IQHome, dass jemand ankommt, oder dass im leeren Haus noch jemand ist.</p>
        <h4>Türen nach draußen und Garagentor</h4>${entityList(panel, "house.doors", ["binary_sensor", "cover"], "Kontakt suchen")}
        <h4>Kameras: Person erkannt</h4>${entityList(panel, "house.cameras", ["binary_sensor"], "Personenerkennung suchen")}
        <h4>Bewegungsmelder im Haus</h4>${entityList(panel, "house.motion", MOTION, "Melder suchen")}
        ${more(panel, "garage", "Garage bei der Abfahrt", () => `
          <p class="meta">Wähle Tor und Innenmelder aus den Listen oben. Bewegung nach Torschluss kann eine Abfahrt verzögern. Nach bestätigter Abwesenheit zählt sie nicht als Heimkehr.</p>
          ${selectField("Garagentor", "house.garage_door_entity", choices(panel, house.doors, "Kein Tor"), house.garage_door_entity)}
          ${selectField("Melder in der Garage", "house.garage_motion_entity", choices(panel, house.motion, "Kein Melder"), house.garage_motion_entity)}`)}
        <h4>Saugroboter</h4><p class="meta">Solange einer fährt, zählt Bewegung nicht.</p>${entityList(panel, "house.robots", ["vacuum"], "Saugroboter suchen")}`,
    }],
    ["wifi", {
      icon: "mdi:wifi", title: "Euer WLAN",
      meta: house.wifi_names.length ? escapeHtml(house.wifi_names.join(", ")) : house.router_ids.length ? "bekannt" : "noch nicht bekannt",
      body: () => `<p class="meta">Ist ein Handy am Haus in einem neuen WLAN, fragt IQHome auf der Startseite, ob es eures ist. Hier kannst du Namen ergänzen und löschen.</p>
        <p class="meta seen-wifi">Eure Router lernt IQHome von selbst, bisher ${countText(found.routers, "Kennung", "Kennungen")}. Ein Router, der weit weg auftaucht, ist ein Hotspot und zählt nie.</p>
        <div class="form-grid gap">${listField("Name eures WLANs", "house.wifi_names", house.wifi_names, "Mehrere mit Komma trennen")}
        ${listField("Zusätzliche Router-Kennungen", "house.router_ids", house.router_ids, "Freiwillig, zum Beispiel aa:bb:cc:dd:ee:ff")}</div>`,
    }],
    ["distance", {
      icon: "mdi:map-marker-distance", title: "Kommen und gehen",
      meta: `Garten bis ${escapeHtml(rules.yard_m)} m · weg ab ${escapeHtml(rules.away_distance_m)} m`,
      body: () => `<div class="form-grid">
        ${field("Zum Haus gehört alles bis (m)", "rules.yard_m", rules.yard_m, { ...number(10, 10), hint: "Hof und Garten. Hier ist niemand weg, auch ohne WLAN." })}
        ${field("„Weg“ ab (m)", "rules.away_distance_m", rules.away_distance_m, { ...number(50, 10), hint: "Dazwischen heißt es „in der Nähe“ und zählt noch als da." })}
        ${field("und so weit weg seit (Min.)", "rules.away_minutes", rules.away_minutes, { ...number(0), hint: "Überbrückt springende Ortung. Im Auto wartet IQHome nicht." })}
        ${field("Handy ohne App: weg nach (Min.)", "rules.network_minutes", rules.network_minutes, { ...number(1), hint: "So lange nicht mehr im WLAN." })}
        ${field("Handy meldet nichts mehr: weg nach (Std.)", "rules.silent_hours", rules.silent_hours, { ...number(1), hint: "So lange weder WLAN noch neuer Standort. In einem fremden WLAN reichen 2 Stunden." })}
        ${field("Noch jemand im Haus: Ruhe nach (Min.)", "rules.still_minutes", rules.still_minutes, { ...number(5), hint: "Alle sind weg, aber drinnen bewegt sich noch jemand." })}
      </div>`,
    }],
    ["night", {
      icon: "mdi:weather-night", title: "Nacht",
      meta: `ab ${escapeHtml(rules.night_from)} Uhr · aufstehen ab ${escapeHtml(rules.wake_from)} Uhr · ${escapeHtml(rules.quiet_minutes)} Min. Ruhe`,
      body: () => `<p class="meta">Nacht ist, wenn sich zuletzt jemand am Bett bewegt hat und danach im übrigen Haus Ruhe war.</p>
        <div class="form-grid gap">
        ${field("Frühestens ab", "rules.night_from", rules.night_from, { type: "time" })}
        ${field("Aufstehen ab", "rules.wake_from", rules.wake_from, { type: "time", hint: "Vorher zählt Bewegung nur als kurzer Gang." })}
        ${field("Ruhe im Haus (Min.)", "rules.quiet_minutes", rules.quiet_minutes, number(1))}</div>
        <h4>Melder am Bett</h4>${entityList(panel, "night.bed_sensors", MOTION, "Melder suchen")}
        <h4>Melder im übrigen Haus</h4><p class="meta">Hier muss Ruhe sein.</p>${entityList(panel, "night.quiet_sensors", MOTION, "Melder suchen")}
        ${more(panel, "quiet-backups", "Ersatzmelder bei Ausfall", () => `
          <p class="meta">Nur Melder wählen, die denselben Bereich zuverlässig abdecken. Ohne Ersatz beginnt die Ruhezeit erst neu, wenn der Melder wieder erreichbar ist.</p>
          <div class="form-grid gap">${backups(panel)}</div>`)}
        <h4>Melder auf dem Weg nach unten</h4><p class="meta">Bewegung hier heißt aufgestanden. Ohne Auswahl zählen alle Melder im übrigen Haus.</p>${entityList(panel, "night.wake_sensors", MOTION, "Melder suchen")}
        <h4>Handy lädt</h4><p class="meta">Hilft, wenn der Melder am Bett nichts gesehen hat.</p>${signList(panel, "night.charging", "Ladezustand suchen", { persons: true })}
        <h4>Jemand ist noch wach</h4><p class="meta">Zum Beispiel ein laufender Fernseher. Dann zählt das ladende Handy nicht.</p>${signList(panel, "night.awake", "Gerät suchen")}`,
    }],
    ["children", {
      icon: "mdi:teddy-bear", title: "Kinder",
      meta: d.children.length ? escapeHtml(d.children.map((c) => c.name || "ohne Namen").join(", ")) : "noch keine Kinder",
      body: () => `<p class="meta">Schläft ein Kind, geht nichts aus. Das Haus soll später nur leiser werden.</p>
        ${d.children.map((child, i) => childHtml(panel, child, i)).join("")}
        <button class="btn" data-new="children">${icon("mdi:plus")} Kind hinzufügen</button>`,
    }],
    ["guest", {
      icon: "mdi:account-clock", title: "Besuch von Hand", meta: `endet am nächsten Morgen um ${escapeHtml(rules.guest_ends)} Uhr`,
      body: () => `<p class="meta">Der Schalter auf der Startseite endet von selbst. Sind alle weg und niemand kommt ins Haus, endet er schon nach 15 Minuten.</p>
        <div class="form-grid gap">${field("Endet am nächsten Morgen um", "rules.guest_ends", rules.guest_ends, { type: "time" })}</div>
        <h4>Auch Besuch, wenn</h4><p class="meta">Zum Beispiel ein Schalter, den ihr schon habt. Nach beendetem Besuch muss der Schalter erneut einschalten. Das Protokoll nennt die Quelle.</p>${signList(panel, "guest_signs", "Helfer oder Sensor suchen")}`,
    }],
    ["vacation", {
      icon: "mdi:palm-tree", title: "Urlaub",
      meta: `um ${escapeHtml(rules.vacation_time)} Uhr alle über ${escapeHtml(rules.vacation_km)} km weg`,
      body: () => `<div class="form-grid">${field("Uhrzeit", "rules.vacation_time", rules.vacation_time, { type: "time" })}
        ${field("Alle weiter weg als (km)", "rules.vacation_km", rules.vacation_km, { ...number(1), hint: "Seid ihr wieder näher, gilt das als Rückweg." })}</div>`,
    }],
    ["openings", {
      icon: "mdi:window-open-variant", title: "Fenster und Türen", meta: countText(d.openings.length, "Kontakt", "Kontakte"),
      body: () => `<p class="meta">Steht beim Verlassen oder Schlafengehen etwas offen, steht es im Protokoll.</p>${entityList(panel, "openings", ["binary_sensor", "sensor", "cover", "lock"], "Fenster oder Tür suchen")}`,
    }],
    ["compare", {
      icon: "mdi:compare", title: "Vergleich mit der bisherigen Automatik",
      meta: compare.away.length ? countText(signs, "Zeichen", "Zeichen") : "noch nicht eingerichtet",
      body: () => `<p class="meta">Woran sieht man heute, in welchem Zustand das Haus ist? IQHome vergleicht das mit seiner eigenen Meinung.</p>
        <h4>Abwesend, wenn</h4>${signList(panel, "compare.away", "Helfer oder Alarm suchen")}
        <h4>Nacht, wenn</h4>${signList(panel, "compare.night", "Helfer oder Alarm suchen")}
        <h4>Urlaub, wenn</h4>${signList(panel, "compare.vacation", "Helfer oder Alarm suchen")}
        <h4>Besuch, wenn</h4>${signList(panel, "compare.guest", "Helfer suchen")}
        ${["persons", "guests"].flatMap((kind) => d[kind].map((person, i) =>
          `<h4>${escapeHtml(person.name || "Person")} ist da, wenn</h4>${signList(panel, `${kind}.${i}.old_signs`, "Helfer suchen")}`)).join("")}`,
    }],
    ["backup", {
      icon: "mdi:tray-arrow-down", title: "Einstellungen sichern und einlesen", meta: "alles in einem Text, auch frühere Fassungen",
      body: () => `<h4>Sichern</h4><p class="meta">Enthält Namen, Geräte und Adressen eurer Handys. Bitte nicht öffentlich teilen.</p>
        <textarea id="backup-out" readonly aria-label="Eure Einstellungen">${escapeHtml(JSON.stringify(d, null, 1))}</textarea>
        <div class="btn-row"><button class="btn" id="backup-copy">${icon("mdi:content-copy")} Kopieren</button></div>
        <h4>Einlesen</h4><p class="meta">Text einfügen oder Datei wählen. Gespeichert wird erst, wenn du danach auf „Speichern“ tippst.</p>
        <textarea id="backup-in" aria-label="Einstellungen einfügen" placeholder="Hier einfügen" autocapitalize="off" spellcheck="false"></textarea>
        <div class="btn-row"><button class="btn btn-primary" id="backup-read">Einlesen</button>
        <label class="btn">${icon("mdi:file-outline")} Datei wählen<input id="backup-file" type="file" accept=".json,application/json,text/plain" hidden></label></div>
        <h4>Frühere Fassungen</h4><p class="meta">IQHome hebt auf, was vor den letzten fünf Änderungen galt. Auch hier wird erst mit „Speichern“ etwas ersetzt.</p>
        <div class="btn-row">${versionsHtml(panel._versions)}</div>`,
    }],
  ];
}

export function versionsHtml(versions) {
  if (!versions) return `<button class="btn" id="versions-show">${icon("mdi:history")} Anzeigen</button>`;
  if (!versions.length) return '<p class="meta">Noch keine, seit dieser Fassung wurde nichts geändert.</p>';
  return versions.map((item, index) =>
    `<button class="btn" data-version="${index}">${icon("mdi:history")} ${dayLabel(item.saved_at)}, ${clockSeconds(item.saved_at)} Uhr</button>`).join("");
}

export function renderRules(panel) {
  return sections(panel).map(([key, content]) => box(panel, key, content)).join("");
}

function readBackup(panel, text) {
  try {
    panel._draft = completeSettings(parseSettings(text), panel._draft);
  } catch (err) {
    panel._toast(err.message, true);
    return;
  }
  panel._open.clear();
  panel._changed(true);
  panel._toast("Eingelesen. Bitte ansehen und dann speichern.");
}

async function showVersions(panel) {
  try {
    panel._versions = (await panel._hass.callWS({ type: "iqhome/config/versions" })).versions;
    panel._render();
  } catch (err) {
    panel._toast(err?.message || String(err), true);
  }
}

export function bindRules(panel, root) {
  root.querySelectorAll("[data-show]").forEach((el) =>
    el.addEventListener("click", () => {
      panel._open.add(el.dataset.show);
      panel._render();
    }));
  root.querySelectorAll("[data-drives]").forEach((el) =>
    el.addEventListener("change", () => {
      const car = panel._draft.cars[Number(el.dataset.drives)];
      car.drivers = [...car.drivers.filter((id) => id !== el.value), ...(el.checked ? [el.value] : [])];
      panel._changed(true);
    }));
  root.querySelector("#backup-copy")?.addEventListener("click", async () => {
    const out = root.querySelector("#backup-out");
    out.select();
    try {
      await navigator.clipboard.writeText(out.value);
      panel._toast("Kopiert");
    } catch {
      panel._toast(document.execCommand("copy") ? "Kopiert" : "Bitte von Hand kopieren, der Text ist markiert");
    }
  });
  root.querySelector("#versions-show")?.addEventListener("click", () => showVersions(panel));
  root.querySelectorAll("[data-version]").forEach((el) =>
    el.addEventListener("click", () =>
      readBackup(panel, JSON.stringify(panel._versions[Number(el.dataset.version)].config))));
  root.querySelector("#backup-read")?.addEventListener("click", () =>
    readBackup(panel, root.querySelector("#backup-in").value));
  root.querySelector("#backup-file")?.addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (file) readBackup(panel, await file.text());
  });
}

export const RULES_CSS = `
.box-body > .meta.gap { margin-bottom: 12px; }
.person-head { display: grid; grid-template-columns: 1fr 1fr auto; gap: 10px; align-items: end; }
.person-head .btn { min-height: 42px; }
.person-by { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 16px 0 6px; font-size: 13px; font-weight: 600; color: var(--iq-muted); }
.sign-add { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.sign-add .btn { color: var(--iq-muted); border-style: dashed; }
.sign-add ha-icon { --mdc-icon-size: 16px; }
.form-grid.gap { margin-top: 12px; }
.seen-wifi { margin-top: 8px; }
.box-body h5 { margin: 10px 0 4px; font-size: 13px; font-weight: 500; color: var(--iq-muted); }
`;
