import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.runner.device import DeviceSession
from src.runner.modules import run_armada_module
from src.runner.orchestrator import BH3Runner
from src.runner.state import load_json_dict, save_json_dict
from src.runner.stats import extract_stats_from_frame


class FakeReco:
    def __init__(self, items):
        self.raw_detail = {"all": items}


class FakeNode:
    def __init__(self, items):
        self.recognition = FakeReco(items)


class FakeDetail:
    def __init__(self, items):
        self.nodes = [FakeNode(items)]


class FakeJob:
    def __init__(self, items):
        self._items = items

    def wait(self):
        return self

    def get(self):
        return FakeDetail(self._items)


class StatsAndStateTests(unittest.TestCase):
    def test_atomic_json_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "stats.json"
            save_json_dict(target, {"a": 1, "zh": "測試"})
            self.assertEqual(load_json_dict(target), {"a": 1, "zh": "測試"})
            self.assertEqual(load_json_dict(Path(tmp) / "missing.json"), {})

    def test_extract_bridge_and_task_stats_fraction_activity(self) -> None:
        tasker = MagicMock()

        def fake_ocr(_algo, jocr, _img):
            roi = jocr.roi
            if roi == [750, 260, 520, 450]:
                return FakeJob([{"text": "出击"}, {"text": "家园"}])
            if roi == [450, 0, 820, 55]:
                return FakeJob(
                    [
                        {"text": "180/240", "box": [500, 10, 60, 20]},
                        {"text": "987654", "box": [800, 10, 60, 20]},
                        {"text": "12345", "box": [1010, 10, 60, 20]},
                    ]
                )
            if roi == [140, 85, 920, 620]:
                return FakeJob(
                    [
                        {"text": "历练值", "box": [180, 600, 80, 20]},
                        {"text": "3级", "box": [200, 110, 40, 20]},
                        {"text": "450/1000", "box": [310, 110, 70, 20]},
                        {"text": "本周限制8000/10000", "box": [837, 99, 197, 22]},
                        {"text": "650/600", "box": [210, 630, 80, 20]},
                    ]
                )
            return FakeJob([])

        tasker.post_recognition.side_effect = fake_ocr
        stats = {}
        changed = extract_stats_from_frame(tasker, object(), stats, now=1700000000)
        self.assertTrue(changed)
        self.assertEqual(stats["stamina"]["value"], "180")
        self.assertEqual(stats["coins"]["value"], "987654")
        self.assertEqual(stats["crystals"]["value"], "12345")
        self.assertEqual(stats["bp_level"], {"value": "3", "exp": "450", "max": "1000", "updated_at": 1700000000})
        self.assertEqual(stats["weekly_bp"], {"value": "8000", "max": "10000", "updated_at": 1700000000})
        self.assertEqual(stats["daily_activity"], {"value": "650", "max": "600", "updated_at": 1700000000})

    def test_extract_standalone_activity_fallback_roi(self) -> None:
        tasker = MagicMock()

        def fake_ocr(_algo, jocr, _img):
            roi = jocr.roi
            if roi == [140, 85, 920, 620]:
                return FakeJob([{"text": "本周限制", "box": [600, 100, 80, 20]}])
            if roi == [140, 580, 220, 120]:
                return FakeJob([{"text": "520", "box": [200, 635, 50, 20]}])
            return FakeJob([])

        tasker.post_recognition.side_effect = fake_ocr
        stats = {}
        changed = extract_stats_from_frame(tasker, object(), stats, now=1700000100)
        self.assertTrue(changed)
        self.assertEqual(stats["daily_activity"], {"value": "520", "max": "600", "updated_at": 1700000100})

    def test_sync_stats_manage_app_sets_running_and_enforces_lock(self) -> None:
        with patch("src.runner.orchestrator.load_config", return_value={"device": {"adb_path": "adb", "address": "1.2.3.4:5555", "package_name": "pkg"}}):
            runner = BH3Runner()
            runner.connect = MagicMock()
            runner.run_entry = MagicMock(return_value=True)
            runner._stop_game_app = MagicMock(return_value=True)
            runner.device._tasker = object()

            with patch("src.runner.orchestrator.save_json_dict"):
                ok = runner.sync_stats(manage_app=True)
            self.assertTrue(ok)
            self.assertFalse(runner.state.running)
            self.assertIsNone(runner.state.current_module)
            runner._stop_game_app.assert_called_once()

            runner._run_lock.acquire()
            try:
                with self.assertRaises(RuntimeError):
                    runner.sync_stats(manage_app=True)
            finally:
                runner._run_lock.release()

    def _make_runner_for_retry_test(self) -> BH3Runner:
        runner = BH3Runner()
        runner.connect = MagicMock()
        runner._stop_game_app = MagicMock(return_value=True)
        runner._stop_event.wait = MagicMock(return_value=False)
        return runner

    def test_retry_bridge_then_restart_skips_completed_modules(self) -> None:
        cfg = {"device": {"adb_path": "adb", "address": "1.2.3.4:5555", "package_name": "pkg"}}
        with (
            patch("src.runner.orchestrator.load_config", return_value=cfg),
            patch("src.runner.orchestrator.save_json_dict"),
            patch("src.runner.orchestrator.send_notifications"),
        ):
            runner = self._make_runner_for_retry_test()
            calls: list[str] = []
            home_outcomes = [False, False, True]

            def fake_run_module(mod: str) -> bool:
                calls.append(f"mod:{mod}")
                if mod == "home":
                    return home_outcomes.pop(0)
                return True

            def fake_run_entry(entry: str, override=None) -> bool:
                calls.append(f"entry:{entry}")
                return True

            runner.run_module = MagicMock(side_effect=fake_run_module)
            runner.run_entry = MagicMock(side_effect=fake_run_entry)

            res = runner.run_all(["startup", "material", "home", "armada"])
            self.assertEqual(res, {"startup": "done", "material": "done", "home": "done", "armada": "done"})
            self.assertEqual(
                calls,
                [
                    "mod:startup",
                    "mod:material",
                    "mod:home",
                    "entry:Common_Ensure_Bridge",
                    "mod:home",
                    "entry:Start_BH3",
                    "mod:home",
                    "mod:armada",
                ],
            )
            runner._stop_game_app.assert_called_once()

    def test_retry_unknown_screen_restarts_immediately_and_marks_failed_after_two(self) -> None:
        cfg = {"device": {"adb_path": "adb", "address": "1.2.3.4:5555", "package_name": "pkg"}}
        with (
            patch("src.runner.orchestrator.load_config", return_value=cfg),
            patch("src.runner.orchestrator.save_json_dict"),
            patch("src.runner.orchestrator.send_notifications"),
        ):
            runner = self._make_runner_for_retry_test()
            calls: list[str] = []

            def fake_run_module(mod: str) -> bool:
                calls.append(f"mod:{mod}")
                return mod != "home"

            def fake_run_entry(entry: str, override=None) -> bool:
                calls.append(f"entry:{entry}")
                return entry == "Start_BH3"

            runner.run_module = MagicMock(side_effect=fake_run_module)
            runner.run_entry = MagicMock(side_effect=fake_run_entry)

            res = runner.run_all(["startup", "home", "mail"])
            self.assertEqual(res, {"startup": "done", "home": "failed", "mail": "done"})
            # Initial home fails -> Bridge recovery fails -> app restart -> home retry fails -> bridge failed -> restart for mail
            self.assertEqual(calls.count("mod:startup"), 1)
            self.assertEqual(calls.count("mod:home"), 2)
            self.assertEqual(calls.count("mod:mail"), 1)
            self.assertGreaterEqual(runner._stop_game_app.call_count, 1)

    def test_device_run_task_records_and_logs_pipeline_trace(self) -> None:
        logs: list[str] = []
        session = DeviceSession(log_fn=logs.append)

        class TraceNode:
            def __init__(self, name: str, completed: bool = True) -> None:
                self.name = name
                self.completed = completed

        class TraceDetail:
            nodes = [
                TraceNode("Armada_Start", True),
                TraceNode("", False),
                TraceNode("Armada_Check_Zero", True),
            ]

        class TraceJob:
            succeeded = True

            def wait(self) -> None:
                return None

            def get(self) -> TraceDetail:
                return TraceDetail()

        session._tasker = MagicMock()
        session._tasker.post_task.return_value = TraceJob()

        ok = session.run_task("Armada_Start")
        self.assertTrue(ok)
        self.assertEqual(
            session.last_task_nodes,
            ["Armada_Start", "<timeout/on_error>", "Armada_Check_Zero"],
        )
        self.assertEqual(
            logs,
            ["Pipeline trace (Armada_Start): Armada_Start -> <timeout/on_error> -> Armada_Check_Zero"],
        )

    def test_run_armada_module_succeeds_when_check_zero_hit(self) -> None:
        cfg = {
            "device": {"adb_path": "adb", "address": "1.2.3.4:5555", "package_name": "pkg"},
            "tasks": {"daily": {"armada_commissions": True}},
        }
        with patch("src.runner.orchestrator.load_config", return_value=cfg):
            runner = BH3Runner()
            runner.run_entry = MagicMock(return_value=True)
            runner.device.last_task_nodes = ["Armada_Start", "Armada_Open_Recycle", "Armada_Check_Zero"]
            self.assertTrue(run_armada_module(runner))

    def test_run_armada_module_fails_and_retries_when_check_zero_missing(self) -> None:
        cfg = {
            "device": {"adb_path": "adb", "address": "1.2.3.4:5555", "package_name": "pkg"},
            "tasks": {"daily": {"armada_commissions": True}},
        }
        with (
            patch("src.runner.orchestrator.load_config", return_value=cfg),
            patch("src.runner.orchestrator.save_json_dict"),
            patch("src.runner.orchestrator.send_notifications") as mock_notify,
        ):
            runner = self._make_runner_for_retry_test()
            calls: list[str] = []

            def fake_run_entry(entry: str, override=None) -> bool:
                calls.append(entry)
                if entry == "Armada_Start":
                    runner.device.last_task_nodes = ["Armada_Start", "Armada_Open_Recycle", "Armada_Pool_Tab"]
                return True

            runner.run_entry = MagicMock(side_effect=fake_run_entry)
            self.assertFalse(run_armada_module(runner))
            calls.clear()

            res = runner.run_all(["armada"])
            self.assertEqual(res, {"armada": "failed"})
            # Initial attempt + retry after bridge recovery + retry after app restart
            self.assertEqual(calls.count("Armada_Start"), 3)
            mock_notify.assert_called_once()


if __name__ == "__main__":
    unittest.main()
