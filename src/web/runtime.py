import asyncio
import json
import threading
from typing import Any

from src.config import load_config, save_config
from src.runner import BH3Runner, RunState
from src.stream import ScrcpyStreamer
from src.web.scheduler import TaskScheduler

VALID_STREAM_MODES = ("auto", "on", "off")


def _resolve_stream_mode(web_cfg: dict[str, Any]) -> str:
    mode = str(web_cfg.get("stream_mode", "")).strip().lower()
    if mode in VALID_STREAM_MODES:
        return mode
    if web_cfg.get("stream_enabled_by_default"):
        return "on"
    return "auto"


class SSEBroker:
    """Thread-safe Server-Sent Events pub/sub queue manager."""

    def __init__(self) -> None:
        self._subscribers: list[asyncio.Queue[str]] = []
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue()
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[str]) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def broadcast(self, event: str, data: Any) -> None:
        if self._loop is None:
            return
        payload = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        with self._lock:
            for q in list(self._subscribers):
                self._loop.call_soon_threadsafe(q.put_nowait, payload)


class WebRuntime:
    """Shared runtime services and streaming state for the FastAPI dashboard."""

    def __init__(self) -> None:
        self.broker = SSEBroker()
        cfg = load_config()
        web = cfg.get("web", {})
        self.stream_mode: str = _resolve_stream_mode(web)
        self.stream_paused: bool = self._compute_stream_paused(running=False)
        self.stream_fps: float = 0.0
        self.auth_token: str = str(web.get("auth_token", "")).strip()
        self._was_running: bool = False
        self._video_clients: int = 0
        self._video_lock = threading.Lock()

        self.runner = BH3Runner(
            on_log=self._on_log,
            on_status=self._on_status,
        )
        dev = cfg["device"]
        self.streamer = ScrcpyStreamer(adb_path=dev["adb_path"], address=dev["address"])
        self.scheduler = TaskScheduler(self.runner)

    def _compute_stream_paused(self, running: bool | None = None) -> bool:
        is_running = self.runner.state.running if running is None else running
        if self.stream_mode == "off":
            return True
        if self.stream_mode == "on":
            return False
        return not is_running

    def refresh_web_settings(self, cfg: dict[str, Any]) -> None:
        web = cfg.get("web", {})
        self.auth_token = str(web.get("auth_token", "")).strip()
        self.stream_mode = _resolve_stream_mode(web)
        self.stream_paused = self._compute_stream_paused()
        if self.stream_paused:
            self.streamer.stop()
            self.stream_fps = 0.0

    def _on_log(self, line: str) -> None:
        self.broker.broadcast("log", {"line": line})

    def status_payload(self, state: RunState | None = None) -> dict[str, Any]:
        st = state or self.runner.state
        return {
            "running": st.running,
            "current_module": st.current_module,
            "statuses": st.statuses,
            "last_completed": st.last_completed,
            "stats": st.stats,
            "stream_mode": self.stream_mode,
            "stream_paused": self.stream_paused,
            "stream_fps": self.stream_fps,
        }

    def _on_status(self, state: RunState) -> None:
        was_running = self._was_running
        self._was_running = state.running
        if self.stream_mode == "off":
            self.stream_paused = True
            self.streamer.stop()
            self.stream_fps = 0.0
        elif self.stream_mode == "on":
            self.stream_paused = False
        else:
            if state.running and not was_running:
                self.stream_paused = False
            elif not state.running and was_running:
                has_failure = bool(state.last_error) or any(
                    v == "failed" for v in state.statuses.values()
                )
                if has_failure:
                    self.stream_paused = False
                else:
                    self.stream_paused = True
                    self.streamer.stop()
                    self.stream_fps = 0.0
        self.broker.broadcast("status", self.status_payload(state))

    def emit_status(self) -> None:
        self._on_status(self.runner.state)

    def set_stream_mode(self, mode: str, persist: bool = True) -> tuple[str, bool]:
        if mode not in VALID_STREAM_MODES:
            raise ValueError(f"Invalid stream mode: {mode}")
        self.stream_mode = mode
        self.stream_paused = self._compute_stream_paused()
        if self.stream_paused:
            self.streamer.stop()
            self.stream_fps = 0.0
        if persist:
            try:
                cfg = load_config()
                web = cfg.setdefault("web", {})
                web["stream_mode"] = mode
                web.pop("stream_enabled_by_default", None)
                save_config(cfg)
                self.runner.cfg = cfg
            except Exception:
                pass
        self.broker.broadcast("status", self.status_payload())
        return self.stream_mode, self.stream_paused

    def set_stream_paused(self, paused: bool | None = None) -> bool:
        target_paused = (not self.stream_paused) if paused is None else paused
        mode = "off" if target_paused else "on"
        _, result_paused = self.set_stream_mode(mode, persist=False)
        return result_paused

    def sync_stream_on_connect(self) -> None:
        """Align stream_paused with stream_mode when a browser loads/refreshes the page."""
        desired = self._compute_stream_paused()
        if self.stream_paused != desired:
            self.stream_paused = desired
            if self.stream_paused:
                self.streamer.stop()
                self.stream_fps = 0.0
            self.broker.broadcast("status", self.status_payload())

    def set_fps(self, fps: float, broadcast: bool = True) -> None:
        self.stream_fps = fps
        if broadcast:
            self.broker.broadcast("fps", {"stream_fps": fps})

    def enter_video_client(self) -> None:
        with self._video_lock:
            self._video_clients += 1

    def leave_video_client(self) -> None:
        with self._video_lock:
            self._video_clients = max(0, self._video_clients - 1)
            if self._video_clients == 0:
                self.streamer.stop()
                self.stream_paused = self._compute_stream_paused()
        self.set_fps(0.0, broadcast=True)
