import copy
import json
import socket
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import uvicorn

from src.web import create_app
from src.web.schemas import MASK_SENTINEL


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


SAMPLE_CFG = {
    "device": {"adb_path": "adb", "address": "127.0.0.1:5555", "package_name": "com.example.bh3"},
    "tasks": {"daily": {"startup": True, "sync_stats": True}, "weekly": {"weekly_quiz": True}},
    "stamina": {"refill_with_potion": True, "max_potions_per_run": 5},
    "schedule": {"enabled": False, "cron": "0 6 * * *"},
    "web": {"host": "127.0.0.1", "port": 18333, "stream_mode": "auto", "language": "zh-TW", "auth_token": ""},
    "notifications": {
        "telegram": {"enabled": True, "bot_token": "secret-tg-token", "chat_id": "123456"},
        "bark": {"enabled": False, "server_url": "https://api.day.app", "device_key": "secret-bark-key"},
    },
}


class WebApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg_store = copy.deepcopy(SAMPLE_CFG)
        self.patchers = [
            patch("src.runner.orchestrator.load_config", side_effect=lambda: copy.deepcopy(self.cfg_store)),
            patch("src.web.runtime.load_config", side_effect=lambda: copy.deepcopy(self.cfg_store)),
            patch("src.web.routes_core.load_config", side_effect=lambda: copy.deepcopy(self.cfg_store)),
            patch("src.web.server.load_config", side_effect=lambda: copy.deepcopy(self.cfg_store)),
            patch("src.web.scheduler.load_config", side_effect=lambda: copy.deepcopy(self.cfg_store)),
            patch("src.web.routes_core.save_config", side_effect=self._save_cfg),
            patch("src.web.runtime.save_config", side_effect=self._save_cfg),
        ]
        for p in self.patchers:
            p.start()

        self.port = _free_port()
        self.app = create_app()
        config = uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="error")
        self.srv = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.srv.run, daemon=True)
        self.thread.start()

        for _ in range(30):
            try:
                status, _ = self._req("GET", "/api/status")
                if status == 200:
                    break
            except Exception:
                time.sleep(0.1)

    def tearDown(self) -> None:
        self.srv.should_exit = True
        self.thread.join(timeout=3)
        for p in reversed(self.patchers):
            p.stop()

    def _save_cfg(self, new_cfg) -> None:
        self.cfg_store = copy.deepcopy(new_cfg)

    def _req(self, method: str, path: str, body=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = dict(headers or {})
        if data is not None:
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_status_masks_secrets_and_config_save_preserves_them(self) -> None:
        code, data = self._req("GET", "/api/status")
        self.assertEqual(code, 200)
        notif = data["config"]["notifications"]
        self.assertEqual(notif["telegram"]["bot_token"], MASK_SENTINEL)
        self.assertEqual(notif["telegram"]["chat_id"], MASK_SENTINEL)
        self.assertEqual(notif["bark"]["device_key"], MASK_SENTINEL)

        updated = copy.deepcopy(data["config"])
        updated["device"]["address"] = "10.0.0.5:5555"
        code2, res2 = self._req("POST", "/api/config", updated)
        self.assertEqual(code2, 200)
        self.assertEqual(res2["config"]["notifications"]["telegram"]["bot_token"], MASK_SENTINEL)
        self.assertEqual(self.cfg_store["device"]["address"], "10.0.0.5:5555")
        self.assertEqual(self.cfg_store["notifications"]["telegram"]["bot_token"], "secret-tg-token")
        self.assertEqual(self.cfg_store["notifications"]["bark"]["device_key"], "secret-bark-key")

    def test_config_and_notify_validation(self) -> None:
        bad_cfg = copy.deepcopy(SAMPLE_CFG)
        bad_cfg["schedule"]["cron"] = "invalid cron"
        code, _ = self._req("POST", "/api/config", bad_cfg)
        self.assertEqual(code, 422)

        bad_notify = copy.deepcopy(SAMPLE_CFG)
        bad_notify["notifications"]["bark"]["server_url"] = "file:///etc/passwd"
        code2, _ = self._req("POST", "/api/notify/test", bad_notify)
        self.assertEqual(code2, 422)

        code3, _ = self._req("POST", "/api/language", {"language": "jp"})
        self.assertEqual(code3, 422)

    def test_optional_auth_token_enforced(self) -> None:
        cfg_auth = copy.deepcopy(SAMPLE_CFG)
        cfg_auth["web"]["auth_token"] = "my-secret-pass"
        code, _ = self._req("POST", "/api/config", cfg_auth)
        self.assertEqual(code, 200)

        code_unauth, _ = self._req("GET", "/api/status")
        self.assertEqual(code_unauth, 401)

        code_bearer, _ = self._req("GET", "/api/status", headers={"Authorization": "Bearer my-secret-pass"})
        self.assertEqual(code_bearer, 200)

        code_query, _ = self._req("GET", "/api/status?token=my-secret-pass")
        self.assertEqual(code_query, 200)

    def test_sync_conflict_when_running(self) -> None:
        rt = self.app.state.runtime
        rt.runner.state.running = True
        try:
            code, _ = self._req("POST", "/api/sync")
            self.assertEqual(code, 409)
        finally:
            rt.runner.state.running = False

    def test_auto_stream_resumes_on_run_and_keeps_on_failure(self) -> None:
        rt = self.app.state.runtime
        self.assertTrue(rt.stream_paused)

        rt.runner.state.running = True
        rt.runner.state.statuses = {"startup": "running"}
        rt.runner.state.last_error = None
        rt.emit_status()
        self.assertFalse(rt.stream_paused)

        rt.runner.state.running = False
        rt.runner.state.statuses = {"startup": "done"}
        rt.emit_status()
        self.assertTrue(rt.stream_paused)

        rt.runner.state.running = True
        rt.runner.state.statuses = {"lite": "running"}
        rt.emit_status()
        self.assertFalse(rt.stream_paused)

        rt.runner.state.running = False
        rt.runner.state.statuses = {"lite": "failed"}
        rt.emit_status()
        self.assertFalse(rt.stream_paused)

        # Refreshing dashboard re-syncs auto mode back to paused while idle
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=3) as resp:
            self.assertEqual(resp.status, 200)
        self.assertTrue(rt.stream_paused)

    def test_stream_mode_api_on_off_auto_and_validation(self) -> None:
        rt = self.app.state.runtime

        code, status = self._req("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertEqual(status["stream_mode"], "auto")
        self.assertTrue(status["stream_paused"])

        code_on, res_on = self._req("POST", "/api/stream/mode", {"mode": "on"})
        self.assertEqual(code_on, 200)
        self.assertEqual(res_on, {"stream_mode": "on", "stream_paused": False})
        self.assertEqual(self.cfg_store["web"]["stream_mode"], "on")
        self.assertFalse(rt.stream_paused)

        code_off, res_off = self._req("POST", "/api/stream/mode", {"mode": "off"})
        self.assertEqual(code_off, 200)
        self.assertEqual(res_off, {"stream_mode": "off", "stream_paused": True})
        self.assertEqual(self.cfg_store["web"]["stream_mode"], "off")

        # "off" stays paused even while runner is running
        rt.runner.state.running = True
        rt.emit_status()
        self.assertTrue(rt.stream_paused)
        rt.runner.state.running = False
        rt.emit_status()

        code_auto, res_auto = self._req("POST", "/api/stream/mode", {"mode": "auto"})
        self.assertEqual(code_auto, 200)
        self.assertEqual(res_auto, {"stream_mode": "auto", "stream_paused": True})

        code_bad, _ = self._req("POST", "/api/stream/mode", {"mode": "invalid"})
        self.assertEqual(code_bad, 422)

    def test_legacy_stream_enabled_by_default_fallback(self) -> None:
        from src.web.runtime import _resolve_stream_mode

        self.assertEqual(_resolve_stream_mode({"stream_enabled_by_default": True}), "on")
        self.assertEqual(_resolve_stream_mode({"stream_enabled_by_default": False}), "auto")
        self.assertEqual(_resolve_stream_mode({"stream_mode": "off", "stream_enabled_by_default": True}), "off")

    def test_enabled_modules_lite_monday_only(self) -> None:
        from src.web.scheduler import enabled_modules_from_config

        mon_mods = enabled_modules_from_config(self.cfg_store, weekday=0)
        tue_mods = enabled_modules_from_config(self.cfg_store, weekday=1)
        self.assertIn("lite", mon_mods)
        self.assertNotIn("lite", tue_mods)
        self.assertIn("mail", tue_mods)
        self.assertIn("claim", tue_mods)


if __name__ == "__main__":
    unittest.main()
