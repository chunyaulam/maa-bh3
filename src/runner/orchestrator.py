from contextlib import contextmanager
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator

from src.config import load_config
from src.notify import format_run_message, send_notifications
from src.runner.device import DeviceSession
from src.runner.modules import execute_module, run_sync_sequence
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

    def is_stop_requested(self) -> bool:
        return self._stop_event.is_set()

    def _stop_game_app(self) -> bool:
        pkg = self.cfg["device"]["package_name"]
        self.log(f"Stopping app {pkg}...")
        return self.device.stop_app(pkg)

    def run_module(self, module: str) -> bool:
        return execute_module(self, module)

    @contextmanager
    def _run_session(self) -> Iterator[None]:
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("Runner is already running")
        self._stop_event.clear()
        self.cfg = load_config()
        self.state.running = True
        self.state.last_error = None
        try:
            yield
        finally:
            self.state.current_module = None
            self.state.running = False
            self._emit_status()
            self._run_lock.release()

    def sync_stats(self, manage_app: bool = False) -> bool:
        """Sync account stats from Bridge and Tasks screens.

        When manage_app is True, acquires the run lock, sets running state,
        launches BH3 first, and force-stops it afterward.
        """
        if not manage_app:
            return run_sync_sequence(self)

        with self._run_session():
            self.state.current_module = "sync"
            self._emit_status()
            ok = False
            try:
                self.connect()
                if not self.run_entry("Start_BH3"):
                    self.state.last_error = "Start_BH3 failed"
                    return False
                ok = run_sync_sequence(self)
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
                if self.device.tasker is not None:
                    self._stop_game_app()

    def _restart_app_to_bridge(self) -> bool:
        """Force-stop the game app and relaunch to the Bridge screen."""
        if self.is_stop_requested():
            return False
        self._stop_game_app()
        if self._stop_event.wait(1.5):
            return False
        return self.run_entry("Start_BH3")

    def _run_module_with_retries(self, mod: str) -> bool:
        """Run a module with up to two recovery retries before marking it failed."""
        ok = self.run_module(mod)
        if ok or self.is_stop_requested():
            return ok
        if mod == "exit":
            return False
        if mod == "startup":
            for attempt in (1, 2):
                if self.is_stop_requested():
                    return False
                self.log(f"Module startup failed; retry {attempt}/2: restarting app...")
                if self._restart_app_to_bridge():
                    return True
            return False

        self.log(f"Module {mod} failed; retry 1/2: recovering to bridge via Common_Ensure_Bridge...")
        if self.run_entry("Common_Ensure_Bridge") and not self.is_stop_requested():
            if self.run_module(mod):
                return True

        if self.is_stop_requested():
            return False

        self.log(f"Module {mod} still failed; retry 2/2: restarting app to bridge...")
        if self._restart_app_to_bridge() and not self.is_stop_requested():
            if self.run_module(mod):
                return True

        if not self.is_stop_requested():
            self.log(f"Module {mod} failed after 2 retries; marking failed and recovering bridge...")
            if not self.run_entry("Common_Ensure_Bridge") and not self.is_stop_requested():
                self._restart_app_to_bridge()
        return False

    def run_all(self, modules: list[str] | None = None) -> dict[str, str]:
        targets = modules or list(MODULE_ORDER)
        run_error: str | None = None
        with self._run_session():
            self.state.statuses = {m: "pending" for m in targets}
            self._emit_status()
            try:
                self.connect()
                for mod in targets:
                    if self._stop_event.is_set():
                        self.state.statuses[mod] = "skipped"
                        continue
                    self.state.current_module = mod
                    self.state.statuses[mod] = "running"
                    self._emit_status()
                    ok = self._run_module_with_retries(mod)
                    self.state.statuses[mod] = "done" if ok else "failed"
                    if ok:
                        self.state.last_completed[mod] = time.strftime("%Y-%m-%d %H:%M:%S")
                        save_json_dict(LAST_RUN_PATH, self.state.last_completed)
                    self._emit_status()
            except Exception as exc:
                run_error = str(exc)
                self.state.last_error = run_error
                self.log(f"Run error: {run_error}")

        if not self._stop_event.is_set():
            lang = str(self.cfg.get("web", {}).get("language", "zh-TW"))
            title, body = format_run_message(self.state.statuses, error=run_error, lang=lang)
            send_notifications(self.cfg, title, body, on_log=self.log)
        return self.state.statuses
