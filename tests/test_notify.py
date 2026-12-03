import unittest
from unittest.mock import patch

from src.notify import format_run_message, send_notifications, validate_http_url


class NotifyTests(unittest.TestCase):
    def test_validate_http_url(self) -> None:
        self.assertEqual(validate_http_url("https://api.day.app/ "), "https://api.day.app")
        self.assertEqual(validate_http_url("http://192.168.1.50:8080/"), "http://192.168.1.50:8080")
        for bad in ("file:///etc/passwd", "ftp://example.com", "http://169.254.169.254/latest", "not-a-url"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_http_url(bad)

    def test_format_run_message_i18n(self) -> None:
        title_en, body_en = format_run_message({"startup": "done", "lite": "failed"}, error="boom", lang="en")
        self.assertIn("Task Failed", title_en)
        self.assertIn("✅ startup", body_en)
        self.assertIn("❌ lite", body_en)
        self.assertIn("Error: boom", body_en)

        title_tw, _ = format_run_message({"startup": "done"}, lang="zh-TW")
        self.assertIn("日常完成", title_tw)

    def test_send_notifications_strips_bot_prefix_and_validates_bark(self) -> None:
        cfg = {
            "notifications": {
                "telegram": {"enabled": True, "bot_token": "bot123:ABC", "chat_id": "999"},
                "bark": {"enabled": True, "server_url": "file:///etc/passwd", "device_key": "k"},
            }
        }
        with patch("src.notify._post_json", return_value=(True, "HTTP 200")) as mock_post:
            res = send_notifications(cfg, "T", "B")
        mock_post.assert_called_once_with(
            "https://api.telegram.org/bot123:ABC/sendMessage",
            {"chat_id": "999", "text": "T\nB"},
        )
        self.assertEqual(res["telegram"], "ok")
        self.assertIn("Invalid HTTP(S) URL", res["bark"])


if __name__ == "__main__":
    unittest.main()
