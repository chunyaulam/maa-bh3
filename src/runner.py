import argparse
import io
import json
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PIL import Image
from maa.controller import AdbController
from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum
from maa.pipeline import JOCR
from maa.resource import Resource
from maa.tasker import Tasker

from src.config import PROJECT_ROOT, RESOURCE_PATH, load_config
from src.notify import format_run_message, send_notifications

LATEST_SCREENSHOT_PATH = PROJECT_ROOT / "latest_screen.png"
LAST_RUN_PATH = PROJECT_ROOT / ".last_run.json"
STATS_PATH = PROJECT_ROOT / ".stats.json"

MODULE_ORDER = [
    "startup",
    "lite",
    "home",
    "material",
    "armada",
    "claim",
    "sync",
    "exit",
]


@dataclass
class RunState:
    running: bool = False
    current_module: str | None = None
    statuses: dict[str, str] = field(default_factory=dict)
    last_completed: dict[str, str] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)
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
        self._load_last_run()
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

    def _load_last_run(self) -> None:
        if LAST_RUN_PATH.exists():
            try:
                data = json.loads(LAST_RUN_PATH.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.state.last_completed = {str(k): str(v) for k, v in data.items()}
            except Exception:
                pass
        if STATS_PATH.exists():
            try:
                data = json.loads(STATS_PATH.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.state.stats = data
            except Exception:
                pass

    def _save_stats(self) -> None:
        try:
            STATS_PATH.write_text(
                json.dumps(self.state.stats, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _ocr_items(self, img_array: Any, roi: list[int]) -> list[dict[str, Any]]:
        if self._tasker is None or img_array is None:
            return []
        try:
            job = self._tasker.post_recognition("OCR", JOCR(roi=roi), img_array)
            job.wait()
            detail = job.get()
            if detail and detail.nodes:
                reco = detail.nodes[0].recognition
                if reco and reco.raw_detail:
                    return reco.raw_detail.get("all", []) or []
        except Exception:
            pass
        return []

    def _extract_stats(self, img_array: Any) -> None:
        if self._tasker is None or img_array is None:
            return
        now = int(time.time())
        changed = False

        bridge_items = self._ocr_items(img_array, [750, 260, 520, 450])
        bridge_texts = " ".join(str(x.get("text", "")) for x in bridge_items)
        if "出击" in bridge_texts and "家园" in bridge_texts:
            top_items = self._ocr_items(img_array, [450, 0, 820, 55])
            for item in top_items:
                txt = str(item.get("text", "")).strip()
                box = item.get("box") or [0, 0, 0, 0]
                x = box[0]
                m_stam = re.search(r"(\d+)\s*/\s*(\d+)", txt)
                if m_stam and 450 <= x <= 760:
                    self.state.stats["stamina"] = {
                        "value": m_stam.group(1),
                        "max": m_stam.group(2),
                        "updated_at": now,
                    }
                    changed = True
                elif 740 <= x <= 970:
                    digits = re.sub(r"\D", "", txt)
                    if len(digits) >= 4:
                        self.state.stats["coins"] = {"value": digits, "updated_at": now}
                        changed = True
                elif x >= 970:
                    digits = re.sub(r"\D", "", txt)
                    if digits:
                        self.state.stats["crystals"] = {"value": digits, "updated_at": now}
                        changed = True

        task_items = self._ocr_items(img_array, [160, 85, 720, 620])
        task_texts = " ".join(str(x.get("text", "")) for x in task_items)
        if "历练值" in task_texts or "本周限制" in task_texts:
            for item in task_items:
                txt = str(item.get("text", "")).strip()
                box = item.get("box") or [0, 0, 0, 0]
                x, y = box[0], box[1]
                if y < 155 and x < 300:
                    m_lv = re.search(r"(\d+)级", txt)
                    if m_lv:
                        cur = self.state.stats.get("bp_level", {})
                        self.state.stats["bp_level"] = {
                            "value": m_lv.group(1),
                            "max": cur.get("max", ""),
                            "updated_at": now,
                        }
                        changed = True
                if y < 155 and 250 <= x <= 480:
                    m_bpx = re.search(r"(\d+)\s*/\s*(\d+)", txt)
                    if m_bpx:
                        cur = self.state.stats.get("bp_level", {})
                        self.state.stats["bp_level"] = {
                            "value": cur.get("value", ""),
                            "max": m_bpx.group(2),
                            "updated_at": now,
                        }
                        changed = True
                if y < 155 and x >= 560:
                    m_wbp = re.search(r"(\d+)\s*/\s*(\d+)", txt)
                    if m_wbp:
                        self.state.stats["weekly_bp"] = {
                            "value": m_wbp.group(1),
                            "max": m_wbp.group(2),
                            "updated_at": now,
                        }
                        changed = True
            act_items = self._ocr_items(img_array, [170, 615, 130, 65])
            for item in act_items:
                txt = str(item.get("text", "")).strip()
                digits = re.sub(r"\D", "", txt)
                if digits and int(digits) <= 900:
                    self.state.stats["daily_activity"] = {
                        "value": digits,
                        "max": "600",
                        "updated_at": now,
                    }
                    changed = True
                    break

        if changed:
            self._save_stats()
            self._emit_status()

    def _save_last_run(self) -> None:
        try:
            LAST_RUN_PATH.write_text(
                json.dumps(self.state.last_completed, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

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
        self._extract_stats(self._controller.cached_image)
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
            return self._run_claim()
        if module == "sync":
            return self.sync_stats(manage_app=False)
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

    def sync_stats(self, manage_app: bool = False) -> bool:
        """Sync account stats from Bridge and Tasks screens.

        When manage_app is True, launches BH3 first and force-stops it afterward.
        """
        self.connect()
        assert self._controller is not None
        pkg = self.cfg["device"]["package_name"]
        try:
            if manage_app:
                if not self.run_entry("Start_BH3"):
                    return False
            ok = self.run_entry("Common_Ensure_Bridge")
            if ok:
                ok = self.run_entry("Sync_Open_Tasks")
                self.run_entry("Common_Ensure_Bridge")
            return ok
        finally:
            if manage_app:
                self.log(f"Stopping app {pkg}...")
                job = self._controller.post_stop_app(pkg)
                job.wait()

    def run_all(self, modules: list[str] | None = None) -> dict[str, str]:
        self._stop_event.clear()
        self.cfg = load_config()
        targets = modules or list(MODULE_ORDER)
        self.state.running = True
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
                    self._save_last_run()
                if not ok and mod not in ("startup", "exit") and not self._stop_event.is_set():
                    self.log("Recovering to bridge via Common_Ensure_Bridge...")
                    self.run_entry("Common_Ensure_Bridge")
                self._emit_status()
        except Exception as exc:
            run_error = str(exc)
            self.log(f"Run error: {run_error}")
        finally:
            self.state.current_module = None
            self.state.running = False
            self._emit_status()
            if not self._stop_event.is_set():
                lang = str(self.cfg.get("web", {}).get("language", "zh-TW"))
                title, body = format_run_message(self.state.statuses, error=run_error, lang=lang)
                send_notifications(self.cfg, title, body, on_log=self.log)
        return self.state.statuses


def main() -> None:
    parser = argparse.ArgumentParser(description="maa-bh3 CLI runner")
    parser.add_argument("--module", choices=MODULE_ORDER, help="Run a single module")
    parser.add_argument("--modules", nargs="+", choices=MODULE_ORDER, help="Run specific modules in order")
    parser.add_argument("--all", action="store_true", help="Run all modules")
    args = parser.parse_args()

    runner = BH3Runner()
    if args.module:
        ok = runner.sync_stats(manage_app=True) if args.module == "sync" else runner.run_module(args.module)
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
