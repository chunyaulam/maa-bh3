from datetime import datetime
import threading
from typing import Any, Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from src.config import load_config
from src.runner import BH3Runner


def enabled_modules_from_config(cfg: dict[str, Any], weekday: int | None = None) -> list[str]:
    """Return ordered module IDs enabled by the current task configuration.

    When ``tasks.weekly.lite_monday_only`` is true (default), ``lite`` is only
    included on Mondays (``weekday == 0``).
    """
    tasks = cfg.get("tasks", {})
    daily = tasks.get("daily", {})
    weekly = tasks.get("weekly", {})
    day = datetime.now().weekday() if weekday is None else weekday

    lite_tasks = bool(
        daily.get("sim_battle", True)
        or weekly.get("weekly_quiz", True)
        or weekly.get("universal_mirage", True)
        or weekly.get("frontier_battle", True)
    )
    lite_enabled = lite_tasks and (not bool(weekly.get("lite_monday_only", True)) or day == 0)

    rules: list[tuple[str, bool]] = [
        ("startup", bool(daily.get("startup", True))),
        ("stamina", bool(daily.get("claim_stamina", True))),
        ("material", bool(daily.get("material_event", True))),
        (
            "home",
            bool(
                daily.get("home_coins", True)
                or daily.get("home_errands", True)
                or daily.get("home_expedition", True)
            ),
        ),
        (
            "armada",
            bool(daily.get("armada_commissions", True) or daily.get("armada_pool", True)),
        ),
        ("mail", bool(daily.get("claim_mail", True))),
        ("claim", bool(daily.get("claim_rewards", True))),
        ("lite", lite_enabled),
        ("sync", bool(daily.get("sync_stats", True))),
        ("exit", bool(daily.get("exit_game", True))),
    ]
    return [name for name, enabled in rules if enabled]


class TaskScheduler:
    """Manages APScheduler cron triggers for daily automation runs."""

    def __init__(self, runner: BH3Runner, on_trigger: Callable[[], None] | None = None) -> None:
        self._runner = runner
        self._on_trigger = on_trigger or self._default_trigger
        self._scheduler = BackgroundScheduler()

    def _default_trigger(self) -> None:
        if self._runner.state.running:
            self._runner.log("Scheduled run skipped: already running.")
            return
        cfg = load_config()
        mods = enabled_modules_from_config(cfg)
        self._runner.log(f"Starting scheduled run: {mods}")
        threading.Thread(target=self._runner.run_all, args=(mods,), daemon=True).start()

    def start(self) -> None:
        self._scheduler.start()

    def shutdown(self) -> None:
        self._scheduler.shutdown(wait=False)

    def apply(self, cfg: dict[str, Any]) -> None:
        """Rebuild the cron job from config.yaml schedule settings."""
        self._scheduler.remove_all_jobs()
        sched = cfg.get("schedule", {})
        if sched.get("enabled", False):
            cron_expr = str(sched.get("cron", "0 6 * * *")).strip()
            try:
                trigger = CronTrigger.from_crontab(cron_expr)
                self._scheduler.add_job(self._on_trigger, trigger, id="daily_bh3")
                self._runner.log(f"Scheduler enabled with cron: '{cron_expr}'")
            except Exception as exc:
                self._runner.log(f"Invalid cron expression '{cron_expr}': {exc}")
        else:
            self._runner.log("Scheduler disabled.")
