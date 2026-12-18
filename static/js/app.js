import {
  apiFetch,
  authQuery,
  fmtNum,
  formatRelTime,
  parseTimestampSec,
} from "./api.js?v=2";
import { I18N, STAT_BARS } from "./i18n.js?v=2";
import {
  createSettingsMethods,
  defaultSettingsForm,
  formFromConfig,
} from "./settings.js?v=2";
import { bindVideoRemoteControl } from "./video.js?v=2";

const BLANK_IMG = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";

function dashboardApp() {
  return {
    currentLang: "zh-TW",
    appConfig: null,
    running: false,
    currentModule: null,
    syncing: false,
    streamMode: "auto",
    streamPaused: true,
    streamFps: 0.0,
    videoSrc: "",
    blankImg: BLANK_IMG,
    resolution: { width: 1280, height: 720 },
    statuses: {},
    lastCompleted: {},
    gameStats: {},
    selectedModules: {},
    logs: [],
    form: defaultSettingsForm(),
    notifyTestStatus: "",

    get tr() {
      return I18N[this.currentLang] || I18N["zh-TW"];
    },

    get moduleList() {
      return Object.entries(this.tr.modules).map(([key, label]) => {
        const st = this.statuses[key] || "idle";
        const tsRaw = this.lastCompleted[key] || "";
        const tsSec = parseTimestampSec(tsRaw);
        return {
          key,
          label,
          status: st,
          statusLabel: (this.tr.statusMap && this.tr.statusMap[st]) || st,
          tsRaw,
          tsAgo: tsSec ? formatRelTime(tsSec, this.tr) : "",
        };
      });
    },

    get statBars() {
      const labels = this.tr.statLabels || {};
      return STAT_BARS.map(({ key, color, defaultMax, prefix }) => {
        const s = this.gameStats[key] || {};
        const hasVal = s.value !== undefined && s.value !== "";
        const hasExp = key === "bp_level" && s.exp !== undefined && s.exp !== "";
        const valNum = hasExp ? Number(s.exp) : hasVal ? Number(s.value) : 0;
        const maxNum = Number(s.max || defaultMax || 100);
        const pct = (hasVal || hasExp) && maxNum > 0 ? Math.min(100, Math.round((valNum / maxNum) * 100)) : 0;
        const barWidth = key === "bp_level" && !hasExp ? (hasVal ? 100 : 0) : pct;
        const valText = hasVal ? (prefix ? `${prefix}${s.value}` : fmtNum(s.value)) : "--";
        const maxText = hasExp ? ` (${fmtNum(s.exp)} / ${fmtNum(s.max)})` : s.max ? ` / ${fmtNum(s.max)}` : "";
        return {
          key,
          title: labels[key] || key,
          ago: formatRelTime(s.updated_at, this.tr),
          valText,
          maxText,
          barWidth,
          color,
          opacity: hasVal ? 1 : 0.25,
        };
      });
    },

    statTile(key) {
      const s = this.gameStats[key] || {};
      return {
        label: (this.tr.statLabels && this.tr.statLabels[key]) || key,
        value: fmtNum(s.value),
        ago: formatRelTime(s.updated_at, this.tr),
      };
    },

    appendLog(line) {
      this.logs.push(line);
      if (this.logs.length > 300) this.logs.splice(0, this.logs.length - 300);
      this.$nextTick(() => {
        const box = this.$refs.logBox;
        if (box) box.scrollTop = box.scrollHeight;
      });
    },

    clearLogs() {
      this.logs = [];
    },

    async postJson(url, body = undefined) {
      const opts = { method: "POST" };
      if (body !== undefined) {
        opts.headers = { "Content-Type": "application/json" };
        opts.body = JSON.stringify(body);
      }
      return apiFetch(url, opts, (msg) => this.appendLog(msg));
    },

    applyStatus(data) {
      this.running = Boolean(data.running);
      this.currentModule = data.current_module || null;
      this.statuses = data.statuses || {};
      if (data.last_completed) this.lastCompleted = data.last_completed;
      if (data.stats) this.gameStats = data.stats;
      if (data.stream_mode) {
        this.streamMode = data.stream_mode;
        if (this.appConfig?.web) this.appConfig.web.stream_mode = data.stream_mode;
      }
      if (typeof data.stream_paused === "boolean") {
        this.streamPaused = data.stream_paused;
        if (this.streamPaused) {
          this.videoSrc = "";
          this.streamFps = 0.0;
        } else if (!this.videoSrc) {
          this.videoSrc = `/api/video?t=${Date.now()}${authQuery("&")}`;
        }
      }
      if (typeof data.stream_fps === "number") {
        this.streamFps = data.stream_fps || 0;
      }
      document.title = this.tr.title;
    },

    async changeLanguage(lang) {
      this.currentLang = lang;
      document.title = this.tr.title;
      if (this.appConfig) {
        this.appConfig.web = this.appConfig.web || {};
        this.appConfig.web.language = lang;
      }
      const res = await this.postJson("/api/language", { language: lang });
      if (res.ok) this.appendLog(this.tr.langSaved);
    },

    async setStreamMode(mode) {
      const res = await this.postJson("/api/stream/mode", { mode });
      if (res.ok) {
        const data = await res.json();
        this.streamMode = data.stream_mode;
        if (this.appConfig?.web) this.appConfig.web.stream_mode = data.stream_mode;
        this.streamPaused = Boolean(data.stream_paused);
        if (this.streamPaused) {
          this.videoSrc = "";
          this.streamFps = 0.0;
        } else if (!this.videoSrc) {
          this.videoSrc = `/api/video?t=${Date.now()}${authQuery("&")}`;
        }
      }
    },

    async startRun() {
      const modules = Object.keys(this.tr.modules).filter((k) => this.selectedModules[k]);
      await this.postJson("/api/run", { modules });
    },

    async stopRun() {
      await this.postJson("/api/stop");
    },

    async syncStats() {
      this.syncing = true;
      try {
        const res = await this.postJson("/api/sync");
        if (res.ok) {
          const data = await res.json();
          if (data.stats) this.gameStats = data.stats;
        }
      } finally {
        this.syncing = false;
      }
    },

    async sendKey(key) {
      await this.postJson("/api/key", { key });
    },

    ...createSettingsMethods(),

    async init() {
      const isMonday = new Date().getDay() === 1;
      Object.keys(I18N["zh-TW"].modules).forEach((k) => {
        this.selectedModules[k] = k === "lite" ? isMonday : true;
      });
      if (this.$refs.videoStream) {
        bindVideoRemoteControl(
          this.$refs.videoStream,
          () => !this.running && !this.streamPaused,
          () => this.resolution,
          (url, body) => this.postJson(url, body)
        );
      }

      const res = await apiFetch("/api/status", {}, (msg) => this.appendLog(msg));
      if (!res.ok) return;
      const data = await res.json();
      this.appConfig = data.config;
      const lang = this.appConfig?.web?.language;
      if (lang && I18N[lang]) this.currentLang = lang;
      if (data.resolution?.width) this.resolution = data.resolution;

      this.form = formFromConfig(this.appConfig);

      (data.logs || []).forEach((line) => this.appendLog(line));
      this.applyStatus(data);

      const sse = new EventSource(`/api/stream${authQuery("?")}`);
      sse.addEventListener("status", (e) => this.applyStatus(JSON.parse(e.data)));
      sse.addEventListener("fps", (e) => {
        this.streamFps = JSON.parse(e.data).stream_fps || 0;
      });
      sse.addEventListener("log", (e) => this.appendLog(JSON.parse(e.data).line));
    },
  };
}

window.dashboardApp = dashboardApp;
