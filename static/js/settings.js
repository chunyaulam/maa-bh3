import { cronToTime, timeToCron } from "./api.js?v=2";

export function defaultSettingsForm() {
  return {
    address: "",
    schedEnabled: true,
    schedTime: "06:00",
    liteMondayOnly: true,
    notifyProvider: "none",
    tgToken: "",
    tgChatId: "",
    barkUrl: "https://api.day.app",
    barkKey: "",
  };
}

export function formFromConfig(cfg) {
  const tg = cfg?.notifications?.telegram || {};
  const bark = cfg?.notifications?.bark || {};
  return {
    address: cfg?.device?.address || "",
    schedEnabled: Boolean(cfg?.schedule?.enabled),
    schedTime: cronToTime(cfg?.schedule?.cron),
    liteMondayOnly: cfg?.tasks?.weekly?.lite_monday_only !== false,
    notifyProvider: tg.enabled ? "telegram" : bark.enabled ? "bark" : "none",
    tgToken: tg.bot_token || "",
    tgChatId: tg.chat_id || "",
    barkUrl: bark.server_url || "https://api.day.app",
    barkKey: bark.device_key || "",
  };
}

export function applyFormToConfig(cfg, form, lang) {
  if (!cfg) return;
  cfg.device.address = form.address.trim();
  cfg.schedule.enabled = Boolean(form.schedEnabled);
  cfg.schedule.cron = timeToCron(form.schedTime);
  cfg.tasks = cfg.tasks || {};
  cfg.tasks.weekly = cfg.tasks.weekly || {};
  cfg.tasks.weekly.lite_monday_only = Boolean(form.liteMondayOnly);
  cfg.web = cfg.web || {};
  cfg.web.language = lang;
  cfg.web.stream_mode = cfg.web.stream_mode || "auto";
  delete cfg.web.stream_enabled_by_default;
  cfg.notifications = {
    telegram: {
      enabled: form.notifyProvider === "telegram",
      bot_token: form.tgToken.trim(),
      chat_id: form.tgChatId.trim(),
    },
    bark: {
      enabled: form.notifyProvider === "bark",
      server_url: form.barkUrl.trim() || "https://api.day.app",
      device_key: form.barkKey.trim(),
    },
  };
}

export function createSettingsMethods() {
  return {
    openSettings() {
      this.notifyTestStatus = "";
      this.$refs.settingsModal?.showModal();
    },

    closeSettings() {
      this.$refs.settingsModal?.close();
    },

    collectConfig() {
      applyFormToConfig(this.appConfig, this.form, this.currentLang);
    },

    async saveConfig() {
      if (!this.appConfig) return;
      this.collectConfig();
      const res = await this.postJson("/api/config", this.appConfig);
      if (res.ok) {
        const saved = await res.json();
        if (saved?.config) this.appConfig = saved.config;
        this.appendLog(this.tr.cfgSaved);
        this.closeSettings();
      }
    },

    async testNotify() {
      if (!this.appConfig) return;
      this.collectConfig();
      this.notifyTestStatus = "...";
      const res = await this.postJson("/api/notify/test", this.appConfig);
      if (res.ok) {
        const data = await res.json();
        const summary = Object.entries(data.results || {})
          .map(([k, v]) => `${k}: ${v}`)
          .join(", ");
        this.notifyTestStatus = summary || "ok";
        this.appendLog(this.tr.notifySent + JSON.stringify(data.results));
      } else {
        this.notifyTestStatus = `HTTP ${res.status}`;
      }
    },
  };
}
