/* IQHome · building blocks for Geräte and Regeln.
 *
 * Every field knows its place in the draft (data-path="rules.away_minutes"). One set of
 * listeners serves all of them. Typing changes only the draft, adding and removing draws
 * the page again. */
import {
  TESTS, escapeHtml, getPath, icon, nameOf, newCar, newId, newPerson, options, removePath,
  searchEntities, setPath, stateText,
} from "./iqhome-utils.js";

export function field(label, path, value, { type = "text", hint = "", attrs = "" } = {}) {
  return `<label class="field">${escapeHtml(label)}
    <input type="${type}" data-path="${escapeHtml(path)}" value="${escapeHtml(value)}" ${attrs}>
    ${hint ? `<small>${escapeHtml(hint)}</small>` : ""}</label>`;
}

export function selectField(label, path, map, value) {
  return `<label class="field">${escapeHtml(label)}<select data-path="${escapeHtml(path)}">${options(map, value)}</select></label>`;
}

function entityText(hass, id) {
  return `<span>${escapeHtml(nameOf(hass, id))}<small>${escapeHtml(id)}</small></span>
    <span class="state">${escapeHtml(stateText(hass, id))}</span>`;
}

function removeButton(path, name) {
  return `<button class="icon-btn" data-remove="${escapeHtml(path)}" aria-label="${escapeHtml(name)} entfernen" title="Entfernen">${icon("mdi:close")}</button>`;
}

/** Search field + select + "+". The options are filled in later, see fillPicker. */
function picker(panel, path, kind, domains, placeholder) {
  const query = panel._queries[path] || "";
  return `<div class="picker" data-picker="${escapeHtml(path)}" data-kind="${kind}" data-domains="${domains.join(",")}">
    <label class="search">${icon("mdi:magnify")}<input type="search" data-search aria-label="${escapeHtml(placeholder)}" placeholder="${escapeHtml(placeholder)}" value="${escapeHtml(query)}"></label>
    <select aria-label="Auswahl"></select>
    <button class="btn btn-primary" data-add aria-label="Hinzufügen">${icon("mdi:plus")}</button></div>`;
}

/** A list of entities, e.g. the motion sensors at the bed. */
export function entityList(panel, path, domains, placeholder) {
  const ids = getPath(panel._draft, path);
  const rows = ids.map((id, index) => `<div class="entity">${entityText(panel._hass, id)}${removeButton(`${path}.${index}`, nameOf(panel._hass, id))}</div>`);
  return `<div class="entities">${rows.join("")}</div>${picker(panel, path, "list", domains, placeholder)}`;
}

/** Exactly one entity, e.g. the WLAN sensor of a phone. */
export function oneEntity(panel, path, domains, placeholder) {
  const id = getPath(panel._draft, path);
  if (!id) return picker(panel, path, "one", domains, placeholder);
  return `<div class="entities"><div class="entity">${entityText(panel._hass, id)}
    <button class="icon-btn" data-clear="${escapeHtml(path)}" aria-label="Entfernen" title="Entfernen">${icon("mdi:close")}</button></div></div>`;
}

/** Conditions like "Steckdose ist an" or "Lampe unter 10". */
export function signList(panel, path, placeholder, { persons = false } = {}) {
  const signs = getPath(panel._draft, path);
  const people = { "": "zählt immer", ...Object.fromEntries(panel._draft.persons.map((p) => [p.id, `wenn ${p.name || "…"} da ist`])) };
  const rows = signs.map((sign, index) => {
    const at = `${path}.${index}`;
    const test = sign.test || "on";
    const needsValue = !["on", "off"].includes(test);
    return `<div class="sign"><div class="entity">${entityText(panel._hass, sign.entity_id)}${removeButton(at, nameOf(panel._hass, sign.entity_id))}</div>
      <div class="sign-fields">
        <select data-path="${at}.test" data-redraw aria-label="Bedingung">${options(TESTS, test)}</select>
        ${needsValue ? `<input type="text" data-path="${at}.value" value="${escapeHtml(sign.value)}" placeholder="Wert" aria-label="Wert">
          <input type="text" data-path="${at}.attribute" value="${escapeHtml(sign.attribute)}" placeholder="Attribut (freiwillig)" aria-label="Attribut" autocapitalize="off">` : ""}
        ${persons ? `<select data-path="${at}.person" aria-label="Person">${options(people, sign.person)}</select>` : ""}
      </div></div>`;
  });
  return `${rows.join("")}${picker(panel, path, "sign", [], placeholder)}`;
}

/** Something IQHome found itself, e.g. the phones with the app. `found`: [{ id, name }] */
export function chooseFrom(panel, path, found, placeholder, { nothing = "Nichts gefunden", note = () => "" } = {}) {
  const chosen = getPath(panel._draft, path);
  const names = Object.fromEntries(found.map((item) => [item.id, item.name]));
  const rows = chosen.map((id, index) => `<div class="entity"><span>${escapeHtml(names[id] || id)}<small>${note(id) || (names[id] && names[id] !== id ? escapeHtml(id) : "")}</small></span>
    ${removeButton(`${path}.${index}`, names[id] || id)}</div>`);
  const left = found.filter((item) => !chosen.includes(item.id));
  return `<div class="entities">${rows.join("")}</div>
    <select data-choose="${escapeHtml(path)}" aria-label="${escapeHtml(placeholder)}" ${left.length ? "" : "disabled"}>
      ${options({ "": left.length ? placeholder : chosen.length ? "Alles ausgewählt" : nothing, ...Object.fromEntries(left.map((item) => [item.id, item.name])) }, "")}</select>`;
}

/** Tick who belongs to it, e.g. the drivers of a car. */
export function members(panel, path, people) {
  const chosen = getPath(panel._draft, path);
  return `<div class="checks">${people.map((person) =>
    `<label class="check"><input type="checkbox" data-member="${escapeHtml(path)}" value="${escapeHtml(person.id)}" ${chosen.includes(person.id) ? "checked" : ""}> ${escapeHtml(person.name || "ohne Namen")}</label>`).join("")}</div>`;
}

/** A small box inside a box for what most people never need. */
export function more(panel, key, title, body) {
  const open = panel._open.has(key);
  return `<details class="more" data-box="${escapeHtml(key)}" ${open ? "open" : ""}><summary>${icon("mdi:chevron-down")} ${escapeHtml(title)}</summary>
    <div>${open ? body() : ""}</div></details>`;
}

export function box(panel, key, { icon: name, title, meta, body }) {
  return `<details class="box" data-box="${escapeHtml(key)}" ${panel._open.has(key) ? "open" : ""}>
    <summary><span class="box-icon">${icon(name)}</span>
      <span class="box-title"><strong>${escapeHtml(title)}</strong><span class="meta">${meta}</span></span>
      <ha-icon class="box-arrow" icon="mdi:chevron-down"></ha-icon></summary>
    <div class="box-body">${panel._open.has(key) ? body() : ""}</div></details>`;
}

/** One kind of sign of a person: what is chosen and what it says now. Opens to change it. */
export function signRow(panel, key, { icon: name, title, value, note = "", live, body }) {
  const open = panel._open.has(key);
  return `<details class="sign-row" data-box="${escapeHtml(key)}" ${open ? "open" : ""}>
    <summary>${icon(name)}<span class="box-title"><span class="meta">${escapeHtml(title)}</span><strong>${escapeHtml(value)}</strong>
      ${note && !open ? `<span class="meta">${escapeHtml(note)}</span>` : ""}</span>${live}
      <ha-icon class="box-arrow" icon="mdi:chevron-down"></ha-icon></summary>
    <div class="sign-body">${open ? body() : ""}</div></details>`;
}

function fillPicker(panel, el) {
  const { picker: path, kind, domains } = el.dataset;
  const value = getPath(panel._draft, path);
  const exclude = kind === "list" ? value : [];
  const query = panel._queries[path] || "";
  const { hits, total } = searchEntities(panel._hass, {
    query, exclude, domains: domains ? domains.split(",") : null,
  });
  const select = el.querySelector("select");
  const first = !total ? "Nichts gefunden" : total === 1 ? "1 Treffer" : `${total} Treffer${total > hits.length ? ", bitte genauer suchen" : ", bitte auswählen"}`;
  select.innerHTML = `<option value="">${first}</option>${hits
    .map(({ id, name }) => `<option value="${escapeHtml(id)}">${escapeHtml(name)} · ${escapeHtml(id)}</option>`).join("")}`;
  if (query && hits.length === 1) select.value = hits[0].id;
  el.querySelector("[data-add]").disabled = !select.value;
}

function addEntity(panel, el) {
  const { picker: path, kind } = el.dataset;
  const id = el.querySelector("select").value;
  if (!id) return;
  const list = getPath(panel._draft, path);
  if (kind === "one") setPath(panel._draft, path, id);
  else if (kind === "sign") list.push({ entity_id: id, test: "on", value: "", attribute: "", person: "" });
  else if (!list.includes(id)) {
    // A device belongs to one group only, so it moves here.
    if (path.startsWith("groups.")) {
      for (const group of panel._draft.groups) group.entities = group.entities.filter((other) => other !== id);
      getPath(panel._draft, path).push(id);
    } else list.push(id);
  }
  delete panel._queries[path];
  panel._changed(true);
}

function readField(el) {
  if (el.type === "number") return el.value === "" ? null : Number(el.value);
  if (el.dataset.list != null) return el.value.split(",").map((item) => item.trim()).filter(Boolean);
  return el.value;
}

const NEW = {
  persons: newPerson,
  guests: newPerson,
  cars: newCar,
  children: () => ({ id: newId(), name: "", signs: [] }),
  groups: () => ({
    id: newId(), name: "Neue Gruppe", icon: "mdi:power-socket-de", entities: [], returns: "none", note: "",
    actions: { abwesend: "keep", nacht: "keep", urlaub: "keep" },
  }),
};

export function bindForm(panel, root) {
  root.querySelectorAll("details[data-box]").forEach((el) =>
    el.querySelector("summary").addEventListener("click", (event) => {
      event.preventDefault(); // the body is drawn only when it is open
      const key = el.dataset.box;
      if (panel._open.has(key)) panel._open.delete(key);
      else panel._open.add(key);
      panel._render();
    }));
  root.querySelectorAll("[data-backup]").forEach((el) =>
    el.addEventListener("change", () => {
      const pairs = panel._draft.night.quiet_backups ??= {};
      if (el.value) pairs[el.dataset.backup] = el.value;
      else delete pairs[el.dataset.backup];
      panel._changed(false);
    }));
  root.querySelectorAll("[data-path]").forEach((el) => {
    if (el.tagName === "BUTTON") return;
    el.addEventListener(el.tagName === "SELECT" ? "change" : "input", () => {
      const value = readField(el);
      if (value === null) return; // an empty number field is not finished yet
      setPath(panel._draft, el.dataset.path, value);
      panel._changed(el.dataset.redraw != null);
    });
  });
  root.querySelectorAll("[data-remove]").forEach((el) =>
    el.addEventListener("click", () => {
      removePath(panel._draft, el.dataset.remove);
      panel._changed(true);
    }));
  root.querySelectorAll("[data-clear]").forEach((el) =>
    el.addEventListener("click", () => {
      setPath(panel._draft, el.dataset.clear, "");
      panel._changed(true);
    }));
  root.querySelectorAll("[data-choose]").forEach((el) =>
    el.addEventListener("change", () => {
      if (!el.value) return;
      getPath(panel._draft, el.dataset.choose).push(el.value);
      panel._changed(true);
    }));
  root.querySelectorAll("[data-member]").forEach((el) =>
    el.addEventListener("change", () => {
      const others = getPath(panel._draft, el.dataset.member).filter((id) => id !== el.value);
      setPath(panel._draft, el.dataset.member, el.checked ? [...others, el.value] : others);
      panel._changed(false);
    }));
  root.querySelectorAll("[data-new]").forEach((el) =>
    el.addEventListener("click", () => {
      const kind = el.dataset.new;
      const item = NEW[kind]();
      panel._draft[kind].push(item);
      if (kind === "groups") panel._open.add(`group-${item.id}`);
      panel._changed(true);
    }));
  root.querySelectorAll("[data-picker]").forEach((el) => {
    const path = el.dataset.picker;
    const search = el.querySelector("[data-search]");
    fillPicker(panel, el);
    search.addEventListener("input", () => {
      panel._queries[path] = search.value;
      fillPicker(panel, el);
    });
    search.addEventListener("keydown", (event) => {
      if (event.key === "Enter") addEntity(panel, el);
    });
    el.querySelector("select").addEventListener("change", (event) => {
      el.querySelector("[data-add]").disabled = !event.target.value;
    });
    el.querySelector("[data-add]").addEventListener("click", () => addEntity(panel, el));
  });
}
