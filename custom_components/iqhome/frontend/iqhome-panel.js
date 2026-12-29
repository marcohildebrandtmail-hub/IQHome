/* IQHome · sidebar page, plain ES modules, no build step */
import { DESIGN_CSS, LOGO } from "./iqhome-design.js";
import { DEVICES_CSS, bindDevices, renderDevices } from "./iqhome-devices.js";
import { bindForm } from "./iqhome-form.js";
import {
  HISTORY_CSS, bindCompare, bindLog, refreshLog, renderCompare, renderLog,
} from "./iqhome-history.js";
import { RULES_CSS, bindRules, renderRules } from "./iqhome-rules.js";
import { START_CSS, bindStart, checkAlarmTarget, renderStart, tickStart } from "./iqhome-start.js";
import {
  callSave, clone, escapeHtml, icon, liveSubscription, rememberFocus, restoreFocus,
} from "./iqhome-utils.js";

// The folder in the address carries the version: /iqhome_static/<version>/iqhome-panel.js
// So a browser never mixes the files of two versions.
const FRONTEND_VERSION = new URL(".", import.meta.url).pathname.split("/").at(-2);
const PANEL_TAG = `iqhome-panel-${FRONTEND_VERSION.replaceAll(".", "-")}`;

const TABS = {
  start: { name: "Start", icon: "mdi:home-heart", render: renderStart, bind: bindStart },
  devices: { name: "Geräte", icon: "mdi:power-plug-outline", render: renderDevices, bind: bindDevices, form: true },
  rules: { name: "Regeln", icon: "mdi:tune-variant", render: renderRules, bind: bindRules, form: true },
  compare: { name: "Vergleich", icon: "mdi:compare", render: renderCompare, bind: bindCompare },
  log: { name: "Protokoll", icon: "mdi:history", render: renderLog, bind: bindLog },
};

class IQHomePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._state = null;
    this._tab = "start";
    // Settings being edited. Geräte and Regeln share them until they are saved.
    this._draft = null;
    this._base = null; // how they looked when editing began
    this._dirty = false;
    this._saving = false;
    this._open = new Set(); // opened boxes
    this._queries = {}; // text in the search fields
    this._versions = null; // earlier settings, once somebody asked for them
  }

  set hass(hass) {
    const first = !this._hass && hass;
    this._hass = hass;
    if (first && this.isConnected) this._connect();
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    this._frame();
    if (this._hass && !this._disconnect) this._connect();
    clearInterval(this._ticker);
    this._ticker = setInterval(() => {
      if (this._tab === "start") tickStart(this.shadowRoot);
    }, 1000);
  }

  disconnectedCallback() {
    this._alarmPinTarget = null;
    this._offline = true;
    clearInterval(this._ticker);
    this._ticker = null;
    this._disconnect?.();
    this._disconnect = null;
  }

  _connect() {
    this._render();
    const connection = this._hass.connection;
    const offline = () => {
      this._offline = true;
      this._alarmPinTarget = null;
      if (this._tab === "start") this._render();
    };
    connection.addEventListener?.("disconnected", offline);
    const stop = liveSubscription(connection, {
      onState: (state) => this._receive(state),
      onError: (err) => {
        offline();
        this._toast(`Verbindungsfehler: ${err?.message || err}`, true);
      },
    });
    this._disconnect = () => {
      connection.removeEventListener?.("disconnected", offline);
      stop();
    };
  }

  /**
   * The first message holds everything, the later ones only what changed.
   * A live update must never disturb somebody who is filling in a form.
   */
  _receive(changes) {
    const before = this._state;
    const state = this._state = { ...before, ...changes };
    this._offline = false;
    if (before?.revision !== state.revision) this._versions = null;
    if (!this._dirty) this._reset();
    if (!before) {
      this._render();
    } else if (TABS[this._tab].form) {
      if (!this._dirty && before.revision !== state.revision) this._render();
    } else if (this._tab === "log") {
      refreshLog(this);
    } else if (!checkAlarmTarget(this) ||
      !["guest-until", "iqalarm-pin"].includes(this.shadowRoot.activeElement?.id)) {
      this._render();
    }
  }

  /** Start from the saved settings again. */
  _reset() {
    this._dirty = false;
    this._draft = clone(this._state.config);
    this._base = clone(this._state.config);
  }

  /** The draft was edited. `redraw`: something was added or removed. */
  _changed(redraw) {
    const first = !this._dirty;
    this._dirty = true;
    if (redraw) this._render();
    else if (first) this._renderSaveBar();
  }

  async _save() {
    this._saving = true;
    this._renderSaveBar();
    const sent = clone(this._draft);
    try {
      this._state = await callSave(this._hass, {
        type: "iqhome/config/save", config: sent, base: this._base,
      });
      this._saving = false;
      this._versions = null;
      if (JSON.stringify(sent) === JSON.stringify(this._draft)) {
        this._reset();
        this._render();
      } else {
        // Somebody went on typing meanwhile. That stays and waits for the next save.
        this._base = sent;
        this._renderSaveBar();
      }
      this._toast("Gespeichert");
    } catch (err) {
      this._saving = false;
      this._renderSaveBar();
      this._toast(err?.message || String(err), true);
    }
  }

  async _press(message) {
    try {
      this._state = await this._hass.callWS({ type: "iqhome/button", ...message });
      // While the cursor is in the date, live updates wait.
      if (this.shadowRoot.activeElement?.id === "guest-until") this.shadowRoot.activeElement.blur();
      this._render();
    } catch (err) {
      this._toast(err?.message || String(err), true);
    }
  }

  _toast(text, error = false) {
    this.shadowRoot.querySelector(".toast")?.remove();
    clearTimeout(this._toastTimer);
    const el = document.createElement("div");
    el.className = `toast ${error ? "err" : ""}`;
    el.setAttribute("role", "status");
    el.textContent = text;
    this.shadowRoot.append(el);
    this._toastTimer = setTimeout(() => el.remove(), error ? 7000 : 4000);
  }

  _navigate(path) {
    if (path !== "/" && this._dirty && !window.confirm("Ungespeicherte Änderungen verwerfen?")) return;
    window.history.pushState(null, "", path);
    const event = new Event("location-changed", { bubbles: true, composed: true });
    event.detail = { replace: false };
    window.dispatchEvent(event);
  }

  _renderAppSwitch() {
    const box = this.shadowRoot?.getElementById("iq-app-switch");
    if (!box) return;
    const companions = (this._state?.companions || []).filter((c) => c.installed && c.path);
    const sig = companions.map((c) => `${c.domain}:${c.path}`).join("|");
    if (box.dataset.sig === sig) return;
    box.dataset.sig = sig;
    if (!companions.length) {
      box.innerHTML = "";
      return;
    }
    const shorts = { iqlight: "Licht", iqalarm: "Alarm" };
    const apps = [
      { id: "iqhome", long: "IQHome", short: "Home", icon: "mdi:home-heart", active: true },
      ...companions.map((c) => ({
        id: c.domain, long: c.name, short: shorts[c.domain] || c.name, icon: c.icon, path: c.path,
      })),
    ];
    box.innerHTML = apps.map((app) => (app.active
      ? `<span class="iq-app-pill active" aria-current="page">${icon(app.icon)}<span class="app-long">${escapeHtml(app.long)}</span><span class="app-short">${escapeHtml(app.short)}</span></span>`
      : `<button type="button" class="iq-app-pill" data-app-path="${escapeHtml(app.path)}" title="Zu ${escapeHtml(app.long)} wechseln">${icon(app.icon)}<span class="app-long">${escapeHtml(app.long)}</span><span class="app-short">${escapeHtml(app.short)}</span></button>`)).join("");
    box.querySelectorAll("[data-app-path]").forEach((btn) =>
      btn.addEventListener("click", () => this._navigate(btn.dataset.appPath)));
  }

  /** The bar at the top is drawn once, so its buttons always react. */
  _frame() {
    if (this.shadowRoot.getElementById("iq-nav")) return;
    this.shadowRoot.innerHTML = `<style>${DESIGN_CSS}${START_CSS}${DEVICES_CSS}${RULES_CSS}${HISTORY_CSS}</style>
      <div id="iq-nav"><header class="ha-nav">
        <button class="ha-nav-btn" id="btn-ha-menu" title="Seitenmenü öffnen" aria-label="Seitenmenü öffnen">
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h18"></path></svg></button>
        <div class="ha-nav-brand" title="IQHome ${FRONTEND_VERSION}">${LOGO}<span class="ha-nav-title">IQHome</span></div>
        <div id="iq-app-switch" class="iq-app-switch" role="navigation" aria-label="IQ-Apps"></div>
        <button class="ha-nav-btn" id="btn-ha-home" title="Zur Startseite" aria-label="Zur Startseite von Home Assistant">
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 10.5L12 3l9 7.5"></path><path d="M5 9.5V20h14V9.5"></path></svg></button>
      </header></div>
      <div class="wrap"><nav class="tabs" aria-label="IQHome">${Object.entries(TABS).map(([key, tab]) =>
        `<button class="tab" data-tab="${key}">${icon(tab.icon)}<span>${tab.name}</span></button>`).join("")}</nav>
        <div id="iq-update"></div><main id="iq-content"></main><div id="iq-save"></div></div>`;
    const root = this.shadowRoot;
    root.getElementById("btn-ha-menu").addEventListener("click", () =>
      this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })));
    root.getElementById("btn-ha-home").addEventListener("click", () => this._navigate("/"));
    root.querySelectorAll("[data-tab]").forEach((el) =>
      el.addEventListener("click", () => this._show(el.dataset.tab)));
  }

  _show(tab, open = null) {
    if (tab !== "start") this._alarmPinTarget = null;
    this._tab = tab;
    if (open) this._open.add(open);
    this._render();
    const target = open && this.shadowRoot.querySelector(`[data-box="${open}"]`);
    (target || this.shadowRoot.querySelector(".tabs")).scrollIntoView({ block: target ? "center" : "nearest", behavior: "instant" });
  }

  _render() {
    this._frame();
    this._renderAppSwitch();
    const root = this.shadowRoot;
    root.querySelectorAll("[data-tab]").forEach((el) => {
      const active = el.dataset.tab === this._tab;
      el.classList.toggle("active", active);
      if (active) el.setAttribute("aria-current", "page");
      else el.removeAttribute("aria-current");
    });
    const content = root.getElementById("iq-content");
    if (!this._state) {
      content.innerHTML = '<div class="section" role="status">IQHome wird geladen…</div>';
      return;
    }
    root.getElementById("iq-update").innerHTML = this._state.version === FRONTEND_VERSION ? "" :
      `<div class="notice">${icon("mdi:update")}<div>IQHome ${escapeHtml(this._state.version)} ist installiert, diese Seite ist noch die alte.<br>
        <button class="btn btn-sm" id="btn-reload">Seite neu laden</button></div></div>`;
    root.getElementById("btn-reload")?.addEventListener("click", () => location.reload());

    const tab = TABS[this._tab];
    // Everything is drawn anew, so remember where the cursor was.
    const active = root.activeElement;
    const focused = active?.closest?.("[data-picker]")?.dataset.picker;
    const before = content.contains(active) && rememberFocus(content, active);
    content.innerHTML = tab.render(this);
    if (tab.form) bindForm(this, content);
    tab.bind?.(this, content);
    content.querySelectorAll("[data-goto]").forEach((el) =>
      el.addEventListener("click", () => this._show(el.dataset.goto, el.dataset.open)));
    if (focused) {
      const picker = [...content.querySelectorAll("[data-picker]")].find((el) => el.dataset.picker === focused);
      picker?.querySelector("[data-add]").focus({ preventScroll: true });
    } else if (before) {
      restoreFocus(content, before);
    }
    this._renderSaveBar();
  }

  _renderSaveBar() {
    const bar = this.shadowRoot.getElementById("iq-save");
    if (!this._dirty) {
      bar.innerHTML = "";
      return;
    }
    bar.innerHTML = `<div class="save-bar"><span>Noch nicht gespeichert</span>
      <button class="btn" id="btn-discard" ${this._saving ? "disabled" : ""}>Verwerfen</button>
      <button class="btn btn-primary" id="btn-save" ${this._saving ? "disabled" : ""}>Speichern</button></div>`;
    bar.querySelector("#btn-discard").addEventListener("click", () => {
      this._reset();
      this._render();
    });
    bar.querySelector("#btn-save").addEventListener("click", () => this._save());
  }
}

if (!customElements.get(PANEL_TAG)) customElements.define(PANEL_TAG, IQHomePanel);
