from copy import deepcopy
from typing import Any, Literal

from apscheduler.triggers.cron import CronTrigger
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.notify import validate_http_url

MASK_SENTINEL = "••••••••"


class RunRequest(BaseModel):
    modules: list[str] | None = None


class TapRequest(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)


class SwipeRequest(BaseModel):
    x1: int = Field(ge=0)
    y1: int = Field(ge=0)
    x2: int = Field(ge=0)
    y2: int = Field(ge=0)
    duration: int = Field(default=300, ge=50, le=5000)


class StreamControlRequest(BaseModel):
    paused: bool | None = None


class StreamModeRequest(BaseModel):
    mode: Literal["auto", "on", "off"]


class KeyRequest(BaseModel):
    key: int = Field(ge=0)


class LanguageRequest(BaseModel):
    language: Literal["zh-TW", "zh-CN", "en"]


class DeviceConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    adb_path: str = Field(default="adb", min_length=1)
    address: str = Field(default="", min_length=1)
    package_name: str = Field(default="com.miHoYo.enterprise.NGHSoD", min_length=1)


class DailyTasksConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    startup: bool = True
    sim_battle: bool = True
    home_coins: bool = True
    home_errands: bool = True
    home_expedition: bool = True
    material_event: bool = True
    armada_commissions: bool = True
    armada_pool: bool = True
    claim_rewards: bool = True
    claim_mail: bool = True
    sync_stats: bool = True
    exit_game: bool = True


class WeeklyTasksConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lite_monday_only: bool = True
    weekly_quiz: bool = True
    universal_mirage: bool = True
    universal_mirage_runs: int = Field(default=10, ge=0, le=10)
    frontier_battle: bool = True


class TasksConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    daily: DailyTasksConfig = Field(default_factory=DailyTasksConfig)
    weekly: WeeklyTasksConfig = Field(default_factory=WeeklyTasksConfig)


class StaminaConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    refill_with_potion: bool = True
    max_potions_per_run: int = Field(default=5, ge=0, le=20)


class ScheduleConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    enabled: bool = True
    cron: str = "0 6 * * *"

    @field_validator("cron")
    @classmethod
    def check_cron(cls, value: str) -> str:
        cleaned = value.strip()
        CronTrigger.from_crontab(cleaned)
        return cleaned


class WebConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    host: str = Field(default="0.0.0.0", min_length=1)
    port: int = Field(default=18333, ge=1, le=65535)
    stream_mode: Literal["auto", "on", "off"] = "auto"
    language: Literal["zh-TW", "zh-CN", "en"] = "zh-TW"
    auth_token: str = ""


class TelegramConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""


class BarkConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    enabled: bool = False
    server_url: str = "https://api.day.app"
    device_key: str = ""

    @field_validator("server_url")
    @classmethod
    def check_server_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return "https://api.day.app"
        return validate_http_url(cleaned)


class NotificationsConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    bark: BarkConfig = Field(default_factory=BarkConfig)


class AppConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    device: DeviceConfig
    tasks: TasksConfig = Field(default_factory=TasksConfig)
    stamina: StaminaConfig = Field(default_factory=StaminaConfig)
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    web: WebConfig = Field(default_factory=WebConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)


_SECRET_PATHS: tuple[tuple[str, ...], ...] = (
    ("notifications", "telegram", "bot_token"),
    ("notifications", "telegram", "chat_id"),
    ("notifications", "bark", "device_key"),
    ("web", "auth_token"),
)


def _get_nested(data: dict[str, Any], path: tuple[str, ...]) -> Any:
    cur: Any = data
    for part in path:
        if not isinstance(cur, dict) or part not in cur:
            return ""
        cur = cur[part]
    return cur


def _set_nested(data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    cur = data
    for part in path[:-1]:
        cur = cur.setdefault(part, {})
    cur[path[-1]] = value


def mask_config_secrets(cfg: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of cfg with secret tokens replaced by MASK_SENTINEL."""
    masked = deepcopy(cfg)
    for path in _SECRET_PATHS:
        val = _get_nested(masked, path)
        if isinstance(val, str) and val.strip():
            _set_nested(masked, path, MASK_SENTINEL)
    return masked


def unmask_config_secrets(incoming: dict[str, Any], existing: dict[str, Any]) -> dict[str, Any]:
    """Restore any MASK_SENTINEL fields in incoming from the persisted existing config."""
    resolved = deepcopy(incoming)
    for path in _SECRET_PATHS:
        val = _get_nested(resolved, path)
        if val == MASK_SENTINEL:
            _set_nested(resolved, path, _get_nested(existing, path))
    return resolved
