import re
import time
from typing import Any

from maa.pipeline import JOCR
from maa.tasker import Tasker


def ocr_items(tasker: Tasker | None, img_array: Any, roi: list[int]) -> list[dict[str, Any]]:
    """Run MaaFramework OCR on an image region and return raw recognition entries."""
    if tasker is None or img_array is None:
        return []
    try:
        job = tasker.post_recognition("OCR", JOCR(roi=roi), img_array)
        job.wait()
        detail = job.get()
        if detail and detail.nodes:
            reco = detail.nodes[0].recognition
            if reco and reco.raw_detail:
                return reco.raw_detail.get("all", []) or []
    except Exception:
        pass
    return []


def _parse_bridge_stats(
    tasker: Tasker, img_array: Any, stats: dict[str, Any], now: int
) -> bool:
    """Extract stamina, coins, and crystals when the frame shows the Bridge screen."""
    bridge_items = ocr_items(tasker, img_array, [750, 260, 520, 450])
    bridge_texts = " ".join(str(x.get("text", "")) for x in bridge_items)
    if "出击" not in bridge_texts or "家园" not in bridge_texts:
        return False

    changed = False
    top_items = ocr_items(tasker, img_array, [450, 0, 820, 55])
    for item in top_items:
        txt = str(item.get("text", "")).strip()
        box = item.get("box") or [0, 0, 0, 0]
        x = box[0]
        m_stam = re.search(r"(\d+)\s*/\s*(\d+)", txt)
        if m_stam and 450 <= x <= 760:
            stats["stamina"] = {
                "value": m_stam.group(1),
                "max": m_stam.group(2),
                "updated_at": now,
            }
            changed = True
        elif 740 <= x <= 970:
            digits = re.sub(r"\D", "", txt)
            if len(digits) >= 4:
                stats["coins"] = {"value": digits, "updated_at": now}
                changed = True
        elif x >= 970:
            digits = re.sub(r"\D", "", txt)
            if digits:
                stats["crystals"] = {"value": digits, "updated_at": now}
                changed = True
    return changed


def _parse_activity_entry(items: list[dict[str, Any]], now: int) -> dict[str, Any] | None:
    """Parse daily activity as 'val/max' first, falling back to a standalone number <= 900."""
    for item in items:
        txt = str(item.get("text", "")).strip()
        m_frac = re.search(r"(\d+)\s*/\s*(\d+)", txt)
        if m_frac and int(m_frac.group(1)) <= 900:
            return {
                "value": m_frac.group(1),
                "max": m_frac.group(2),
                "updated_at": now,
            }
        m_single = re.fullmatch(r"\D*(\d{1,3})\D*", txt)
        if m_single and int(m_single.group(1)) <= 900:
            return {
                "value": m_single.group(1),
                "max": "600",
                "updated_at": now,
            }
    return None


def _parse_task_stats(
    tasker: Tasker, img_array: Any, stats: dict[str, Any], now: int
) -> bool:
    """Extract BP level/XP, weekly BP, and daily activity when the frame shows the Tasks screen."""
    task_items = ocr_items(tasker, img_array, [140, 85, 740, 620])
    task_texts = " ".join(str(x.get("text", "")) for x in task_items)
    if "历练值" not in task_texts and "本周限制" not in task_texts:
        return False

    changed = False
    activity_candidates: list[dict[str, Any]] = []
    for item in task_items:
        txt = str(item.get("text", "")).strip()
        box = item.get("box") or [0, 0, 0, 0]
        x, y = box[0], box[1]
        if y < 155 and x < 300:
            m_lv = re.search(r"(\d+)级", txt)
            if m_lv:
                cur = dict(stats.get("bp_level", {}))
                cur.update({"value": m_lv.group(1), "updated_at": now})
                stats["bp_level"] = cur
                changed = True
        if y < 155 and 250 <= x <= 480:
            m_bpx = re.search(r"(\d+)\s*/\s*(\d+)", txt)
            if m_bpx:
                cur = dict(stats.get("bp_level", {}))
                cur.update(
                    {
                        "value": cur.get("value", ""),
                        "exp": m_bpx.group(1),
                        "max": m_bpx.group(2),
                        "updated_at": now,
                    }
                )
                stats["bp_level"] = cur
                changed = True
        if y < 155 and x >= 560:
            m_wbp = re.search(r"(\d+)\s*/\s*(\d+)", txt)
            if m_wbp:
                stats["weekly_bp"] = {
                    "value": m_wbp.group(1),
                    "max": m_wbp.group(2),
                    "updated_at": now,
                }
                changed = True
        if y >= 575 and x <= 340:
            activity_candidates.append(item)

    act_entry = _parse_activity_entry(activity_candidates, now)
    if act_entry is None:
        act_items = ocr_items(tasker, img_array, [140, 580, 220, 120])
        act_entry = _parse_activity_entry(act_items, now)
    if act_entry is not None:
        stats["daily_activity"] = act_entry
        changed = True

    return changed


def extract_stats_from_frame(
    tasker: Tasker | None,
    img_array: Any,
    stats: dict[str, Any],
    now: int | None = None,
) -> bool:
    """Update stats dict in-place from a captured frame; return True if any field changed."""
    if tasker is None or img_array is None:
        return False
    ts = int(time.time()) if now is None else now
    changed = _parse_bridge_stats(tasker, img_array, stats, ts)
    changed = _parse_task_stats(tasker, img_array, stats, ts) or changed
    return changed
