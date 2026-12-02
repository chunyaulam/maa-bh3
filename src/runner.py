import argparse
import io
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PIL import Image
from maa.controller import AdbController
from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum
from maa.resource import Resource
from maa.tasker import Tasker

from src.config import PROJECT_ROOT, RESOURCE_PATH, load_config

LATEST_SCREENSHOT_PATH = PROJECT_ROOT / "latest_screen.png"

MODULE_ORDER = [
    "startup",
    "lite",
    "home",
    "material",
    "armada",
    "claim",
    "exit",
]


@dataclass
class RunState:
    running: bool = False
    current_module: str | None = None
    statuses: dict[str, str] = field(default_factory=dict)
    logs: list[str] = field(default_factory=list)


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
        self._stop_event = threading.Event()
        self._ctrl_lock = threading.Lock()
        self._latest_jpeg: bytes | None = None
        self._resolution: tuple[int, int] = (1280, 720)
        self._controller: AdbController | None = None
        self._resource: Resource | None = None
        self._tasker: Tasker | None = None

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

    def reload_config(self) -> None:
        self.cfg = load_config()
        self._controller = None
        self._resource = None
        self._tasker = None

    def connect(self) -> None:
        if self._tasker is not None:
            return
        dev = self.cfg["device"]
        Tasker.set_stdout_level(0)
        self.log(f"Connecting to {dev['address']}...")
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
        self.log("MaaFramework Tasker initialized.")

    def _update_cached_jpeg(self, img_array: Any, save_path: Path | None = None) -> bytes:
        img = Image.fromarray(img_array[:, :, ::-1])
        self._resolution = img.size
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75)
        jpeg = buf.getvalue()
        self._latest_jpeg = jpeg
        if save_path is not None:
            img.save(save_path)
        return jpeg

    def get_latest_jpeg(self) -> bytes | None:
        if self._latest_jpeg is not None:
            return self._latest_jpeg
        if LATEST_SCREENSHOT_PATH.exists():
            return LATEST_SCREENSHOT_PATH.read_bytes()
        return None

    def get_resolution(self) -> tuple[int, int]:
        return self._resolution

    def grab_jpeg(self) -> bytes | None:
        """Capture a fresh JPEG frame when idle (thread-safe)."""
        if self.state.running:
            return self.get_latest_jpeg()
        with self._ctrl_lock:
            self.connect()
            assert self._controller is not None
            cap = self._controller.post_screencap()
            cap.wait()
            if not cap.succeeded:
                return self.get_latest_jpeg()
            return self._update_cached_jpeg(self._controller.cached_image)

    def tap(self, x: int, y: int) -> bool:
        """Send a tap at device coordinates (x, y)."""
        with self._ctrl_lock:
            self.connect()
            assert self._controller is not None
            job = self._controller.post_click(x, y)
            job.wait()
            return job.succeeded

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration: int = 300) -> bool:
        """Send a swipe from (x1, y1) to (x2, y2)."""
        with self._ctrl_lock:
            self.connect()
            assert self._controller is not None
            job = self._controller.post_swipe(x1, y1, x2, y2, duration)
            job.wait()
            return job.succeeded

    def press_key(self, key: int) -> bool:
        """Send an Android keyevent (e.g. 3=Home, 4=Back, 187=Recents/Menu)."""
        with self._ctrl_lock:
            self.connect()
            assert self._controller is not None
            job = self._controller.post_click_key(key)
            job.wait()
            return job.succeeded

    def capture_screen(self, save_path: Path = LATEST_SCREENSHOT_PATH) -> Path | None:
        if self._controller is None:
            return None
        cap = self._controller.post_screencap()
        cap.wait()
        if not cap.succeeded:
            return None
        self._update_cached_jpeg(self._controller.cached_image, save_path=save_path)
        return save_path

    def run_entry(self, entry: str, override: dict[str, Any] | None = None) -> bool:
        assert self._tasker is not None
        self.log(f"Running pipeline entry: {entry}")
        job = self._tasker.post_task(entry, override or {})
        job.wait()
        self.capture_screen()
        ok = job.succeeded
        self.log(f"Entry {entry} -> {'OK' if ok else 'FAILED'}")
        return ok

    def stop(self) -> None:
        self._stop_event.set()
        if self._tasker is not None:
            self._tasker.post_stop().wait()
        self.log("Stop requested.")

    def run_module(self, module: str) -> bool:
        self.connect()
        assert self._controller is not None
        pkg = self.cfg["device"]["package_name"]

        if module == "startup":
            return self.run_entry("Start_BH3")
        if module == "lite":
            return self._run_lite()
        if module == "home":
            return self._run_home()
        if module == "material":
            return self.run_entry("Material_Start")
        if module == "armada":
            return self.run_entry("Armada_Start")
        if module == "claim":
            return self.run_entry("Claim_Start")
        if module == "exit":
            self.log(f"Stopping app {pkg}...")
            job = self._controller.post_stop_app(pkg)
            job.wait()
            return job.succeeded
        raise ValueError(f"Unknown module: {module}")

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

    def run_all(self, modules: list[str] | None = None) -> dict[str, str]:
        self._stop_event.clear()
        self.cfg = load_config()
        targets = modules or list(MODULE_ORDER)
        self.state.running = True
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
                ok = self.run_module(mod)
                self.state.statuses[mod] = "done" if ok else "failed"
                if not ok and mod not in ("startup", "exit") and not self._stop_event.is_set():
                    self.log("Recovering to bridge via Common_Ensure_Bridge...")
                    self.run_entry("Common_Ensure_Bridge")
                self._emit_status()
        finally:
            self.state.current_module = None
            self.state.running = False
            self._emit_status()
        return self.state.statuses


def main() -> None:
    parser = argparse.ArgumentParser(description="maa-bh3 CLI runner")
    parser.add_argument("--module", choices=MODULE_ORDER, help="Run a single module")
    parser.add_argument("--modules", nargs="+", choices=MODULE_ORDER, help="Run specific modules in order")
    parser.add_argument("--all", action="store_true", help="Run all modules")
    args = parser.parse_args()

    runner = BH3Runner()
    if args.module:
        ok = runner.run_module(args.module)
        raise SystemExit(0 if ok else 1)
    if args.modules:
        res = runner.run_all(args.modules)
        print("Results:", res)
    elif args.all:
        res = runner.run_all()
        print("Results:", res)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
