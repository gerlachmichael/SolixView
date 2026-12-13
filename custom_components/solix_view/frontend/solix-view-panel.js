/*
 * Solix View – Panel zur Visualisierung der Anker-Solix-Integration.
 * Stil und Aufbau wie Cherry Tools: HA-Themenfarben, Kopfzeile mit Logo, Blöcke mit Statusleuchten.
 *
 * Daten: Websocket "solix_view/subscribe" (Live-Stand) und "solix_view/history" (Verläufe, Tage, Monate).
 */

const DOMAIN = "solix_view";
const PANEL_VERSION = "0.1.0";

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const nf = (v, d = 0) => (v === null || v === undefined || isNaN(v) ? "–" :
  Number(v).toLocaleString("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d }));
const W = (v) => (v === null || v === undefined ? "–" : Math.abs(v) >= 1000 ? `${nf(v / 1000, 2)} kW` : `${nf(v)} W`);
const KWH = (v) => `${nf(v, v !== null && Math.abs(v) < 10 ? 2 : 1)} kWh`;
const EUR = (v) => `${nf(v, 2)} €`;
const PCT = (v, d = 0) => (v === null || v === undefined ? "–" : `${nf(v, d)} %`);
const hm = (iso) => (iso ? new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) : "–");
const dur = (h) => {
  if (h === null || h === undefined) return null;
  const m = Math.round(h * 60);
  if (m >= 48 * 60) return `${nf(h / 24, 1)} Tage`;
  return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`;
};
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

const WEATHER_ICON = {
  "clear-night": "mdi:weather-night", cloudy: "mdi:weather-cloudy", exceptional: "mdi:alert-circle-outline",
  fog: "mdi:weather-fog", hail: "mdi:weather-hail", lightning: "mdi:weather-lightning",
  "lightning-rainy": "mdi:weather-lightning-rainy", partlycloudy: "mdi:weather-partly-cloudy",
  pouring: "mdi:weather-pouring", rainy: "mdi:weather-rainy", snowy: "mdi:weather-snowy",
  "snowy-rainy": "mdi:weather-snowy-rainy", sunny: "mdi:weather-sunny", windy: "mdi:weather-windy",
  "windy-variant": "mdi:weather-windy-variant",
};
const WEATHER_TEXT = {
  "clear-night": "klar", cloudy: "bewölkt", exceptional: "Unwetter", fog: "Nebel", hail: "Hagel", lightning: "Gewitter",
  "lightning-rainy": "Gewitter, Regen", partlycloudy: "teilweise bewölkt", pouring: "Starkregen", rainy: "Regen",
  snowy: "Schnee", "snowy-rainy": "Schneeregen", sunny: "sonnig", windy: "windig", "windy-variant": "windig, bewölkt",
};
const SOURCE_TEXT = {
  forecast: "PV-Prognose-Sensor", weather: "Wettervorhersage × Sonnenstand", clear_sky: "Sonnenstand (ohne Wetterdaten)",
  night: "nur Entladung bis Sonnenaufgang",
};

const STYLE = `
  :host { display:flex; flex-direction:column; height:100%; background:var(--primary-background-color,#fafafa);
    color:var(--primary-text-color,#212121); font-family:var(--paper-font-body1_-_font-family, Roboto, sans-serif);
    --c-pv:#f2a600; --c-house:#257de0; --c-bat:#00b894; --c-grid:#6a4ce2; }
  :host(.dark) { --c-pv:#d28e05; --c-house:#338ced; --c-bat:#00a888; --c-grid:#9887ef; }
  * { box-sizing:border-box; }
  .toolbar { height:56px; flex:none; display:flex; align-items:center; gap:12px; padding:0 16px;
    background:var(--app-header-background-color,var(--primary-color,#03a9f4)); color:var(--app-header-text-color,#fff);
    font-size:20px; }
  .toolbar button { background:none; border:0; color:inherit; font-size:22px; cursor:pointer; padding:4px 8px; }
  .toolbar .tsub { font-size:14px; opacity:.8; }
  .toolbar .logo { flex:0 0 auto; margin-right:-4px; }
  .toolbar .sp { flex:1; }
  .toolbar .live { font-size:13px; display:flex; align-items:center; gap:6px; opacity:.9; }
  .toolbar .live .dot { width:9px; height:9px; border-radius:50%; background:#bdbdbd; }
  .toolbar .live.on .dot { background:#69f0ae; box-shadow:0 0 0 3px rgba(105,240,174,.3); }
  .main { flex:1; overflow:auto; padding:20px 24px 32px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(340px, 1fr)); gap:16px; max-width:1500px; }
  .grid { grid-auto-flow:dense; }
  .w2 { grid-column:span 2; }
  .full { grid-column:1 / -1; }
  @media (max-width: 760px) { .w2, .full { grid-column:span 1; } .main { padding:12px; } }
  .empty { color:var(--secondary-text-color); padding:40px; text-align:center; }

  .blk { border-radius:10px; padding:12px 14px; background:var(--card-background-color,#fff);
    border:1px solid var(--divider-color,#e0e0e0); border-left:4px solid var(--primary-color,#03a9f4); min-width:0; }
  .blk.pv { border-left-color:var(--c-pv); } .blk.house { border-left-color:var(--c-house); }
  .blk.bat { border-left-color:var(--c-bat); } .blk.grid { border-left-color:var(--c-grid); }
  .blk .k { font-size:11px; letter-spacing:.02em; color:var(--secondary-text-color); margin-bottom:2px; text-transform:uppercase; }
  .blk .t { font-size:15px; font-weight:500; margin-bottom:8px; display:flex; align-items:center; gap:8px; }
  .blk .t .r { margin-left:auto; font-size:12px; font-weight:400; color:var(--secondary-text-color); }
  .d { font-size:12px; color:var(--secondary-text-color); line-height:1.45; }
  .big { font-size:28px; font-weight:500; font-variant-numeric:tabular-nums; line-height:1.1; }
  .mid { font-size:18px; font-weight:500; font-variant-numeric:tabular-nums; }
  .val { display:flex; justify-content:space-between; gap:10px; font-size:13px; margin-top:6px; color:var(--secondary-text-color); }
  .val b { font-weight:500; color:var(--primary-text-color); font-variant-numeric:tabular-nums; text-align:right; }
  .lamps { display:flex; flex-wrap:wrap; gap:6px 14px; margin-top:10px; }
  .lamp { display:inline-flex; align-items:center; gap:6px; font-size:13px; color:var(--secondary-text-color); }
  .lamp .dot { width:12px; height:12px; border-radius:50%; border:1px solid var(--divider-color,#ccc);
    background:var(--disabled-text-color,#bdbdbd); }
  .lamp.on { color:var(--primary-text-color); font-weight:500; }
  .lamp.on .dot { background:var(--success-color,#43a047); border-color:var(--success-color,#43a047);
    box-shadow:0 0 0 3px color-mix(in srgb, var(--success-color,#43a047) 25%, transparent); }
  .lamp.warn.on .dot { background:var(--warning-color,#ffa600); border-color:var(--warning-color,#ffa600);
    box-shadow:0 0 0 3px color-mix(in srgb, var(--warning-color,#ffa600) 25%, transparent); }
  .pbar { position:relative; height:20px; border-radius:6px; background:var(--secondary-background-color,#eee); margin-top:4px; overflow:hidden; }
  .pbar div { position:absolute; inset:0 auto 0 0; border-radius:0 4px 4px 0; transition:width .4s; }
  .pbar span { position:relative; font-size:12px; padding-left:8px; line-height:20px; font-weight:500; }

  /* Akku */
  .batwrap { display:grid; grid-template-columns:150px 1fr; gap:16px; align-items:center; }
  @media (max-width: 420px) { .batwrap { grid-template-columns:1fr; justify-items:center; } }
  .batsvg text { font-family:inherit; }

  /* Module */
  .mods { display:grid; grid-template-columns:repeat(2, 1fr); gap:10px; }
  .mod { border:1px solid var(--divider-color,#e0e0e0); border-radius:8px; padding:8px 10px; }
  .mod .n { font-size:12px; color:var(--secondary-text-color); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .mod .p { font-size:20px; font-weight:500; font-variant-numeric:tabular-nums; }
  .mod .pbar { height:8px; } .mod .pct { font-size:11px; color:var(--secondary-text-color); margin-top:3px; }
  .sum { display:flex; align-items:baseline; gap:10px; margin-bottom:10px; flex-wrap:wrap; }

  /* Phasen */
  .ph { display:grid; grid-template-columns:34px 1fr 80px; gap:8px; align-items:center; margin-top:8px; font-size:13px; }
  .ph b { font-weight:500; } .ph .v { text-align:right; font-variant-numeric:tabular-nums; font-weight:500; }
  .ph .pbar { height:16px; margin:0; }
  .tag { font-size:11px; padding:1px 7px; border-radius:10px; background:color-mix(in srgb, var(--c-pv) 22%, transparent); }

  /* Fluss */
  .flow svg { width:100%; height:auto; display:block; }
  .flow .ln { fill:none; stroke:var(--divider-color,#ccc); stroke-width:3; }
  .flow .act { fill:none; stroke-width:3; stroke-dasharray:6 10; stroke-linecap:round; animation:dash 1.1s linear infinite; }
  .flow .act.rev { animation-direction:reverse; }
  @keyframes dash { to { stroke-dashoffset:-16; } }
  .flow .node { fill:var(--card-background-color,#fff); stroke-width:3; }
  .flow text { font-family:inherit; fill:var(--primary-text-color); }
  .flow .lbl { font-size:13px; font-weight:500; } .flow .sub { font-size:11px; fill:var(--secondary-text-color); }
  .flow .fv { font-size:12px; font-weight:500; }

  /* Wetter */
  .wnow { display:flex; align-items:center; gap:12px; }
  .wnow ha-icon { --mdc-icon-size:44px; color:var(--c-pv); }
  .hours { display:flex; gap:4px; overflow-x:auto; margin-top:10px; padding-bottom:4px; }
  .hr { flex:0 0 52px; text-align:center; font-size:11px; color:var(--secondary-text-color); border-radius:8px; padding:4px 0;
    background:var(--secondary-background-color,#f3f3f3); }
  .hr ha-icon { --mdc-icon-size:20px; color:var(--primary-text-color); display:block; margin:2px auto; }
  .hr b { display:block; color:var(--primary-text-color); font-weight:500; }
  .fc { display:grid; grid-template-columns:auto 1fr; gap:14px; align-items:center; margin-top:12px;
    border-top:1px solid var(--divider-color,#e0e0e0); padding-top:12px; }

  /* Ringe */
  .rings { display:flex; gap:18px; flex-wrap:wrap; justify-content:space-around; }
  .ring { text-align:center; font-size:12px; color:var(--secondary-text-color); }
  .ring text { font-family:inherit; }

  /* Tabelle */
  .tbl { border-collapse:collapse; width:100%; font-size:13px; }
  .tbl th { text-align:right; font-weight:500; color:var(--secondary-text-color); padding:4px 8px; font-size:12px; }
  .tbl th:first-child, .tbl td:first-child { text-align:left; }
  .tbl td { padding:5px 8px; border-top:1px solid var(--divider-color,#eee); text-align:right; font-variant-numeric:tabular-nums; }
  .tbl tr.em td { font-weight:500; }
  .sw { display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:6px; vertical-align:-1px; }

  /* Diagramme */
  .seg { display:inline-flex; border:1px solid var(--divider-color,#ccc); border-radius:8px; overflow:hidden; }
  .seg button { font:inherit; font-size:12px; padding:4px 10px; border:0; background:var(--card-background-color,#fff); color:inherit;
    cursor:pointer; border-right:1px solid var(--divider-color,#ddd); }
  .seg button:last-child { border-right:0; }
  .seg button.sel { background:var(--primary-color,#03a9f4); color:var(--text-primary-color,#fff); }
  .chart { position:relative; }
  .chart svg { width:100%; height:auto; display:block; overflow:visible; }
  .chart text { font-family:inherit; font-size:11px; fill:var(--secondary-text-color); }
  .chart .gl { stroke:var(--divider-color,#e0e0e0); stroke-width:1; }
  .chart .xh { stroke:var(--secondary-text-color); stroke-width:1; stroke-dasharray:3 3; }
  .legend { display:flex; gap:14px; font-size:12px; color:var(--secondary-text-color); margin:4px 0 6px; flex-wrap:wrap; }
  .tip { position:absolute; pointer-events:none; background:var(--card-background-color,#fff); color:var(--primary-text-color);
    border:1px solid var(--divider-color,#ddd); border-radius:8px; padding:6px 9px; font-size:12px; white-space:nowrap;
    box-shadow:0 4px 14px rgba(0,0,0,.15); z-index:2; display:none; }
  .tip b { font-weight:500; }
`;

/* Logo: Sonne über Akku (Linienstil wie das Cherry-Tools-Logo) */
const LOGO = `<svg class="logo" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
  <circle cx="12" cy="7" r="3.2" fill="currentColor"/>
  <g stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
    <path d="M12 1.2v1.3M6.2 3.2l.9.9M17.8 3.2l-.9.9M4.3 8.4h1.3M18.4 8.4h1.3"/></g>
  <rect x="5" y="12.5" width="14" height="9" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/>
  <rect x="19.6" y="15.3" width="1.8" height="3.4" rx=".6" fill="currentColor"/>
  <rect x="7" y="14.5" width="7.5" height="5" rx="1" fill="currentColor"/></svg>`;

class SolixViewPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._hist = null;
    this._histRev = -1;
    this._range = "days";
    this._connected = false;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this.classList.toggle("dark", !!(hass.themes && hass.themes.darkMode));
    if (first) { this._build(); this._subscribe(); }
  }
  set narrow(v) { this._narrow = v; this._renderToolbar(); }
  set panel(_p) {}

  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
    if (!this._ro) {
      let last = 0;
      this._ro = new ResizeObserver((ents) => {
        const w = Math.round(ents[0].contentRect.width);
        if (Math.abs(w - last) > 8) { last = w; clearTimeout(this._rt); this._rt = setTimeout(() => this._renderCharts(), 150); }
      });
    }
    requestAnimationFrame(() => { const m = this.shadowRoot.querySelector(".main"); if (m) this._ro.observe(m); });
    this._histTimer = setInterval(() => this._loadHistory(), 5 * 60 * 1000);
  }
  disconnectedCallback() {
    clearInterval(this._histTimer);
    if (this._ro) this._ro.disconnect();
    if (this._unsub) { this._unsub.then((u) => u()).catch(() => {}); this._unsub = null; }
  }

  _subscribe() {
    if (!this._hass || this._unsub) return;
    this._unsub = this._hass.connection.subscribeMessage((d) => this._onData(d), { type: `${DOMAIN}/subscribe` });
    this._unsub.catch((e) => {
      this._unsub = null;
      this._error = e && e.message ? e.message : "Solix View ist nicht eingerichtet";
      this._renderAll();
    });
  }

  async _loadHistory() {
    if (!this._hass) return;
    try {
      this._hist = await this._hass.callWS({ type: `${DOMAIN}/history` });
      this._renderCharts();
    } catch (e) { /* noch nicht bereit */ }
  }

  _onData(d) {
    this._data = d;
    this._error = null;
    this._connected = true;
    this._renderToolbar();
    if (d.series_rev !== this._histRev) { this._histRev = d.series_rev; this._loadHistory(); }
    this._renderAll();
  }

  // --------------------------------------------------------------- Aufbau
  _build() {
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <div class="toolbar"></div>
      <div class="main"><div class="grid">
        <div class="blk w2 flow" id="flow"></div>
        <div class="blk bat" id="bat"></div>
        <div class="blk pv" id="pv"></div>
        <div class="blk house" id="house"></div>
        <div class="blk grid" id="gridc"></div>
        <div class="blk w2" id="weather"></div>
        <div class="blk" id="aut"></div>
        <div class="blk full" id="hist24"></div>
        <div class="blk full" id="energy"></div>
      </div></div>`;
    this._renderToolbar();
    this._renderAll();
  }

  _renderToolbar() {
    const tb = this.shadowRoot && this.shadowRoot.querySelector(".toolbar");
    if (!tb) return;
    tb.innerHTML = `${this._narrow ? '<button class="menu" title="Menü">☰</button>' : ""}${LOGO}
      <span>Solix View</span><span class="tsub">Anker Solix · Energie</span><span class="sp"></span>
      <span class="live ${this._connected ? "on" : ""}"><span class="dot"></span>${this._connected ? "live" : "verbinde …"}</span>`;
    const m = tb.querySelector(".menu");
    if (m) m.onclick = () => this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
  }

  _el(id) { return this.shadowRoot.getElementById(id); }

  _renderAll() {
    if (!this.shadowRoot.querySelector(".grid")) return;
    if (this._error || !this._data) {
      this._el("flow").innerHTML = `<div class="empty">${esc(this._error || "Lade Daten …")}</div>`;
      return;
    }
    this._renderFlow();
    this._renderBattery();
    this._renderPV();
    this._renderHouse();
    this._renderGrid();
    this._renderWeather();
    this._renderAutarky();
    if (!this._hist) this._renderCharts();
  }

  // --------------------------------------------------------------- Energiefluss
  _renderFlow() {
    const n = this._data.now;
    const line = (path, w, color, rev) => {
      const on = Math.abs(w || 0) >= 5;
      return `<path class="ln" d="${path}"/>${on ? `<path class="act ${rev ? "rev" : ""}" d="${path}" style="stroke:${color}"/>` : ""}`;
    };
    const node = (x, y, color, icon, lbl, sub) => `
      <circle class="node" cx="${x}" cy="${y}" r="34" style="stroke:${color}"/>
      <foreignObject x="${x - 14}" y="${y - 22}" width="28" height="28"><ha-icon icon="${icon}" style="color:${color};--mdc-icon-size:28px"></ha-icon></foreignObject>
      <text class="lbl" x="${x}" y="${y + 18}" text-anchor="middle">${esc(lbl)}</text>
      ${sub ? `<text class="sub" x="${x}" y="${y + 52}" text-anchor="middle">${esc(sub)}</text>` : ""}`;
    const bat = n.bat || 0;
    const grid = n.grid || 0;
    // Koordinaten: breit = PV links oben, Akku links unten, Haus Mitte, Netz rechts; schmal = Netz unter dem Haus
    const host = this._el("flow");
    const compact = (host.clientWidth || 700) < 520;
    const VW = compact ? 360 : 690, VH = compact ? 370 : 250;
    const P = compact ? [80, 60] : [90, 60], B = compact ? [80, 230] : [90, 190];
    const H = compact ? [270, 145] : [360, 125], N = compact ? [270, 310] : [600, 125];
    const bh = `M${B[0] + 34} ${B[1]} C ${(B[0] + H[0]) / 2} ${B[1]}, ${(B[0] + H[0]) / 2} ${H[1]}, ${H[0] - 34} ${H[1]}`;
    const gp = compact ? `M${N[0]} ${N[1] - 34} L${H[0]} ${H[1] + 52}` : `M${N[0] - 34} ${N[1]} L${H[0] + 34} ${H[1]}`;
    const gl = compact ? [N[0] - 10, (H[1] + N[1]) / 2 + 20, "end"] : [(H[0] + N[0]) / 2, H[1] - 10, "middle"];
    host.innerHTML = `
      <div class="k">Energiefluss</div><div class="t">Jetzt<span class="r">${hm(new Date().toISOString())}</span></div>
      <svg viewBox="0 0 ${VW} ${VH}" role="img" aria-label="Energiefluss">
        ${line(`M${P[0]} ${P[1] + 34} L${B[0]} ${B[1] - 34}`, n.pv, "var(--c-pv)", false)}
        ${line(bh, n.sb_out, "var(--c-bat)", false)}
        ${line(gp, grid, "var(--c-grid)", grid < 0)}
        <text class="fv" x="${P[0] + 12}" y="${(P[1] + B[1]) / 2 + 4}">${W(n.pv)}</text>
        <text class="fv" x="${(B[0] + H[0]) / 2 + 10}" y="${(B[1] + H[1]) / 2 + 26}" text-anchor="middle">${W(n.sb_out)}</text>
        <text class="fv" x="${gl[0]}" y="${gl[1]}" text-anchor="${gl[2]}">${grid < -5 ? "Einspeisung " + W(-grid) : grid > 5 ? "Bezug " + W(grid) : "0 W"}</text>
        ${node(P[0], P[1], "var(--c-pv)", "mdi:solar-power-variant", W(n.pv), "")}
        ${node(B[0], B[1], "var(--c-bat)", bat > 15 ? "mdi:battery-charging" : "mdi:battery", PCT(n.soc), bat > 15 ? `lädt ${W(bat)}` : bat < -15 ? `entlädt ${W(-bat)}` : "Ruhe")}
        ${node(H[0], H[1], "var(--c-house)", "mdi:home-lightning-bolt", W(n.house), "Haus")}
        ${node(N[0], N[1], "var(--c-grid)", "mdi:transmission-tower", W(Math.abs(grid)), "Netz")}
      </svg>`;
  }

  // --------------------------------------------------------------- Akku
  _batterySvg(soc, min, max, w = 120, h = 210, minSoc = 0) {
    const x = 14, y = 18, bw = w - 28, bh = h - 30;
    const fillH = soc === null ? 0 : (bh - 8) * clamp(soc, 0, 100) / 100;
    const color = soc === null ? "var(--disabled-text-color,#bdbdbd)" : soc < 20 ? "var(--error-color,#db4437)" :
      soc < 40 ? "var(--warning-color,#ffa600)" : "var(--c-bat)";
    const yOf = (v) => y + 4 + (bh - 8) * (1 - clamp(v, 0, 100) / 100);
    const band = min !== null && max !== null ? `
      <rect x="${x + bw + 6}" y="${yOf(max)}" width="6" height="${Math.max(yOf(min) - yOf(max), 2)}" rx="3"
        fill="color-mix(in srgb, var(--c-bat) 45%, transparent)"/>
      <line x1="${x}" x2="${x + bw + 12}" y1="${yOf(max)}" y2="${yOf(max)}" stroke="var(--primary-text-color)" stroke-width="1.2" stroke-dasharray="3 3"/>
      <line x1="${x}" x2="${x + bw + 12}" y1="${yOf(min)}" y2="${yOf(min)}" stroke="var(--primary-text-color)" stroke-width="1.2" stroke-dasharray="3 3"/>
      <text x="${x + bw + 16}" y="${yOf(max) + 4}" font-size="11" fill="var(--secondary-text-color)">max</text>
      <text x="${x + bw + 16}" y="${yOf(min) + 4}" font-size="11" fill="var(--secondary-text-color)">min</text>` : "";
    const reserve = minSoc > 0 ? `<line x1="${x + 4}" x2="${x + bw - 4}" y1="${yOf(minSoc)}" y2="${yOf(minSoc)}"
      stroke="var(--error-color,#db4437)" stroke-width="1" opacity=".6"/>` : "";
    return `<svg class="batsvg" viewBox="0 0 ${w + 30} ${h}" width="${w + 30}" height="${h}" role="img" aria-label="Akku ${PCT(soc)}">
      <rect x="${x + bw / 2 - 16}" y="${y - 8}" width="32" height="10" rx="3" fill="var(--divider-color,#bbb)"/>
      <rect x="${x}" y="${y}" width="${bw}" height="${bh}" rx="12" fill="var(--secondary-background-color,#f0f0f0)"
        stroke="var(--divider-color,#bbb)" stroke-width="2"/>
      <rect x="${x + 4}" y="${y + 4 + (bh - 8) - fillH}" width="${bw - 8}" height="${fillH}" rx="8" fill="${color}"/>
      ${reserve}${band}
      <text x="${x + bw / 2}" y="${y + bh / 2 + Math.round(clamp(bw / 3.3, 13, 26) / 3)}" text-anchor="middle" font-size="${Math.round(clamp(bw / 3.3, 13, 26))}" font-weight="500"
        fill="var(--primary-text-color)" style="paint-order:stroke;stroke:var(--card-background-color,#fff);stroke-width:4px">${soc === null ? "–" : nf(soc)}%</text>
    </svg>`;
  }

  _renderBattery() {
    const n = this._data.now;
    const bat = n.bat || 0;
    const state = bat > 15 ? "lädt" : bat < -15 ? "entlädt" : "Ruhe";
    const rest = n.full_h != null ? `voll in ${dur(n.full_h)}` : n.empty_h != null ? `leer in ${dur(n.empty_h)}` : null;
    this._el("bat").innerHTML = `
      <div class="k">Akku</div><div class="t">Füllstand<span class="r">${nf(n.capacity_kwh, 2)} kWh Kapazität</span></div>
      <div class="batwrap">
        <div>${this._batterySvg(n.soc, n.soc_min, n.soc_max, 120, 210, n.min_soc)}</div>
        <div>
          <div class="big">${PCT(n.soc)}</div>
          <div class="d">${n.stored_kwh != null ? `${nf(n.stored_kwh, 2)} kWh gespeichert` : ""}</div>
          <div class="val">Minimum 24 h<b>${PCT(n.soc_min)}</b></div>
          <div class="val">Maximum 24 h<b>${PCT(n.soc_max)}</b></div>
          <div class="val">Leistung<b>${bat > 15 ? "+" : bat < -15 ? "−" : ""}${W(Math.abs(bat))}</b></div>
          <div class="val">${n.full_h != null ? "Zeit bis voll" : "Zeit bis leer"}<b>${dur(n.full_h != null ? n.full_h : n.empty_h) || "–"}</b></div>
          <div class="val">Ausgabe ans Haus<b>${W(n.sb_out)}</b></div>
          <div class="lamps">
            <span class="lamp ${bat > 15 ? "on" : ""}"><span class="dot"></span>lädt</span>
            <span class="lamp warn ${bat < -15 ? "on" : ""}"><span class="dot"></span>entlädt</span>
            <span class="lamp ${n.soc >= 99.5 ? "on" : ""}"><span class="dot"></span>voll</span>
          </div>
        </div>
      </div>
      <div class="chart" id="socchart"></div>
      <div class="d">${esc(rest ? `Bei gleicher Leistung ${rest} (${state}).` : `Akku ${state}.`)} Reserve ${PCT(n.min_soc)}.</div>`;
    this._renderSocChart();
  }

  // --------------------------------------------------------------- Solar
  _renderPV() {
    const n = this._data.now, t = this._data.today;
    const mods = n.modules || [];
    const wp = n.module_wp || 450;
    this._el("pv").innerHTML = `
      <div class="k">Photovoltaik</div><div class="t">Solarmodule<span class="r">heute ${KWH(t.pv)}</span></div>
      <div class="sum"><span class="big">${W(n.pv)}</span><span class="d">gesamt · ${PCT(n.peak_wp ? 100 * n.pv / n.peak_wp : null)} der Spitzenleistung</span></div>
      <div class="pbar"><div style="width:${clamp(n.peak_wp ? 100 * n.pv / n.peak_wp : 0, 0, 100)}%;background:var(--c-pv)"></div><span>${W(n.pv)} / ${W(n.peak_wp)}</span></div>
      <div class="mods" style="margin-top:12px">${mods.length ? mods.map((m) => {
        const p = m.power;
        const pct = p == null ? 0 : clamp(100 * p / wp, 0, 100);
        return `<div class="mod" title="${esc(m.entity)}"><div class="n">${esc(m.name)}</div>
          <div class="p">${W(p)}</div>
          <div class="pbar"><div style="width:${pct}%;background:var(--c-pv)"></div></div>
          <div class="pct">${p == null ? "keine Daten" : `${nf(pct)} % von ${nf(wp)} Wp`}</div></div>`;
      }).join("") : `<div class="d">Keine Modul-Sensoren zugeordnet (Einstellungen → Solix View → Konfigurieren).</div>`}</div>`;
  }

  // --------------------------------------------------------------- Haus
  _renderHouse() {
    const n = this._data.now, t = this._data.today;
    const ph = n.phases || [];
    const has = ph.some((v) => v !== null);
    const scale = Math.max(1500, ...ph.map((v) => Math.abs(v || 0)));
    this._el("house").innerHTML = `
      <div class="k">Haus</div><div class="t">Verbrauch<span class="r">heute ${KWH(t.house)}</span></div>
      <div class="sum"><span class="big">${W(n.house)}</span><span class="d">gesamt</span></div>
      ${has ? ph.map((v, i) => `<div class="ph"><b>L${i + 1}</b>
        <div class="pbar"><div style="width:${v == null ? 0 : clamp(100 * Math.max(v, 0) / scale, 0, 100)}%;background:var(--c-house)"></div></div>
        <span class="v">${W(v)}</span></div>`).join("") : `<div class="d">Keine Phasen-Sensoren zugeordnet.</div>`}
      ${has && n.phase_mode === "grid" ? `<div class="d" style="margin-top:10px"><span class="tag">L${n.feed_phase}</span>
        Solarbank speist auf L${n.feed_phase} ein; deren ${W(n.sb_out)} sind dort im Verbrauch enthalten.</div>` : ""}
      <div class="val">Monat<b>${KWH(this._data.month.house)}</b></div>`;
  }

  // --------------------------------------------------------------- Netz
  _renderGrid() {
    const n = this._data.now, t = this._data.today, m = this._data.month;
    this._el("gridc").innerHTML = `
      <div class="k">Netz</div><div class="t">Bezug und Einspeisung</div>
      <div class="sum"><span class="big">${n.exp > 5 ? "−" : ""}${W(n.exp > 5 ? n.exp : n.imp)}</span>
        <span class="d">${n.exp > 5 ? "Einspeisung" : n.imp > 5 ? "Bezug" : "ausgeglichen"}</span></div>
      <div class="lamps">
        <span class="lamp warn ${n.imp > 5 ? "on" : ""}"><span class="dot"></span>Bezug</span>
        <span class="lamp ${n.exp > 5 ? "on" : ""}"><span class="dot"></span>Einspeisung</span>
      </div>
      <table class="tbl" style="margin-top:10px"><tr><th></th><th>Heute</th><th>Monat</th></tr>
        <tr><td>Netzbezug</td><td>${KWH(t.imp)}</td><td>${KWH(m.imp)}</td></tr>
        <tr><td>Einspeisung</td><td>${KWH(t.exp)}</td><td>${KWH(m.exp)}</td></tr>
        <tr><td>Kosten Bezug</td><td>${EUR(t.imp * (this._data.price || 0))}</td><td>${EUR(m.imp * (this._data.price || 0))}</td></tr>
        <tr><td>Vergütung</td><td>${EUR(t.exp * (this._data.feed_in || 0))}</td><td>${EUR(m.exp * (this._data.feed_in || 0))}</td></tr>
      </table>`;
  }

  // --------------------------------------------------------------- Wetter & Prognose
  _renderWeather() {
    const f = this._data.forecast || {};
    const w = f.weather;
    const n = this._data.now;
    const target = f.target === "sunrise" ? "Sonnenaufgang" : "Sonnenuntergang";
    const delta = f.soc != null && n.soc != null ? f.soc - n.soc : null;
    this._el("weather").innerHTML = `
      <div class="k">Wetter</div><div class="t">${esc(w ? w.name || "Wetter" : "Wetter")}
        <span class="r">☀ ${hm(f.sunrise)} · ☾ ${hm(f.sunset)}</span></div>
      ${w ? `<div class="wnow"><ha-icon icon="${WEATHER_ICON[w.condition] || "mdi:weather-cloudy"}"></ha-icon>
        <div><div class="mid">${w.temperature != null ? nf(w.temperature, 1) + " " + esc(w.unit || "°C") : ""}</div>
        <div class="d">${esc(WEATHER_TEXT[w.condition] || w.condition)}${w.cloud_coverage != null ? ` · ${nf(w.cloud_coverage)} % Wolken` : ""}</div></div></div>`
        : `<div class="d">Keine Wetter-Entität zugeordnet.</div>`}
      ${(f.hourly || []).length ? `<div class="hours">${f.hourly.map((h) => `<div class="hr">${hm(h.t)}
        <ha-icon icon="${WEATHER_ICON[h.condition] || "mdi:weather-cloudy"}"></ha-icon>
        <b>${h.temperature != null ? nf(h.temperature) + "°" : ""}</b>${nf(h.clouds)} %</div>`).join("")}</div>` : ""}
      ${f.soc != null ? `<div class="fc">
          <div>${this._batterySvg(f.soc, null, null, 64, 110)}</div>
          <div><div class="d">Prognose Akku bei ${target} (${hm(f.at)})</div>
            <div class="big">${PCT(f.soc)}</div>
            <div class="d">${delta != null ? `${delta >= 0 ? "+" : "−"}${nf(Math.abs(delta))} Prozentpunkte gegenüber jetzt` : ""}</div>
            ${f.target === "sunset" ? `<div class="val">PV erwartet bis dahin<b>${KWH(f.pv_kwh)}</b></div>` : ""}
            <div class="val">Ausgabe ans Haus ⌀ ${W(f.out_w)}<b>${KWH(f.out_kwh)}</b></div>
            <div class="d" style="margin-top:4px">Quelle: ${esc(SOURCE_TEXT[f.source] || f.source || "")}</div>
          </div></div>` : `<div class="d" style="margin-top:10px">Keine Prognose (Akkustand oder Sonnenzeiten fehlen).</div>`}`;
  }

  // --------------------------------------------------------------- Autarkie
  _ring(v, color, label, sub) {
    const r = 46, c = 2 * Math.PI * r;
    const p = v == null ? 0 : clamp(v, 0, 100) / 100;
    return `<div class="ring"><svg viewBox="0 0 120 120" width="120" height="120" role="img" aria-label="${esc(label)} ${PCT(v)}">
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="var(--secondary-background-color,#eee)" stroke-width="12"/>
      <circle cx="60" cy="60" r="${r}" fill="none" stroke="${color}" stroke-width="12" stroke-linecap="round"
        stroke-dasharray="${c * p} ${c}" transform="rotate(-90 60 60)"/>
      <text x="60" y="66" text-anchor="middle" font-size="22" font-weight="500" fill="var(--primary-text-color)">${v == null ? "–" : nf(v) + "%"}</text>
    </svg><div style="color:var(--primary-text-color);font-weight:500">${esc(label)}</div><div>${esc(sub)}</div></div>`;
  }

  _renderAutarky() {
    const t = this._data.today, m = this._data.month, y = this._data.year;
    const verdict = (v) => v == null ? "noch keine Daten" : v >= 90 ? "nahezu autark" : v >= 60 ? "überwiegend selbst versorgt" :
      v >= 30 ? "teilweise selbst versorgt" : "überwiegend Netzstrom";
    this._el("aut").innerHTML = `
      <div class="k">Auswertung</div><div class="t">Autarkie und Eigenverbrauch<span class="r">heute</span></div>
      <div class="rings">
        ${this._ring(t.autarky, "var(--success-color,#43a047)", "Autarkie", verdict(t.autarky))}
        ${this._ring(t.self_consumption, "var(--c-pv)", "Eigenverbrauch", "der PV-Energie selbst genutzt")}
      </div>
      <table class="tbl" style="margin-top:10px"><tr><th></th><th>Heute</th><th>Monat</th><th>Jahr</th></tr>
        <tr><td>Autarkie</td><td>${PCT(t.autarky)}</td><td>${PCT(m.autarky)}</td><td>${PCT(y.autarky)}</td></tr>
        <tr><td>Eigenverbrauch</td><td>${PCT(t.self_consumption)}</td><td>${PCT(m.self_consumption)}</td><td>${PCT(y.self_consumption)}</td></tr>
        <tr class="em"><td>Ersparnis</td><td>${EUR(t.savings)}</td><td>${EUR(m.savings)}</td><td>${EUR(y.savings)}</td></tr>
      </table>
      <div class="d" style="margin-top:6px">Autarkie = Anteil des Verbrauchs ohne Netzbezug. Eigenverbrauch = Anteil der PV-Energie,
        der nicht eingespeist wurde. Ersparnis = vermiedener Bezug × ${nf(this._data.price, 3)} €/kWh + Einspeisung × ${nf(this._data.feed_in, 3)} €/kWh.</div>`;
  }

  // --------------------------------------------------------------- Diagramme
  _renderCharts() {
    if (this._data) this._renderFlow();
    this._renderSocChart();
    this._renderHist24();
    this._renderEnergy();
  }

  /* Liniendiagramm mit Fadenkreuz-Tooltip. series: [{key,name,color,unit,fmt}] */
  _lineChart(host, pts, series, opts = {}) {
    if (!host) return;
    const Wd = Math.max(host.clientWidth || 680, 260), Hd = opts.height || 200, L = 44, R = 10, T = 10, B = 22;
    if (!pts || pts.length < 2) { host.innerHTML = `<div class="d">${esc(opts.empty || "Verlauf wird gesammelt …")}</div>`; return; }
    const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
    let ymax = opts.ymax != null ? opts.ymax : Math.max(10, ...pts.flatMap((p) => series.map((s) => p[s.key] || 0)));
    let ymin = opts.ymin != null ? opts.ymin : Math.min(0, ...pts.flatMap((p) => series.map((s) => p[s.key] || 0)));
    if (opts.ymax == null) { const mag = Math.pow(10, Math.floor(Math.log10(ymax))); ymax = Math.ceil(ymax / mag) * mag; }
    const x = (t) => L + (Wd - L - R) * (t - t0) / Math.max(t1 - t0, 1);
    const y = (v) => T + (Hd - T - B) * (1 - (v - ymin) / Math.max(ymax - ymin, 1));
    if (ymin < 0 && opts.ymin == null) { const mag = Math.pow(10, Math.floor(Math.log10(-ymin))); ymin = -Math.ceil(-ymin / mag) * mag; }
    const ticks = ymin < 0 ? [ymin, 0, ymax] : [ymin, ymin + (ymax - ymin) / 2, ymax];
    const grid = ticks.map((v) => `<line class="gl" x1="${L}" x2="${Wd - R}" y1="${y(v)}" y2="${y(v)}"/>
      <text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${opts.yfmt ? opts.yfmt(v) : nf(v)}</text>`).join("");
    const xt = [];
    for (let h = Math.ceil(t0 / 21600) * 21600; h <= t1; h += 21600) xt.push(h);
    const xl = xt.map((t) => `<text x="${x(t)}" y="${Hd - 4}" text-anchor="middle">${new Date(t * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })}</text>`).join("");
    const paths = series.map((s) => {
      const d = pts.filter((p) => p[s.key] != null).map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p[s.key]).toFixed(1)}`).join("");
      return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round"/>`;
    }).join("");
    const extra = opts.extra ? opts.extra(x, y) : "";
    host.innerHTML = `${series.length > 1 ? `<div class="legend">${series.map((s) => `<span><span class="sw" style="background:${s.color}"></span>${esc(s.name)}</span>`).join("")}</div>` : ""}
      <svg viewBox="0 0 ${Wd} ${Hd}" width="${Wd}" height="${Hd}">${grid}${xl}${paths}${extra}
        <line class="xh" y1="${T}" y2="${Hd - B}" x1="-10" x2="-10" style="display:none"/>
        <rect x="${L}" y="${T}" width="${Wd - L - R}" height="${Hd - T - B}" fill="transparent" class="hit"/></svg>
      <div class="tip"></div>`;
    const svg = host.querySelector("svg"), tip = host.querySelector(".tip"), xh = host.querySelector(".xh");
    const move = (ev) => {
      const r = svg.getBoundingClientRect();
      const vx = (ev.clientX - r.left) * Wd / r.width;
      const t = t0 + (vx - L) / (Wd - L - R) * (t1 - t0);
      let best = pts[0];
      for (const p of pts) if (Math.abs(p.t - t) < Math.abs(best.t - t)) best = p;
      xh.setAttribute("x1", x(best.t)); xh.setAttribute("x2", x(best.t)); xh.style.display = "";
      tip.innerHTML = `<b>${new Date(best.t * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })}</b><br>` +
        series.map((s) => `<span class="sw" style="background:${s.color}"></span>${esc(s.name)}: <b>${s.fmt(best[s.key])}</b>`).join("<br>");
      tip.style.display = "block";
      const px = x(best.t) * r.width / Wd;
      tip.style.left = `${clamp(px + 12, 0, r.width - tip.offsetWidth)}px`;
      tip.style.top = `${opts.legendOffset || 20}px`;
    };
    svg.addEventListener("pointermove", move);
    svg.addEventListener("pointerleave", () => { tip.style.display = "none"; xh.style.display = "none"; });
  }

  _renderSocChart() {
    const host = this._el("socchart");
    if (!host || !this._hist) return;
    const pts = (this._hist.soc || []).map(([t, v]) => ({ t, soc: v }));
    const n = this._data && this._data.now;
    if (n && n.soc != null) pts.push({ t: Date.now() / 1000, soc: n.soc });
    let mn = null, mx = null;
    for (const p of pts) { if (!mn || p.soc < mn.soc) mn = p; if (!mx || p.soc > mx.soc) mx = p; }
    this._lineChart(host, pts, [{ key: "soc", name: "Akku", color: "var(--c-bat)", fmt: (v) => PCT(v) }], {
      height: 110, ymin: 0, ymax: 100, yfmt: (v) => `${nf(v)}%`, empty: "Verlauf der letzten 24 h wird gesammelt …",
      extra: (x, y) => [mn, mx].filter(Boolean).map((p, i) => `<circle cx="${x(p.t)}" cy="${y(p.soc)}" r="4.5" fill="var(--c-bat)"
        stroke="var(--card-background-color,#fff)" stroke-width="2"/><text x="${x(p.t)}" y="${y(p.soc) + (i ? -9 : 16)}" text-anchor="middle"
        style="fill:var(--primary-text-color)">${i ? "max" : "min"} ${nf(p.soc)}%</text>`).join(""),
    });
  }

  _renderHist24() {
    const host = this._el("hist24");
    if (!host) return;
    host.innerHTML = `<div class="k">Verlauf</div><div class="t">Leistung der letzten 24 Stunden<span class="r">5-Minuten-Mittel</span></div><div class="chart"></div>`;
    const pts = (this._hist && this._hist.series) || [];
    this._lineChart(host.querySelector(".chart"), pts, [
      { key: "pv", name: "PV", color: "var(--c-pv)", fmt: W },
      { key: "house", name: "Haus", color: "var(--c-house)", fmt: W },
      { key: "grid", name: "Netz (+ Bezug / − Einspeisung)", color: "var(--c-grid)", fmt: W },
    ], { height: 220, yfmt: (v) => (Math.abs(v) >= 1000 ? `${nf(v / 1000, 1)} kW` : `${nf(v)} W`), legendOffset: 30 });
  }

  _renderEnergy() {
    const host = this._el("energy");
    if (!host) return;
    const rows = this._hist ? (this._range === "days" ? this._hist.days.slice(-14) : this._hist.months) : [];
    host.innerHTML = `<div class="k">Energie</div><div class="t">${this._range === "days" ? "Tage" : "Monate"} und Ersparnis
      <span class="r"><span class="seg"><button data-r="days" class="${this._range === "days" ? "sel" : ""}">14 Tage</button><button data-r="months"
        class="${this._range === "months" ? "sel" : ""}">12 Monate</button></span></span></div>
      <div class="legend"><span><span class="sw" style="background:var(--c-pv)"></span>PV-Ertrag</span>
        <span><span class="sw" style="background:var(--c-house)"></span>Verbrauch</span>
        <span><span class="sw" style="background:var(--c-grid)"></span>Netzbezug</span></div>
      <div class="chart"></div>
      <div style="overflow-x:auto"><table class="tbl" style="margin-top:8px;min-width:560px"><tr><th>${this._range === "days" ? "Tag" : "Monat"}</th><th>PV</th><th>Verbrauch</th>
        <th>Bezug</th><th>Einspeisung</th><th>Autarkie</th><th>Ersparnis</th></tr>
        ${rows.slice().reverse().slice(0, 7).map((r) => `<tr><td>${esc(this._label(r))}</td><td>${KWH(r.pv)}</td><td>${KWH(r.house)}</td>
          <td>${KWH(r.imp)}</td><td>${KWH(r.exp)}</td><td>${PCT(r.autarky)}</td><td>${EUR(r.savings)}</td></tr>`).join("")}
      </table></div>`;
    host.querySelectorAll(".seg button").forEach((b) => { b.onclick = () => { this._range = b.dataset.r; this._renderEnergy(); }; });
    this._barChart(host.querySelector(".chart"), rows);
  }

  _label(r) {
    if (r.date) return new Date(r.date + "T12:00").toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit" });
    return new Date(r.month + "-15T12:00").toLocaleDateString("de-DE", { month: "short", year: "2-digit" });
  }

  _barChart(host, rows) {
    if (!rows.length) { host.innerHTML = `<div class="d">Noch keine Tageswerte – sie entstehen ab jetzt automatisch.</div>`; return; }
    const keys = [["pv", "var(--c-pv)", "PV"], ["house", "var(--c-house)", "Verbrauch"], ["imp", "var(--c-grid)", "Bezug"]];
    const Wd = Math.max(host.clientWidth || 680, 260), Hd = 190, L = 44, R = 6, T = 8, B = 22;
    let ymax = Math.max(0.5, ...rows.flatMap((r) => keys.map(([k]) => r[k] || 0)));
    const mag = Math.pow(10, Math.floor(Math.log10(ymax))); ymax = Math.ceil(ymax / mag) * mag;
    const gw = (Wd - L - R) / rows.length, bw = Math.max(Math.min((gw - 8) / 3 - 2, 18), 2);
    const y = (v) => T + (Hd - T - B) * (1 - v / ymax);
    const bars = rows.map((r, i) => {
      const gx = L + i * gw + (gw - (bw + 2) * 3 + 2) / 2;
      return keys.map(([k, c], j) => {
        const v = r[k] || 0, top = y(v), h = Math.max(Hd - B - top, 0);
        const rr = Math.min(4, bw / 2, h);
        const x0 = gx + j * (bw + 2);
        return h > 0 ? `<path d="M${x0} ${Hd - B} V${top + rr} Q${x0} ${top} ${x0 + rr} ${top} H${x0 + bw - rr} Q${x0 + bw} ${top} ${x0 + bw} ${top + rr} V${Hd - B} Z" fill="${c}"/>` : "";
      }).join("") + `<rect class="hb" data-i="${i}" x="${L + i * gw}" y="${T}" width="${gw}" height="${Hd - T - B}" fill="transparent"/>
        ${gw >= 34 || i % 2 === 0 ? `<text x="${L + i * gw + gw / 2}" y="${Hd - 6}" text-anchor="middle">${esc(this._short(r))}</text>` : ""}`;
    }).join("");
    const ticks = [0, ymax / 2, ymax].map((v) => `<line class="gl" x1="${L}" x2="${Wd - R}" y1="${y(v)}" y2="${y(v)}"/>
      <text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${nf(v, v < 10 && v % 1 ? 1 : 0)}</text>`).join("");
    host.innerHTML = `<svg viewBox="0 0 ${Wd} ${Hd}" width="${Wd}" height="${Hd}">${ticks}${bars}
      <text x="4" y="${T + 4}">kWh</text></svg><div class="tip"></div>`;
    const svg = host.querySelector("svg"), tip = host.querySelector(".tip");
    host.querySelectorAll(".hb").forEach((el) => {
      el.addEventListener("pointerenter", () => {
        const r = rows[+el.dataset.i];
        tip.innerHTML = `<b>${esc(this._label(r))}</b><br>` + keys.map(([k, c, n]) =>
          `<span class="sw" style="background:${c}"></span>${n}: <b>${KWH(r[k])}</b>`).join("<br>") +
          `<br>Autarkie: <b>${PCT(r.autarky)}</b><br>Ersparnis: <b>${EUR(r.savings)}</b>`;
        tip.style.display = "block";
        const sr = svg.getBoundingClientRect();
        const px = (+el.getAttribute("x") + gw) * sr.width / Wd;
        tip.style.left = `${clamp(px + 6, 0, sr.width - tip.offsetWidth)}px`;
        tip.style.top = "0px";
      });
      el.addEventListener("pointerleave", () => { tip.style.display = "none"; });
    });
  }

  _short(r) {
    if (r.date) return r.date.slice(8, 10) + "." + r.date.slice(5, 7) + ".";
    return new Date(r.month + "-15T12:00").toLocaleDateString("de-DE", { month: "short" });
  }
}

/* Elementname kommt vom Backend (Version + Dateistand); jede Variante einmal registrieren */
const TAG = (() => {
  try {
    const u = new URL(import.meta.url);
    const v = (u.searchParams.get("v") || PANEL_VERSION).replace(/\./g, "-");
    return `solix-view-panel-${v}`;
  } catch (e) { return "solix-view-panel"; }
})();
if (!customElements.get(TAG)) customElements.define(TAG, class extends SolixViewPanel {});
