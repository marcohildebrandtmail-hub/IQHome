/* IQHome · colours and building blocks, same family as IQLight.
 * Uses the real Home Assistant theme surfaces, so light and dark both work. */
export const DESIGN_CSS = `
:host {
  --iq-surface: var(--card-background-color, #fff);
  --iq-ink: color-mix(in srgb, var(--primary-text-color, #142034) 86%, #244363);
  --iq-muted: color-mix(in srgb, var(--iq-ink) 70%, var(--iq-surface));
  --iq-line: color-mix(in srgb, var(--iq-ink) 13%, var(--iq-surface));
  --iq-soft: color-mix(in srgb, var(--iq-ink) 5%, var(--iq-surface));
  --iq-primary: #2a5fb4;
  --iq-link: color-mix(in srgb, #3b82f6 55%, var(--iq-ink));
  --iq-tint: color-mix(in srgb, #3b82f6 10%, var(--iq-surface));
  --iq-danger: color-mix(in srgb, #f3414d 63%, var(--iq-ink));
  --iq-good: color-mix(in srgb, #10b981 60%, var(--iq-ink));
  --iq-warn: color-mix(in srgb, #f59e0b 55%, var(--iq-ink));
  --iq-shadow: 0 2px 5px #0e223308, 0 6px 18px #0e223304;
  display: block;
  container: panel / inline-size;
  overflow-anchor: none;
  overflow-wrap: anywhere;
  min-height: 100vh;
  color: var(--iq-ink);
  background: color-mix(in srgb, var(--primary-background-color, #fafafa) 95%, #719aca);
  font: 14px/1.45 var(--paper-font-body1_-_font-family, system-ui, sans-serif);
  accent-color: var(--iq-primary);
}
*, *::before, *::after { box-sizing: border-box; }
button, input, select, textarea { font: inherit; color: inherit; min-width: 0; }
button, summary { cursor: pointer; -webkit-tap-highlight-color: transparent; }
button:disabled { cursor: not-allowed; opacity: .55; }
:focus-visible { outline: 3px solid #179fbb; outline-offset: 2px; }
[hidden] { display: none !important; }
ha-icon { --mdc-icon-size: 19px; flex: none; }
h1, h2, h3, h4, p { margin: 0; }

.wrap, .ha-nav { max-width: 1200px; margin: 0 auto; padding-inline: clamp(14px, 3.5cqi, 40px); }
.wrap { padding-block: 24px calc(12px + env(safe-area-inset-bottom, 0px)); }
#iq-content { min-height: calc(100vh - 190px); padding-bottom: 60px; }
#iq-nav {
  position: sticky; top: 0; z-index: 10;
  padding-top: env(safe-area-inset-top, 0px);
  background: var(--iq-surface);
  border-bottom: 1px solid var(--iq-line);
}
.ha-nav, .ha-nav-brand, .ha-nav-btn { display: flex; align-items: center; }
.ha-nav { gap: 12px; min-height: 68px; }
.ha-nav-brand { gap: 10px; margin-right: auto; }
.ha-nav-title { font-size: 22px; letter-spacing: -.7px; font-weight: 700; }
.iq-app-switch {
  display: inline-flex; align-items: center; gap: 3px; padding: 3px;
  border-radius: 12px; background: var(--iq-soft); border: 1px solid var(--iq-line);
}
.iq-app-switch:empty { display: none; }
.iq-app-pill {
  appearance: none; border: none; background: transparent; color: var(--iq-muted);
  font-size: 12.5px; font-weight: 600; padding: 5px 10px; min-height: 32px; border-radius: 9px;
  display: inline-flex; align-items: center; gap: 5px; white-space: nowrap;
}
.iq-app-pill ha-icon { --mdc-icon-size: 16px; }
.iq-app-pill:hover { color: var(--iq-ink); background: var(--iq-surface); }
.iq-app-pill.active { background: var(--iq-primary); color: #fff; cursor: default; }
.iq-app-pill .app-short { display: none; }
@container panel (max-width: 620px) {
  .iq-app-pill .app-long { display: none; }
  .iq-app-pill .app-short { display: inline; }
  .iq-app-pill { padding: 5px 8px; font-size: 12px; }
}
@container panel (max-width: 400px) {
  .ha-nav-brand .ha-nav-title { display: none; }
}
.ha-nav-btn {
  border: none; background: transparent; border-radius: 10px;
  justify-content: center; width: 40px; height: 40px; color: var(--iq-muted);
}
.ha-nav-btn:hover { background: var(--iq-soft); color: var(--iq-ink); }
#btn-ha-menu { margin-left: -10px; }
#btn-ha-home { margin-right: -8px; }
.iq-logo {
  display: inline-grid; place-items: center; flex: none;
  width: 36px; height: 36px; border-radius: 11px;
  background: linear-gradient(145deg, #4f8df0, #23489a); color: white;
}
.iq-logo ha-icon { --mdc-icon-size: 23px; }

.tabs {
  display: flex; align-items: stretch; gap: clamp(12px, 2.3cqi, 30px);
  margin: 0 0 24px; border-bottom: 1px solid var(--iq-line); scroll-margin-top: 80px;
}
.tab {
  appearance: none; border: none; border-bottom: 3px solid transparent; background: transparent;
  color: var(--iq-muted); padding: 6px 3px 14px; margin-bottom: -1px; font-weight: 500;
  white-space: nowrap; display: inline-flex; align-items: center; justify-content: center; gap: 8px;
}
.tab:hover { color: var(--iq-ink); }
.tab.active { color: var(--iq-link); border-color: currentColor; font-weight: 600; }

.section {
  box-shadow: var(--iq-shadow); background: var(--iq-surface); border: 1px solid var(--iq-line);
  border-radius: 18px; padding: 20px; margin-bottom: 14px;
}
.section > h2, .page-head h2 { font-size: 18px; font-weight: 600; margin-bottom: 4px; }
.section > h2 + .meta { margin-bottom: 14px; }
.page-head { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 14px; }
.page-head h2 { margin: 0 auto 0 0; }
.meta { font-size: 13px; color: var(--iq-muted); }
.notice {
  display: flex; gap: 10px; align-items: flex-start; padding: 12px 14px; border-radius: 12px;
  background: var(--iq-tint); line-height: 1.45; margin-bottom: 14px;
}
.notice ha-icon { color: var(--iq-link); margin-top: 1px; }
.notice.warn { background: color-mix(in srgb, #f59e0b 13%, var(--iq-surface)); }
.notice.warn ha-icon { color: var(--iq-warn); }
.notice .btn { margin-top: 8px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr)); gap: 14px; margin-bottom: 14px; }
.grid > .section { margin: 0; }

.btn {
  appearance: none; border: 1px solid var(--iq-line); background: transparent; color: var(--iq-ink);
  padding: 8px 14px; min-height: 42px; border-radius: 11px; font-weight: 600;
  display: inline-flex; align-items: center; justify-content: center; gap: 7px; text-decoration: none;
  overflow-wrap: normal;
}
.btn:hover:not(:disabled) { background: var(--iq-soft); }
.btn-primary { background: var(--iq-primary); border-color: transparent; color: #fff; }
.btn-primary:hover:not(:disabled) { background: var(--iq-primary); filter: brightness(1.08); }
.btn-danger { color: var(--iq-danger); }
.btn-sm { padding: 6px 10px; min-height: 36px; font-size: 13px; }
.btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }

.badge {
  display: inline-flex; align-items: center; gap: 4px; padding: 3px 9px; border-radius: 999px;
  font-size: 12px; font-weight: 600; background: var(--iq-soft); color: var(--iq-muted); white-space: nowrap;
}
.badge.good { background: color-mix(in srgb, #10b981 16%, var(--iq-surface)); color: var(--iq-good); }
.badge.warn { background: color-mix(in srgb, #f59e0b 18%, var(--iq-surface)); color: var(--iq-warn); }
.badge.info { background: var(--iq-tint); color: var(--iq-link); }
.badge ha-icon { --mdc-icon-size: 14px; }

.form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 210px), 1fr)); gap: 12px; align-items: start; }
.field { display: flex; flex-direction: column; gap: 5px; font-size: 13px; font-weight: 500; color: var(--iq-muted); }
.field small { font-weight: 400; }
input[type="text"], input[type="search"], input[type="number"], input[type="time"], input[type="date"], select, textarea {
  max-width: 100%; width: 100%; min-height: 42px; padding: 9px 11px; border-radius: 9px;
  border: 1px solid var(--iq-line); background: var(--iq-soft); color: var(--iq-ink); font-size: 14px; font-weight: 400;
}
select option { background: var(--iq-surface); color: var(--iq-ink); }
textarea { min-height: 130px; font: 12px/1.4 ui-monospace, monospace; resize: vertical; }

/* Only the switch itself reacts, never the text next to it. */
.switch-row { display: flex; align-items: center; gap: 12px; min-height: 42px; }
.switch-row > :first-child { flex: 1; min-width: 0; }
.switch { flex: none; border: none; background: none; padding: 9px 0; }
.switch::after {
  content: ""; display: block; width: 44px; height: 26px; border-radius: 30px;
  background: radial-gradient(circle at 13px 50%, white 9px, transparent 10px), #77828f;
}
.switch[aria-checked="true"]::after { background: radial-gradient(circle at 31px 50%, white 9px, transparent 10px), var(--iq-primary); }

details.box { border: 1px solid var(--iq-line); border-radius: 16px; background: var(--iq-surface); box-shadow: var(--iq-shadow); margin-bottom: 10px; }
details.box > summary { list-style: none; display: flex; align-items: center; gap: 12px; padding: 14px 16px; border-radius: 16px; }
details.box > summary::-webkit-details-marker { display: none; }
.box-icon {
  display: grid; place-items: center; flex: none; width: 40px; height: 40px; border-radius: 12px;
  background: var(--iq-tint); color: var(--iq-link);
}
.box-icon ha-icon { --mdc-icon-size: 22px; }
.box-title { flex: 1; min-width: 0; }
.box-title strong { display: block; font-size: 15px; }
.box-arrow { color: var(--iq-muted); }
details[open] > summary .box-arrow { transform: rotate(180deg); }
.box-body { padding: 4px 16px 18px; }
.box-body h4 { font-size: 14px; margin: 18px 0 4px; color: var(--iq-link); }
.box-body h4:first-child { margin-top: 0; }
.box-body h4 + .meta { margin-bottom: 8px; }
.sub { border: 1px solid var(--iq-line); border-radius: 13px; padding: 14px; margin-bottom: 10px; }
.sub-head { display: flex; gap: 10px; align-items: flex-end; margin-bottom: 12px; }
.sub-head .field { flex: 1; }

.checks { display: flex; flex-wrap: wrap; gap: 6px 18px; }
.check { display: inline-flex; align-items: center; gap: 8px; min-height: 40px; font-size: 14px; }
.check input { width: 19px; height: 19px; }
details.more { margin-top: 14px; border-top: 1px solid var(--iq-line); }
details.more > summary { list-style: none; display: flex; align-items: center; gap: 6px; min-height: 42px; font-size: 13px; font-weight: 600; color: var(--iq-muted); }
details.more > summary::-webkit-details-marker { display: none; }
details.more[open] > summary ha-icon { transform: rotate(180deg); }
.entities { display: grid; gap: 5px; margin-bottom: 8px; }
.entity { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 4px 4px 4px 12px; background: var(--iq-soft); border-radius: 11px; font-size: 13px; }
.entity > span:first-child { flex: 1; min-width: 0; }
.entity small { display: block; color: var(--iq-muted); font-size: 11.5px; }
.entity .state { color: var(--iq-muted); text-align: right; max-width: 38%; }
.icon-btn { border: none; background: transparent; color: var(--iq-muted); border-radius: 9px; display: grid; place-items: center; flex: 0 0 38px; height: 38px; padding: 0; }
.icon-btn:hover { background: var(--iq-surface); color: var(--iq-danger); }
.sign { background: var(--iq-soft); border-radius: 11px; margin-bottom: 6px; }
.sign .entity { background: none; }
.sign-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 8px; padding: 0 10px 10px; }
.sign-fields select, .sign-fields input { background: var(--iq-surface); min-height: 38px; padding: 6px 9px; font-size: 13px; }
.picker { display: grid; grid-template-columns: minmax(0, 1fr) 44px; gap: 8px; }
.picker .search { grid-column: 1 / -1; }
.picker .btn { padding: 0; }
.search { display: flex; align-items: center; gap: 8px; padding: 0 12px; min-height: 42px; border-radius: 11px; border: 1px solid var(--iq-line); background: var(--iq-surface); color: var(--iq-muted); }
.search input { background: none; border: 0; padding: 0; min-height: 38px; color: var(--iq-ink); }
.search:focus-within { outline: 2px solid var(--iq-link); }
.search input:focus { outline: none; }

#iq-save { position: sticky; bottom: calc(12px + env(safe-area-inset-bottom, 0px)); z-index: 8; }
.save-bar {
  max-width: 720px; margin: 0 auto; display: flex; align-items: center; gap: 8px; padding: 10px 12px 10px 18px;
  border-radius: 16px; background: var(--iq-surface); border: 1px solid var(--iq-link); box-shadow: 0 8px 30px #04182740;
}
.save-bar span { margin-right: auto; font-weight: 600; line-height: 1.25; }
.save-bar .btn { flex: none; }
.toast {
  position: fixed; left: 50%; transform: translateX(-50%); bottom: calc(84px + env(safe-area-inset-bottom, 0px)); z-index: 99;
  padding: 11px 16px; border-radius: 12px; background: #111827; color: #fff; box-shadow: 0 8px 24px #0006;
  max-width: min(92vw, 460px); width: max-content; pointer-events: none;
}
.toast.err { background: #7f1d1d; }
.empty { display: grid; justify-items: center; gap: 6px; text-align: center; padding: 26px 12px; color: var(--iq-muted); }
.empty ha-icon { --mdc-icon-size: 34px; opacity: .6; }

@container panel (max-width: 760px) {
  .tab { flex: 1; flex-direction: column; gap: 4px; padding: 8px 0 10px; font-size: 11.5px; }
  .tabs { gap: 0; margin-bottom: 16px; }
  .wrap { padding-top: 14px; }
  .ha-nav { min-height: 58px; }
  .ha-nav-title { font-size: 19px; }
  .iq-logo { width: 30px; height: 30px; border-radius: 9px; }
  .section { padding: 16px; }
}
@media (prefers-reduced-motion: no-preference) {
  button, summary { transition: background-color .16s, color .16s, border-color .16s; }
  button:active:not(:disabled) { transform: translateY(1px); }
}
`;

export const LOGO = '<span class="iq-logo" aria-hidden="true"><ha-icon icon="mdi:home-heart"></ha-icon></span>';
