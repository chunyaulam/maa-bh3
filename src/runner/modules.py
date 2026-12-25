from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from src.runner.orchestrator import BH3Runner


def run_lite_module(runner: "BH3Runner") -> bool:
    """Execute One-Click LITE tasks (Sim Battle, Weekly Quiz, Mirage, Frontier, BP Chest)."""
    weekly = runner.cfg["tasks"]["weekly"]
    daily = runner.cfg["tasks"]["daily"]
    ok = runner.run_entry("Lite_Open")
    if not ok:
        return False
    if daily.get("sim_battle", True):
        ok = runner.run_entry("Lite_SimBattle") and ok
    if weekly.get("weekly_quiz", True):
        ok = runner.run_entry("Lite_WeeklyQuiz") and ok
    if weekly.get("universal_mirage", True):
        ok = runner.run_entry("Lite_Mirage") and ok
    if weekly.get("frontier_battle", True):
        ok = runner.run_entry("Lite_Frontier") and ok
    runner.run_entry("Lite_Close_Carousel")
    ok = runner.run_entry("Lite_BP_Chest") and ok
    return ok


def run_home_module(runner: "BH3Runner") -> bool:
    """Execute Home tasks (coins, errands, expeditions) and return to Bridge."""
    daily = runner.cfg["tasks"]["daily"]
    ok = runner.run_entry("Home_Open")
    if not ok:
        return False
    if daily.get("home_coins", True):
        runner.run_entry("Home_Coins")
    if daily.get("home_errands", True):
        runner.run_entry("Home_Errands")
    if daily.get("home_expedition", True):
        ok = runner.run_entry("Home_Expedition") and ok
    runner.run_entry("Home_Return_Bridge")
    return ok


def run_claim_module(runner: "BH3Runner") -> bool:
    """Claim daily task rewards, activity chests, and BP rewards."""
    daily = runner.cfg.get("tasks", {}).get("daily", {})
    if not daily.get("claim_rewards", True):
        return True
    ok = runner.run_entry("Claim_Open_Tasks")
    if ok and not runner.is_stop_requested():
        ok = runner.run_entry("Claim_Tasks_Flow")
    if not ok and not runner.is_stop_requested():
        runner.log("Recovering to bridge via Common_Ensure_Bridge...")
        runner.run_entry("Common_Ensure_Bridge")
    return ok


def run_mail_module(runner: "BH3Runner") -> bool:
    """Claim all pending in-game mail from Bridge and return to Bridge."""
    if not runner.cfg.get("tasks", {}).get("daily", {}).get("claim_mail", True):
        return True
    return runner.run_entry("Claim_Mail_Start")


def run_armada_module(runner: "BH3Runner") -> bool:
    """Execute Armada commissions, pool, and contribution claims.

    When daily.armada_commissions is enabled, require Armada_Check_Zero (0/8)
    to be hit in the pipeline node trace; otherwise report failure so retries
    and failure notifications trigger.
    """
    ok = runner.run_entry("Armada_Start")
    if not ok:
        return False
    daily = runner.cfg.get("tasks", {}).get("daily", {})
    if daily.get("armada_commissions", True):
        nodes = getattr(runner.device, "last_task_nodes", [])
        if "Armada_Check_Zero" not in nodes:
            runner.log("Armada commissions incomplete (0/8 not reached); marking armada as failed.")
            return False
    return True


def run_sync_sequence(runner: "BH3Runner") -> bool:
    """Navigate Bridge -> Tasks -> Bridge to capture and OCR account stats."""
    runner.connect()
    ok = runner.run_entry("Common_Ensure_Bridge")
    if ok:
        ok = runner.run_entry("Sync_Open_Tasks")
        runner.run_entry("Common_Ensure_Bridge")
    return ok


def execute_module(runner: "BH3Runner", module: str) -> bool:
    """Dispatch a single automation module by ID."""
    runner.connect()
    handlers: dict[str, Callable[[], bool]] = {
        "startup": lambda: runner.run_entry("Start_BH3"),
        "stamina": lambda: runner.run_entry("Stamina_Start"),
        "material": lambda: runner.run_entry("Material_Start"),
        "home": lambda: run_home_module(runner),
        "armada": lambda: run_armada_module(runner),
        "mail": lambda: run_mail_module(runner),
        "claim": lambda: run_claim_module(runner),
        "lite": lambda: run_lite_module(runner),
        "sync": lambda: runner.sync_stats(manage_app=False),
        "exit": runner._stop_game_app,
    }
    handler = handlers.get(module)
    if handler is None:
        raise ValueError(f"Unknown module: {module}")
    return handler()
