const escapeHtml = (value) => String(value ?? "")
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;");

class AliceHomePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._entries = [];
    this._selectedEntry = "";
    this._loading = true;
    this._error = "";
  }

  set hass(value) {
    this._hass = value;
    if (!this._loaded) {
      this._loaded = true;
      this.load();
    }
  }

  set panel(value) {
    this._panel = value;
  }

  connectedCallback() {
    this.render();
  }

  async load() {
    if (!this._hass) return;
    this._loading = true;
    this._error = "";
    this.render();
    try {
      const result = await this._hass.callWS({ type: "alice_home/entries" });
      this._entries = result.entries ?? [];
      if (!this._entries.some((entry) => entry.entry_id === this._selectedEntry)) {
        this._selectedEntry = this._entries[0]?.entry_id ?? "";
      }
    } catch (error) {
      this._error = error?.message ?? String(error);
    } finally {
      this._loading = false;
      this.render();
    }
  }

  get entry() {
    return this._entries.find((entry) => entry.entry_id === this._selectedEntry);
  }

  async setExposure(deviceId, exposed) {
    await this.update({
      type: "alice_home/set_exposure",
      entry_id: this._selectedEntry,
      device_id: deviceId,
      exposed,
    });
  }

  async setStreamSource(deviceId, streamSource) {
    await this.update({
      type: "alice_home/set_stream_source",
      entry_id: this._selectedEntry,
      device_id: deviceId,
      stream_source: streamSource,
    });
  }

  async update(message) {
    this._loading = true;
    this.render();
    try {
      await this._hass.callWS(message);
      await this.load();
    } catch (error) {
      this._loading = false;
      this._error = error?.message ?? String(error);
      this.render();
    }
  }

  openEntity(entityId) {
    if (!entityId) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", {
      detail: { entityId },
      bubbles: true,
      composed: true,
    }));
  }

  renderDevice(device) {
    const camera = device.device_type === "devices.types.camera";
    const sourceLabel = device.source_id === "go2rtc" ? "go2rtc" : "Home Assistant";
    const streamSource = device.stream_source ?? "go2rtc";
    return `
      <article class="device ${device.online ? "" : "offline"}">
        <div class="device-main">
          <div class="icon">${camera ? "▣" : "◆"}</div>
          <div class="identity">
            <h3>${escapeHtml(device.name)}</h3>
            <div class="meta">
              <span class="badge">${escapeHtml(sourceLabel)}</span>
              <span>${device.online ? "В сети" : "Не в сети"}</span>
              ${device.room ? `<span>${escapeHtml(device.room)}</span>` : ""}
            </div>
          </div>
          <label class="publish">
            <input class="exposure" type="checkbox" data-device="${escapeHtml(device.id)}" ${device.exposed ? "checked" : ""}>
            <span>В Алисе</span>
          </label>
        </div>
        ${camera ? `
          <div class="camera-tools">
            <label>
              Источник для Яндекса
              <select class="stream-source" data-device="${escapeHtml(device.id)}">
                <option value="go2rtc" ${streamSource === "go2rtc" ? "selected" : ""}>Напрямую через go2rtc</option>
                <option value="home_assistant" ${streamSource === "home_assistant" ? "selected" : ""}>Через HLS Home Assistant</option>
              </select>
            </label>
            <button class="open-camera" data-entity="${escapeHtml(device.camera_entity_id)}" ${device.camera_entity_id ? "" : "disabled"}>Открыть камеру</button>
          </div>
        ` : ""}
      </article>
    `;
  }

  render() {
    if (!this.shadowRoot) return;
    const entry = this.entry;
    const devices = entry?.devices ?? [];
    const exposedCount = devices.filter((device) => device.exposed).length;
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; min-height:100%; background:var(--primary-background-color); color:var(--primary-text-color); font-family:var(--paper-font-body1_-_font-family, sans-serif); }
        * { box-sizing:border-box; }
        .page { max-width:1100px; margin:0 auto; padding:24px; }
        header { display:flex; align-items:flex-start; justify-content:space-between; gap:20px; margin-bottom:22px; }
        h1 { margin:0 0 6px; font-size:28px; }
        .subtitle { color:var(--secondary-text-color); }
        .actions { display:flex; gap:10px; align-items:center; }
        select, button { border:1px solid var(--divider-color); border-radius:10px; background:var(--card-background-color); color:var(--primary-text-color); padding:10px 12px; font:inherit; }
        button { cursor:pointer; }
        button:disabled { opacity:.5; cursor:default; }
        .summary { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin-bottom:18px; }
        .metric { background:var(--card-background-color); border-radius:14px; padding:16px; box-shadow:var(--ha-card-box-shadow); }
        .metric strong { display:block; font-size:24px; margin-bottom:4px; }
        .metric span { color:var(--secondary-text-color); }
        .list { display:grid; gap:12px; }
        .device { background:var(--card-background-color); border-radius:14px; padding:16px; box-shadow:var(--ha-card-box-shadow); }
        .device.offline { opacity:.68; }
        .device-main { display:flex; align-items:center; gap:14px; }
        .icon { width:42px; height:42px; border-radius:12px; display:grid; place-items:center; background:color-mix(in srgb,var(--primary-color) 15%,transparent); color:var(--primary-color); font-size:21px; }
        .identity { flex:1; min-width:0; }
        h3 { margin:0 0 6px; font-size:17px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
        .meta { display:flex; flex-wrap:wrap; gap:8px; color:var(--secondary-text-color); font-size:13px; }
        .badge { color:var(--primary-color); }
        .publish { display:flex; align-items:center; gap:8px; white-space:nowrap; }
        .publish input { width:20px; height:20px; accent-color:var(--primary-color); }
        .camera-tools { display:flex; justify-content:space-between; align-items:end; gap:14px; border-top:1px solid var(--divider-color); margin-top:14px; padding-top:14px; }
        .camera-tools label { display:grid; gap:6px; color:var(--secondary-text-color); font-size:13px; }
        .camera-tools select { min-width:250px; }
        .error { background:var(--error-color); color:white; padding:12px 14px; border-radius:10px; margin-bottom:14px; }
        .empty { color:var(--secondary-text-color); text-align:center; padding:50px 20px; }
        .loading { opacity:.6; pointer-events:none; }
        @media (max-width:700px) { .page{padding:16px}.summary{grid-template-columns:1fr}.actions{align-items:stretch;flex-direction:column}.camera-tools{align-items:stretch;flex-direction:column}.camera-tools select{min-width:0;width:100%}.open-camera{width:100%}.publish span{display:none}header{flex-direction:column}.actions{width:100%}.actions select,.actions button{width:100%} }
      </style>
      <main class="page ${this._loading ? "loading" : ""}">
        <header>
          <div>
            <h1>Alice Home</h1>
            <div class="subtitle">Устройства и публикация в учётные записи Яндекса</div>
          </div>
          <div class="actions">
            <select id="account" ${this._entries.length < 2 ? "disabled" : ""}>
              ${this._entries.map((item) => `<option value="${escapeHtml(item.entry_id)}" ${item.entry_id === this._selectedEntry ? "selected" : ""}>${escapeHtml(item.title)}</option>`).join("")}
            </select>
            <button id="refresh">Обновить</button>
          </div>
        </header>
        ${this._error ? `<div class="error">${escapeHtml(this._error)}</div>` : ""}
        ${entry ? `
          <section class="summary">
            <div class="metric"><strong>${devices.length}</strong><span>доступно устройств</span></div>
            <div class="metric"><strong>${exposedCount}</strong><span>опубликовано в Алисе</span></div>
            <div class="metric"><strong>${devices.filter((device) => device.online).length}</strong><span>сейчас в сети</span></div>
          </section>
          <section class="list">${devices.map((device) => this.renderDevice(device)).join("")}</section>
        ` : `<div class="empty">Нет подключённых учётных записей Alice Home</div>`}
      </main>
    `;

    this.shadowRoot.querySelector("#refresh")?.addEventListener("click", () => this.load());
    this.shadowRoot.querySelector("#account")?.addEventListener("change", (event) => {
      this._selectedEntry = event.target.value;
      this.render();
    });
    this.shadowRoot.querySelectorAll(".exposure").forEach((input) => {
      input.addEventListener("change", (event) => this.setExposure(event.target.dataset.device, event.target.checked));
    });
    this.shadowRoot.querySelectorAll(".stream-source").forEach((select) => {
      select.addEventListener("change", (event) => this.setStreamSource(event.target.dataset.device, event.target.value));
    });
    this.shadowRoot.querySelectorAll(".open-camera").forEach((button) => {
      button.addEventListener("click", () => this.openEntity(button.dataset.entity));
    });
  }
}

if (!customElements.get("alice-home-panel")) {
  customElements.define("alice-home-panel", AliceHomePanel);
}
