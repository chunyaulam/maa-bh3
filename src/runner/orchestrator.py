import threading
import time
from pathlib import Path
from typing import Any, Callable

from src.config import load_config
from src.notify import format_run_message, send_notifications
from src.runner.device import DeviceSession
from src.runner.state import (
    LAST_RUN_PATH,
    LATEST_SCREENSHOT_PATH,
    MODULE_ORDER,
    STATS_PATH,
    RunState,
    load_json_dict,
    save_json_dict,
)
from src.runner.stats import extract_stats_from_frame


class BH3Runner:
    """Orchestrates MaaFramework pipelines for Honkai Impact 3rd on redroid."""

    def __init__(
        self,
        on_log: Callable[[str], None] | None = None,
        on_status: Callable[[RunState], None] | None = None,
    ) -> None:
        self.cfg = load_config()
        self.on_log = on_log
        self.on_status = on_status
        self.state = RunState()
        self._load_persisted_state()
        self._stop_event = threading.Event()
        self._run_lock = threading.Lock()
        self.device = DeviceSession(log_fn=self.log)

    def log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        self.state.logs.append(line)
        if len(self.state.logs) > 300:
            self.state.logs = self.state.logs[-300:]
        print(line, flush=True)
        if self.on_log:
            self.on_log(line)

    def _emit_status(self) -> None:
        if self.on_status:
            self.on_status(self.state)

    def _load_persisted_state(self) -> None:
        last_run = load_json_dict(LAST_RUN_PATH)
        self.state.last_completed = {str(k): str(v) for k, v in last_run.items()}
        self.state.stats = load_json_dict(STATS_PATH)

    def reload_config(self) -> None:
        self.cfg = load_config()
        self.device.reset()

    def connect(self) -> None:
        self.device.connect(self.cfg)

    def get_latest_jpeg(self) -> bytes | None:
        return self.device.get_latest_jpeg()

    def get_resolution(self) -> tuple[int, int]:
        return self.device.get_resolution()

    def grab_jpeg(self) -> bytes | None:
        """Capture a fresh JPEG frame when idle (thread-safe)."""
        if self.state.running:
            return self.get_latest_jpeg()
        return self.device.grab_jpeg(self.cfg)

    def tap(self, x: int, y: int) -> bool:
        return self.device.tap(self.cfg, x, y)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration: int = 300) -> bool:
        return self.device.swipe(self.cfg, x1, y1, x2, y2, duration)

    def press_key(self, key: int) -> bool:
        return self.device.press_key(self.cfg, key)

    def capture_screen(self, save_path: Path = LATEST_SCREENSHOT_PATH) -> Path | None:
        img_array = self.device.capture_screen(save_path=save_path)
        if img_array is None:
            return None
        if extract_stats_from_frame(self.device.tasker, img_array, self.state.stats):
            save_json_dict(STATS_PATH, self.state.stats)
            self._emit_status()
        return save_path

    def run_entry(self, entry: str, override: dict[str, Any] | None = None) -> bool:
        self.log(f"Running pipeline entry: {entry}")
        ok = self.device.run_task(entry, override)
        self.capture_screen()
        self.log(f"Entry {entry} -> {'OK' if ok else 'FAILED'}")
        return ok

    def stop(self) -> None:
        self._stop_event.set()
        self.device.stop_tasker()
        self.log("Stop requested.")

    def _stop_game_app(self) -> bool:
        pkg = self.cfg["device"]["package_name"]
        self.log(f"Stopping app {pkg}...")
        return self.device.stop_app(pkg)

    def run_module(self, module: str) -> bool:
        self.connect()
        handlers: dict[str, Callable[[], bool]] = {
            "startup": lambda: self.run_entry("Start_BH3"),
            "lite": self._run_lite,
            "home": self._run_home,
            "material": lambda: self.run_entry("Material_Start"),
            "armada": lambda: self.run_entry("Armada_Start"),
            "claim": self._run_claim,
            "sync": lambda: self.sync_stats(manage_app=False),
            "exit": self._stop_game_app,
        }
        handler = handlers.get(module)
        if handler is None:
            raise ValueError(f"Unknown module: {module}")
        return handler()

    def _run_lite(self) -> bool:
        weekly = self.cfg["tasks"]["weekly"]
        daily = self.cfg["tasks"]["daily"]
        ok = self.run_entry("Lite_Open")
        if not ok:
            return False
        if daily.get("sim_battle", True):
            ok = self.run_entry("Lite_SimBattle") and ok
        if weekly.get("weekly_quiz", True):
            ok = self.run_entry("Lite_WeeklyQuiz") and ok
        if weekly.get("universal_mirage", True):
            ok = self.run_entry("Lite_Mirage") and ok
        self.run_entry("Lite_Close")
        return ok

    def _run_home(self) -> bool:
        daily = self.cfg["tasks"]["daily"]
        ok = self.run_entry("Home_Open")
        if not ok:
            return False
        if daily.get("home_coins", True):
            self.run_entry("Home_Coins")
        if daily.get("home_errands", True):
            self.run_entry("Home_Errands")
        if daily.get("home_expedition", True):
            ok = self.run_entry("Home_Expedition") and ok
        self.run_entry("Home_Return_Bridge")
        return ok

    def _run_claim(self) -> bool:
        daily = self.cfg.get("tasks", {}).get("daily", {})
        ok = True
        if daily.get("claim_rewards", True):
            ok = self.run_entry("Claim_Open_Tasks")
            if ok and not self._stop_event.is_set():
                ok = self.run_entry("Claim_Tasks_Flow")
            if not ok and not self._stop_event.is_set():
                self.log("Recovering to bridge via Common_Ensure_Bridge...")
                self.run_entry("Common_Ensure_Bridge")
        if daily.get("claim_mail", True) and not self._stop_event.is_set():
            ok = self.run_entry("Claim_Mail_Start") and ok
        return ok

    def _sync_stats_sequence(self) -> bool:
        self.connect()
        ok = self.run_entry("Common_Ensure_Bridge")
        if ok:
            ok = self.run_entry("Sync_Open_Tasks")
            self.run_entry("Common_Ensure_Bridge")
        return ok

    def sync_stats(self, manage_app: bool = False) -> bool:
        """Sync account stats from Bridge and Tasks screens.

        When manage_app is True, acquires the run lock, sets running state,
        launches BH3 first, and force-stops it afterward.
        """
        if not manage_app:
            return self._sync_stats_sequence()

        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("Runner is already running")
        self._stop_event.clear()
        self.cfg = load_config()
        self.state.running = True
        self.state.current_module = "sync"
        self.state.last_error = None
        self._emit_status()
        ok = False
        try:
            self.connect()
            if not self.run_entry("Start_BH3"):
                self.state.last_error = "Start_BH3 failed"
                return False
            ok = self._sync_stats_sequence()
            if ok:
                self.state.last_completed["sync"] = time.strftime("%Y-%m-%d %H:%M:%S")
                save_json_dict(LAST_RUN_PATH, self.state.last_completed)
            else:
                self.state.last_error = "sync failed"
            return ok
        except Exception as exc:
            self.state.last_error = str(exc)
            raise
        finally:
            try:
                if self.device.tasker is not None:
                    self._stop_game_app()
            finally:
                self.state.current_module = None
                self.state.running = False
                self._emit_status()
                self._run_lock.release()

    def run_all(self, modules: list[str] | None = None) -> dict[str, str]:
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("Runner is already running")
        self._stop_event.clear()
        self.cfg = load_config()
        targets = modules or list(MODULE_ORDER)
        self.state.running = True
        self.state.last_error = None
        self.state.statuses = {m: "pending" for m in targets}
        self._emit_status()

        run_error: str | None = None
        try:
            self.connect()
            for mod in targets:
                if self._stop_event.is_set():
                    self.state.statuses[mod] = "skipped"
                    continue
                self.state.current_module = mod
                self.state.statuses[mod] = "running"
                self._emit_status()
                ok = self.run_module(mod)
                self.state.statuses[mod] = "done" if ok else "failed"
                if ok:
                    self.state.last_completed[mod] = time.strftime("%Y-%m-%d %H:%M:%S")
                    save_json_dict(LAST_RUN_PATH, self.state.last_completed)
                if not ok and mod not in ("startup", "exit") and not self._stop_event.is_set():
                    self.log("Recovering to bridge via Common_Ensure_Bridge...")
                    self.run_entry("Common_Ensure_Bridge")
                self._emit_status()
        except Exception as exc:
            run_error = str(exc)
            self.state.last_error = run_error
            self.log(f"Run error: {run_error}")
        finally:
            self.state.current_module = None
            self.state.running = False
            self._emit_status()
            self._run_lock.release()
            if not self._stop_event.is_set():
                lang = str(self.cfg.get("web", {}).get("language", "zh-TW"))
                title, body = format_run_message(self.state.statuses, error=run_error, lang=lang)
                send_notifications(self.cfg, title, body, on_log=self.log)
        return self.state.statuses
