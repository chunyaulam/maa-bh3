import io
import threading
from pathlib import Path
from typing import Any, Callable

from PIL import Image
from maa.controller import AdbController
from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum
from maa.resource import Resource
from maa.tasker import Tasker

from src.config import RESOURCE_PATH
from src.runner.state import LATEST_SCREENSHOT_PATH


class DeviceSession:
    """Thread-safe wrapper around MaaFramework AdbController, Resource, and Tasker."""

    def __init__(self, log_fn: Callable[[str], None]) -> None:
        self._log = log_fn
        self._ctrl_lock = threading.RLock()
        self._latest_jpeg: bytes | None = None
        self._resolution: tuple[int, int] = (1280, 720)
        self._controller: AdbController | None = None
        self._resource: Resource | None = None
        self._tasker: Tasker | None = None
        self.last_task_nodes: list[str] = []

    @property
    def tasker(self) -> Tasker | None:
        return self._tasker

    def reset(self) -> None:
        """Drop cached MaaFramework handles so the next operation reconnects with fresh config."""
        with self._ctrl_lock:
            self._controller = None
            self._resource = None
            self._tasker = None
            self.last_task_nodes = []

    def connect(self, cfg: dict[str, Any]) -> None:
        """Initialize ADB controller, resource bundle, and Tasker if not already connected."""
        with self._ctrl_lock:
            if self._tasker is not None:
                return
            dev = cfg["device"]
            Tasker.set_stdout_level(0)
            self._log(f"Connecting to {dev['address']}...")
            ctrl = AdbController(
                adb_path=dev["adb_path"],
                address=dev["address"],
                screencap_methods=MaaAdbScreencapMethodEnum.EncodeToFileAndPull,
                input_methods=MaaAdbInputMethodEnum.AdbShell,
            )
            job = ctrl.post_connection()
            job.wait()
            if not job.succeeded:
                raise RuntimeError(f"Failed to connect ADB to {dev['address']}")

            res = Resource()
            res_job = res.post_bundle(RESOURCE_PATH)
            res_job.wait()
            if not res_job.succeeded:
                raise RuntimeError(f"Failed to load resource bundle from {RESOURCE_PATH}")

            tasker = Tasker()
            tasker.bind(res, ctrl)
            if not tasker.inited:
                raise RuntimeError("Failed to initialize MaaFramework Tasker")

            self._controller = ctrl
            self._resource = res
            self._tasker = tasker
            self._log("MaaFramework Tasker initialized.")

    def _update_cached_jpeg(self, img_array: Any, save_path: Path | None = None) -> bytes:
        img = Image.fromarray(img_array[:, :, ::-1])
        self._resolution = img.size
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75)
        jpeg = buf.getvalue()
        self._latest_jpeg = jpeg
        if save_path is not None:
            save_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(save_path)
        return jpeg

    def get_latest_jpeg(self) -> bytes | None:
        """Return the last cached screenshot JPEG bytes, falling back to disk."""
        if self._latest_jpeg is not None:
            return self._latest_jpeg
        if LATEST_SCREENSHOT_PATH.exists():
            return LATEST_SCREENSHOT_PATH.read_bytes()
        return None

    def get_resolution(self) -> tuple[int, int]:
        return self._resolution

    def grab_jpeg(self, cfg: dict[str, Any]) -> bytes | None:
        """Capture a fresh JPEG frame via ADB (thread-safe)."""
        with self._ctrl_lock:
            self.connect(cfg)
            assert self._controller is not None
            cap = self._controller.post_screencap()
            cap.wait()
            if not cap.succeeded:
                return self.get_latest_jpeg()
            return self._update_cached_jpeg(self._controller.cached_image)

    def capture_screen(self, save_path: Path = LATEST_SCREENSHOT_PATH) -> Any | None:
        """Capture a frame via the active controller, update JPEG cache, and return raw BGR image."""
        with self._ctrl_lock:
            if self._controller is None:
                return None
            cap = self._controller.post_screencap()
            cap.wait()
            if not cap.succeeded:
                return None
            img_array = self._controller.cached_image
            self._update_cached_jpeg(img_array, save_path=save_path)
            return img_array

    def _run_controller_job(
        self, cfg: dict[str, Any], submit: Callable[[AdbController], Any]
    ) -> bool:
        with self._ctrl_lock:
            self.connect(cfg)
            assert self._controller is not None
            job = submit(self._controller)
            job.wait()
            return job.succeeded

    def tap(self, cfg: dict[str, Any], x: int, y: int) -> bool:
        """Send a tap at device coordinates (x, y)."""
        return self._run_controller_job(cfg, lambda c: c.post_click(x, y))

    def swipe(
        self, cfg: dict[str, Any], x1: int, y1: int, x2: int, y2: int, duration: int = 300
    ) -> bool:
        """Send a swipe from (x1, y1) to (x2, y2)."""
        return self._run_controller_job(cfg, lambda c: c.post_swipe(x1, y1, x2, y2, duration))

    def press_key(self, cfg: dict[str, Any], key: int) -> bool:
        """Send an Android keyevent (e.g. 3=Home, 4=Back, 187=Recents/Menu)."""
        return self._run_controller_job(cfg, lambda c: c.post_click_key(key))

    def run_task(self, entry: str, override: dict[str, Any] | None = None) -> bool:
        """Execute a MaaFramework pipeline entry and wait for completion."""
        assert self._tasker is not None
        self.last_task_nodes = []
        job = self._tasker.post_task(entry, override or {})
        job.wait()
        detail = job.get()
        if detail and getattr(detail, "nodes", None):
            nodes: list[str] = []
            for n in detail.nodes:
                name = getattr(n, "name", "")
                if name:
                    nodes.append(name)
                elif not getattr(n, "completed", True):
                    nodes.append("<timeout/on_error>")
            self.last_task_nodes = nodes
            if nodes:
                self._log(f"Pipeline trace ({entry}): {' -> '.join(nodes)}")
        return job.succeeded

    def stop_app(self, package_name: str) -> bool:
        """Force-stop an Android package on the target device."""
        with self._ctrl_lock:
            if self._controller is None:
                return False
            job = self._controller.post_stop_app(package_name)
            job.wait()
            return job.succeeded

    def stop_tasker(self) -> None:
        """Request MaaFramework Tasker to abort the active task."""
        if self._tasker is not None:
            self._tasker.post_stop().wait()
