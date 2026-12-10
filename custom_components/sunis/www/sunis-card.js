const asset = (name) => new URL(name, import.meta.url).href;
const escape = (value) => String(value ?? "").replace(/[&<>"']/g,
  (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);
const modes = { shadow: "Schaduw", automatic: "Automatisch", paused: "Gepauzeerd" };
const targets = { open: "Uitgeschoven", closed: "Ingetrokken", hold: "Huidige stand", opening: "Schuift uit", closing: "Trekt in", unavailable: "Onbereikbaar", unknown: "Onbekend" };
const target = (value) => targets[value] ?? "Onbekend";
const format = (value) => typeof value === "boolean" ? (value ? "Aan" : "Uit") :
  typeof value === "number" ? new Intl.NumberFormat("nl-NL", { maximumFractionDigits: 2 }).format(value) :
  value || "—";
const time = (value) => value ? new Date(value * 1000).toLocaleTimeString("nl-NL", { hour: "2-digit", minute: "2-digit" }) : "—";

const icons = {
  wind: '<path d="M3 8h12a3 3 0 1 0-3-3M2 12h17a2.5 2.5 0 1 1-2.5 2.5M4 16h8a2 2 0 1 1-2 2"/>',
  rain: '<path d="M6 14a4 4 0 1 1 1-8 5 5 0 0 1 9 2 3 3 0 1 1 2 6M8 16l-2 4m7-4-2 4m7-4-2 4"/>',
  irradiance: '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>',
  inside: '<path d="M9 14V5a3 3 0 1 1 6 0v9a5 5 0 1 1-6 0Zm3-5v7"/><circle cx="12" cy="18" r="1.5"/>',
};
const icon = (name) => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[name] + '</svg>';

class SunisCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.tab = "flow";
    this.group = "Weerbeveiliging";
    this.historyHours = 0;
    this.draft = {};
    this.shadowRoot.innerHTML = `<link rel="stylesheet" href="${asset("sunis.css")}">
      <main class="sunis"><header><div class="brand"><img src="${asset("logo.png")}" alt=""><div><h1>Sunis</h1><p>Zonwering</p></div></div><div id="mode"></div></header>
      <nav aria-label="Sunis-weergaven"></nav><div id="message" role="status"></div><div id="body"></div></main>`;
    this.shadowRoot.addEventListener("click", (event) => this.click(event));
    this.shadowRoot.addEventListener("input", (event) => this.edit(event));
    this.shadowRoot.addEventListener("submit", (event) => event.preventDefault());
  }

  setConfig(config) { this.config = config; }
  getCardSize() { return 9; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  set hass(value) {
    this._hass = value;
    if (this.isConnected && !this.data) this.refresh();
  }

  connectedCallback() {
    this.render();
    this.refresh();
    this.poll = setInterval(() => this.refresh(), 5000);
  }

  disconnectedCallback() { clearInterval(this.poll); }
  byId(id) { return this.shadowRoot.getElementById(id); }

  request(type, params = {}) {
    return this._hass.callWS({ type: "sunis/" + type, ...params });
  }

  async refresh(force = false) {
    if (!this._hass || this.loading) return;
    this.loading = true;
    try {
      const first = !this.data || this.loadError;
      this.data = await this.request("get");
      this.loadError = "";
      if (first || force || (this.tab !== "settings" && this.tab !== "history")) this.render();
      else if (this.tab === "history") this.renderHistoryEntries();
      else this.renderMode();
    } catch (error) {
      this.loadError = error.message || "Sunis is niet bereikbaar.";
      this.render();
    } finally {
      this.loading = false;
    }
  }

  message(text = "", failed = false) {
    this.byId("message").textContent = text;
    this.byId("message").className = text ? (failed ? "notice error" : "notice") : "";
  }

  async click(event) {
    const button = event.target.closest("button[data-action]");
    if (!button || button.disabled) return;
    const { action, value } = button.dataset;
    if (action === "tab" || action === "group") {
      this[action] = value;
      this.message();
      this.render();
      this.shadowRoot.querySelector(`button[data-action="${action}"][aria-current="true"]`)?.focus();
      if (this.tab === "settings" && !this.choices) {
        try {
          this.choices = await this.request("choices");
          if (this.tab === "settings") this.render();
        } catch (error) { this.message(error.message, true); }
      }
      return;
    }
    if (action === "advice") {
      this.startDraft();
      this.draft[value] = this.data.fields[value].advice;
      this.previewValue = null;
      this.render();
      this.shadowRoot.querySelector(`[data-key="${value}"]`)?.focus();
      return;
    }
    if (action === "discard") {
      this.clearDraft();
      this.message("Actuele instellingen geladen.");
      this.render();
      return;
    }
    if (this.busy) return;
    this.busy = true;
    button.disabled = true;
    this.message();
    try {
      if (action === "test_notification") {
        await this.request("test_notification", { service: this.proposed().notify_service });
        this.message("Testmelding verstuurd naar Home Assistant.");
      } else if (action === "preview") {
        this.previewValue = await this.request("preview", { settings: this.proposed() });
        this.renderPreview();
        this.byId("preview")?.focus();
      } else {
        const operation = action === "save" ? "settings" : action;
        if (operation === "mode" && value !== "shadow" && this.data.status.mode === "shadow" && !this.handover) {
          this.message("Bevestig eerst dat de oude automatisering is uitgeschakeld.", true);
          return;
        }
        await this.request("update", { operation, value: operation === "settings" ? this.proposed() : value,
          revision: this.baseRevision ?? this.data.revision });
        if (operation === "settings") this.clearDraft();
        this.data = await this.request("get");
        this.message(operation === "settings" ? "Instellingen opgeslagen." : "Bediening bijgewerkt.");
        this.render();
      }
    } catch (error) { this.message(error.message || "Deze actie is mislukt.", true); }
    finally {
      this.busy = false;
      button.disabled = false;
    }
  }

  startDraft() {
    if (this.baseRevision === undefined) {
      this.baseRevision = this.data.revision;
      this.baseSettings = { ...this.data.settings };
    }
  }

  clearDraft() {
    this.draft = {};
    this.previewValue = null;
    this.baseRevision = undefined;
    this.baseSettings = undefined;
  }

  proposed() { return { ...(this.baseSettings || this.data.settings), ...this.draft }; }

  edit(event) {
    if (event.target.id === "history-range") {
      this.historyHours = Number(event.target.value);
      this.renderHistoryEntries();
      return;
    }
    if (event.target.id === "handover") this.handover = event.target.checked;
    const { key } = event.target.dataset;
    if (!key || !this.data?.fields?.[key]) return;
    this.startDraft();
    this.draft[key] = event.target.type === "checkbox" ? event.target.checked : event.target.value;
    this.previewValue = null;
    this.renderPreview();
    if (key === "notify_service") this.updateTestButton();
  }

  updateTestButton() {
    const button = this.byId("notification-test");
    if (button) button.disabled = !this.choices?.notify_service.some(({ value }) => value === this.proposed().notify_service);
  }

  renderMode() {
    const node = this.byId("mode");
    const mode = this.data?.status?.mode;
    node.innerHTML = mode ? `<span class="mode ${escape(mode)}">● ${escape(modes[mode])}</span>` : "";
  }

  render() {
    this.renderMode();
    const tabs = { flow: "Beslisflow", history: "Logboek", ...(this.data?.admin ? { settings: "Instellingen" } : {}) };
    this.shadowRoot.querySelector("nav").innerHTML = Object.entries(tabs).map(([key, text]) =>
      `<button data-action="tab" data-value="${key}" aria-current="${key === this.tab}">${text}</button>`).join("");
    const container = this.byId("body");
    if (this.loadError || !this.data?.status?.code) {
      container.innerHTML = `<div class="surface empty">${escape(this.loadError || "Sunis leest de regeling…")}</div>`;
    } else if (this.tab === "settings" && this.data.admin) {
      container.innerHTML = this.settings();
      this.renderPreview();
      this.updateTestButton();
    } else if (this.tab === "history") container.innerHTML = this.history();
    else container.innerHTML = this.flow();
  }

  flow() {
    const s = this.data.status;
    const { checks } = s;
    const critical = s.code.startsWith("weather_");
    const metrics = [["wind", "km/u"], ["rain", "mm"], ["irradiance", "W/m²"], ["inside", "°C"]];
    const elapsed = Math.max(s.wait_until || 0, s.hold_until || 0);
    return `<section class="hero ${critical ? "warning" : ""}"><div>
      <p class="eyebrow">${critical ? "Weerbeveiliging" : "Gewenste stand"}</p><h2>${escape(target(s.target))}</h2>
      <p>${escape(s.reason)}</p><span class="hero-action">${escape(s.action)}${elapsed ? " · tot " + time(elapsed) : ""}</span>
      </div><div class="sun-art"><div></div><span></span></div></section>
      <section class="metrics" aria-label="Actuele metingen">${metrics.map(([key, unit]) => {
        const check = checks.find((item) => item.key === key);
        return `<article>${icon(key)}<div><small>${escape(check?.label)}</small><b>${escape(format(check?.actual))} <span>${unit}</span></b></div></article>`;
      }).join("")}</section>
      <div class="columns"><section class="surface"><div class="section-title"><h3>Waarom deze stand?</h3><span>${time(s.updated)}</span></div>
        ${["Weer", "Vrijgave", "Tijd", "Comfort"].filter((group) => checks.some((item) => item.group === group)).map((group) => `<h4>${group}</h4>
        ${checks.filter((item) => item.group === group).map((item) => this.check(item)).join("")}`).join("")}</section>
      <div class="side"><section class="surface"><h3>Scherm en bediening</h3>
        <dl><dt>Gemelde stand</dt><dd>${escape(target(s.cover))}${s.position == null ? "" : " · " + escape(s.position) + "%"}</dd>
        <dt>Laatste motorverzoek</dt><dd>${s.command ? escape(target(s.command.target) + " · " + s.command.state) : "—"}</dd>
        ${s.override ? `<dt>Handmatige keuze</dt><dd>${escape(target(s.override.target))} tot ${time(s.override.until)}</dd>` : ""}
        ${s.weather ? `<dt>Weerbron</dt><dd>${escape(s.weather)}</dd>` : ""}</dl>
        ${this.data.admin ? `<div class="controls"><div class="segments">${Object.entries(modes).map(([key, label]) =>
          `<button data-action="mode" data-value="${key}" aria-pressed="${s.mode === key}">${label}</button>`).join("")}</div>
          ${s.mode === "shadow" ? `<label class="handover"><input type="checkbox" id="handover" ${this.handover ? "checked" : ""}> Oude zonneschermautomatisering is uitgeschakeld</label>` : ""}
          ${s.mode === "automatic" ? `<div class="override"><button data-action="override" data-value="open">Tijdelijke schaduw</button>
            <button data-action="override" data-value="closed">Vandaag ingetrokken</button>
            ${s.override ? '<button data-action="override" data-value="clear">Hervat automatisch</button>' : ""}</div>` : ""}</div>` : ""}
        ${Object.entries(s.errors || {}).map(([key, value]) => `<p class="export-error">${escape(key)} · ${escape(value)}</p>`).join("")}</section>
        <section class="surface trace"><h3>Gevolgde flow</h3><ol>${(s.steps || []).map((step) =>
          `<li><span class="dot ${escape(step.status)}"></span><div><b>${escape(step.label)}</b><small>${escape(step.detail)}</small></div></li>`).join("")}</ol>
          <div class="trace-result"><b>${escape(target(s.target))}</b> · ${escape(s.action)}</div></section>
        <section class="surface last"><h3>Laatste besluit</h3><p>${escape(this.data.history.find((entry) => entry.action === "Besluit")?.reason ?? s.reason)}</p>
          <button data-action="tab" data-value="history">Bekijk het logboek →</button></section>
      </div></div>`;
  }

  check(item) {
    const state = !item.active ? ["neutral", "Meting"] : item.ok === null ? ["unknown", "Onbekend"] :
      item.ok ? ["ok", "Voldoet"] : ["blocked", "Blokkeert"];
    const actual = item.key === "weather_clear" && item.actual ? item.actual + " sec" : format(item.actual);
    return `<div class="check"><span class="dot ${state[0]}"></span><div><b>${escape(item.label)}</b>
      <small>${escape(actual)} · ${escape(item.criterion)}</small></div><span class="tag ${state[0]}">${state[1]}</span></div>`;
  }

  history() {
    return `<section class="surface log"><div class="section-title"><h3>Logboek</h3>
      <label>Tijdsbereik <select id="history-range">${[0, 1, 2, 4, 6, 8, 12, 24, 48, 72].map((hours) =>
      `<option value="${hours}" ${hours === this.historyHours ? "selected" : ""}>${hours ? hours + " uur" : "Alles"}</option>`).join("")}</select></label>
      </div><div id="history-entries">${this.historyEntries()}</div></section>`;
  }

  renderHistoryEntries() {
    const entries = this.byId("history-entries");
    if (entries) entries.innerHTML = this.historyEntries();
  }

  historyEntries() {
    const cutoff = this.historyHours ? Date.now() - this.historyHours * 3600000 : 0;
    const entries = this.data.history.filter((entry) => Date.parse(entry.at) >= cutoff);
    return entries.length ? entries.map((entry) =>
      `<article><time datetime="${escape(entry.at)}">${escape(new Date(entry.at).toLocaleString("nl-NL", { dateStyle: "short", timeStyle: "medium" }))}</time>
      <div><b>${escape(entry.action)}</b><p>${escape(entry.reason)}</p>${entry.cause ? `<small>${escape(entry.cause)}</small>` : ""}</div>
      <span class="tag neutral">${escape(modes[entry.mode])} · ${escape(target(entry.target))}</span></article>`).join("") :
      '<p>Geen besluiten in dit tijdsbereik.</p>';
  }

  settings() {
    const fields = Object.entries(this.data.fields);
    const groups = [...new Set(fields.map(([, field]) => field.group))];
    return `<section class="surface settings"><div class="section-title"><h3>Instellingen</h3></div>
      <div class="categories" aria-label="Instellingengroepen">${groups.map((group) =>
        `<button data-action="group" data-value="${escape(group)}" aria-current="${group === this.group}">${escape(group)}</button>`).join("")}</div>
      <form><div class="setting headings"><span>Instelling</span><span>Huidig</span><span>Mijn nieuwe waarde</span><span>Advies</span></div>
      ${fields.filter(([, field]) => field.group === this.group).map(([key, field]) => this.setting(key, field)).join("")}
      ${this.group === "Meldingen en export" ? this.notificationPreview() : ""}
      <footer><button type="button" data-action="discard">Concept wissen</button>
      <button type="button" data-action="preview">Bekijk effect</button><button type="button" class="primary" data-action="save">Opslaan</button></footer></form>
      <div id="preview" tabindex="-1"></div></section>`;
  }

  notificationPreview() {
    const example = this.data.notification_example;
    return example ? `<section class="preview"><h4>Voorbeeldmelding</h4>
      <p><strong>${escape(example.title)}</strong><br>${escape(example.message)}</p>
      <button id="notification-test" type="button" data-action="test_notification" disabled>Verstuur testmelding</button>
    </section>` : "";
  }

  setting(key, field) {
    const saved = this.data.settings[key];
    const draft = Object.hasOwn(this.draft, key) ? this.draft[key] : saved;
    const selections = this.choices?.[field.domain || key] ?? [];
    const attrs = `data-key="${key}" aria-label="Nieuwe waarde voor ${escape(field.label)}"`;
    const list = selections.length ? ` list="choices-${key}"` : "";
    let input;
    if (field.kind === "boolean") {
      input = `<input type="checkbox" ${attrs} ${draft ? "checked" : ""}>`;
    } else if (["number", "integer", "time"].includes(field.kind)) {
      const type = field.kind === "time" ? "time" : "number";
      input = `<input type="${type}" ${attrs} value="${escape(draft)}" ${type === "number" ?
        `step="${field.kind === "integer" ? "1" : "any"}" min="${field.min}" max="${field.max}"` : ""}>`;
    } else {
      input = `<input type="text" ${attrs}${list} value="${escape(draft)}">${selections.length ?
        `<datalist id="choices-${key}">${selections.map((entry) =>
          `<option value="${escape(entry.value)}">${escape(entry.label)}</option>`).join("")}</datalist>` : ""}`;
    }
    const usableAdvice = field.advice != null && (typeof field.advice !== "string" || field.kind === "time");
    const live = this.data.status.checks.find((item) => item.key === key.replace(/_(limit|min|release)$/, ""));
    return `<div class="setting"><div class="setting-name"><b>${escape(field.label)}</b>
      <details class="help"><summary aria-label="Uitleg over ${escape(field.label)}">i</summary><p>${escape(field.help)}</p></details>
      ${live && live.actual != null ? `<small>Meting nu · ${escape(format(live.actual))} ${escape(field.unit)}</small>` : ""}</div>
      <div class="saved"><small>Huidig</small>${escape(format(saved))} ${saved == null ? "" : escape(field.unit)}</div>
      <label class="draft"><small>Mijn nieuwe waarde</small>${input}${escape(field.unit)}</label>
      <div class="advice"><small>Advies</small>${escape(format(field.advice))}${usableAdvice ? " " + escape(field.unit) : ""}
      ${usableAdvice ? `<button type="button" data-action="advice" data-value="${key}" aria-label="Neem advies over voor ${escape(field.label)}">Overnemen</button>` : ""}</div></div>`;
  }

  renderPreview() {
    const node = this.byId("preview");
    if (!node) return;
    const value = this.previewValue;
    node.innerHTML = value ? `<div class="preview"><h4>Effect op de huidige metingen</h4>
      ${[["current", "Huidig"], ["draft", "Mijn nieuw voorstel"]].map(([key, label]) =>
        `<div><small>${label}</small><b>${escape(target(value[key].target))}</b><p>${escape(value[key].reason)}</p></div>`).join("")}</div>` : "";
  }
}

if (!customElements.get("sunis-card")) customElements.define("sunis-card", SunisCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "sunis-card")) {
  window.customCards.push({ type: "sunis-card", name: "Sunis", description: "Zonwering, beslisflow en instellingen" });
}
