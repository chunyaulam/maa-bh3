import ipaddress
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable


def validate_http_url(url: str) -> str:
    """Validate that a webhook/notification URL uses http(s) and is not a link-local metadata IP."""
    cleaned = url.strip().rstrip("/")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Invalid HTTP(S) URL: {url!r}")
    try:
        ip = ipaddress.ip_address(parsed.hostname)
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            raise ValueError(f"Disallowed target IP address: {parsed.hostname}")
    except ValueError as exc:
        if "Disallowed target IP" in str(exc):
            raise
    return cleaned


def _post_json(url: str, payload: dict[str, Any], timeout: int = 10) -> tuple[bool, str]:
    cleaned_url = validate_http_url(url)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        cleaned_url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                return True, f"HTTP {resp.status}"
            return False, f"HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}: {exc.reason}"
    except Exception as exc:
        return False, str(exc)


STATUS_EMOJI = {
    "done": "✅",
    "failed": "❌",
    "skipped": "⏭️",
    "running": "🔄",
    "pending": "⏳",
}

NOTIFY_I18N = {
    "zh-TW": {
        "ok_title": "✅ maa-bh3 日常完成",
        "fail_title": "❌ maa-bh3 任務失敗",
        "error_prefix": "錯誤",
        "test_title": "🔔 maa-bh3 測試通知",
        "test_body": "推送設定正常。",
    },
    "zh-CN": {
        "ok_title": "✅ maa-bh3 日常完成",
        "fail_title": "❌ maa-bh3 任务失败",
        "error_prefix": "错误",
        "test_title": "🔔 maa-bh3 测试通知",
        "test_body": "推送设置正常。",
    },
    "en": {
        "ok_title": "✅ maa-bh3 Daily Completed",
        "fail_title": "❌ maa-bh3 Task Failed",
        "error_prefix": "Error",
        "test_title": "🔔 maa-bh3 Test Notification",
        "test_body": "Push notification is working.",
    },
}


def get_notify_strings(cfg: dict[str, Any]) -> dict[str, str]:
    lang = str(cfg.get("web", {}).get("language", "zh-TW"))
    return NOTIFY_I18N.get(lang, NOTIFY_I18N["zh-TW"])


def format_run_message(
    statuses: dict[str, str],
    error: str | None = None,
    lang: str = "zh-TW",
) -> tuple[str, str]:
    """Build localized notification title and body with status emojis."""
    tr = NOTIFY_I18N.get(lang, NOTIFY_I18N["zh-TW"])
    failed = [k for k, v in statuses.items() if v == "failed"]
    title = tr["fail_title"] if (error or failed) else tr["ok_title"]

    lines = [f"{STATUS_EMOJI.get(v, v)} {k}" for k, v in statuses.items()]
    if error:
        lines.append(f"{tr['error_prefix']}: {error}")
    return title, "\n".join(lines)


def send_notifications(
    cfg: dict[str, Any],
    title: str,
    body: str,
    on_log: Callable[[str], None] | None = None,
) -> dict[str, str]:
    """Send notifications to enabled Telegram and Bark channels."""
    notif = cfg.get("notifications", {})
    results: dict[str, str] = {}

    tg = notif.get("telegram", {})
    if tg.get("enabled"):
        token = str(tg.get("bot_token", "")).strip()
        if token.startswith("bot"):
            token = token[3:]
        chat_id = str(tg.get("chat_id", "")).strip()
        if token and chat_id:
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            ok, msg = _post_json(url, {"chat_id": chat_id, "text": f"{title}\n{body}"})
            results["telegram"] = "ok" if ok else msg
            if on_log:
                on_log(f"Telegram notification -> {results['telegram']}")
        else:
            results["telegram"] = "missing bot_token or chat_id"
            if on_log:
                on_log(f"Telegram notification skipped: {results['telegram']}")

    bark = notif.get("bark", {})
    if bark.get("enabled"):
        server_raw = str(bark.get("server_url", "https://api.day.app")).strip()
        key = str(bark.get("device_key", "")).strip()
        if server_raw and key:
            try:
                server = validate_http_url(server_raw)
                url = f"{server}/push"
                ok, msg = _post_json(
                    url, {"device_key": key, "title": title, "body": body, "group": "maa-bh3"}
                )
                results["bark"] = "ok" if ok else msg
            except ValueError as exc:
                results["bark"] = str(exc)
            if on_log:
                on_log(f"Bark notification -> {results['bark']}")
        else:
            results["bark"] = "missing server_url or device_key"
            if on_log:
                on_log(f"Bark notification skipped: {results['bark']}")

    return results
