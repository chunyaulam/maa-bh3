import asyncio
import json
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.config import PROJECT_ROOT, load_config, save_config
from src.notify import get_notify_strings, send_notifications
from src.runner import BH3Runner, MODULE_ORDER
from src.stream import ScrcpyStreamer

STATIC_DIR = PROJECT_ROOT / "static"

# Global runtime state
_subscribers: list[asyncio.Queue[str]] = []
_sub_lock = threading.Lock()
_loop: asyncio.AbstractEventLoop | None = None
_stream_paused: bool = False
_stream_fps: float = 0.0
_video_clients: int = 0
_video_lock = threading.Lock()
_scheduler = BackgroundScheduler()


def _broadcast(event: str, data: Any) -> None:
    payload = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    if _loop is None:
        return
    with _sub_lock:
        for q in list(_subscribers):
            _loop.call_soon_threadsafe(q.put_nowait, payload)


def _on_log(line: str) -> None:
    _broadcast("log", {"line": line})


def _on_status(state: Any) -> None:
    _broadcast(
        "status",
        {
            "running": state.running,
            "current_module": state.current_module,
            "statuses": state.statuses,
            "last_completed": state.last_completed,
            "stats": state.stats,
            "stream_paused": _stream_paused,
            "stream_fps": _stream_fps,
        },
    )


runner = BH3Runner(on_log=_on_log, on_status=_on_status)
_init_dev = load_config()["device"]
streamer = ScrcpyStreamer(adb_path=_init_dev["adb_path"], address=_init_dev["address"])


def _scheduled_run() -> None:
    if runner.state.running:
        runner.log("Scheduled run skipped: already running.")
        return
    cfg = load_config()
    mods = _enabled_modules_from_config(cfg)
    runner.log(f"Starting scheduled run: {mods}")
    threading.Thread(target=runner.run_all, args=(mods,), daemon=True).start()


def _enabled_modules_from_config(cfg: dict[str, Any]) -> list[str]:
    daily = cfg.get("tasks", {}).get("daily", {})
    weekly = cfg.get("tasks", {}).get("weekly", {})
    mods: list[str] = []
    if daily.get("startup", True):
        mods.append("startup")
    if daily.get("sim_battle", True) or weekly.get("weekly_quiz", True) or weekly.get("universal_mirage", True):
        mods.append("lite")
    if daily.get("home_coins", True) or daily.get("home_errands", True) or daily.get("home_expedition", True):
        mods.append("home")
    if daily.get("material_event", True):
        mods.append("material")
    if daily.get("armada_commissions", True) or daily.get("armada_pool", True):
        mods.append("armada")
    if daily.get("claim_rewards", True) or daily.get("claim_mail", True):
        mods.append("claim")
    if daily.get("sync_stats", True):
        mods.append("sync")
    if daily.get("exit_game", True):
        mods.append("exit")
    return mods


def _apply_schedule(cfg: dict[str, Any]) -> None:
    _scheduler.remove_all_jobs()
    sched = cfg.get("schedule", {})
    if sched.get("enabled", False):
        cron_expr = sched.get("cron", "0 6 * * *").strip()
        try:
            trigger = CronTrigger.from_crontab(cron_expr)
            _scheduler.add_job(_scheduled_run, trigger, id="daily_bh3")
            runner.log(f"Scheduler enabled with cron: '{cron_expr}'")
        except Exception as exc:
            runner.log(f"Invalid cron expression '{cron_expr}': {exc}")
    else:
        runner.log("Scheduler disabled.")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _loop, _stream_paused
    _loop = asyncio.get_running_loop()
    cfg = load_config()
    _stream_paused = not cfg.get("web", {}).get("stream_enabled_by_default", True)
    _scheduler.start()
    _apply_schedule(cfg)
    try:
        yield
    finally:
        streamer.stop()
        _scheduler.shutdown(wait=False)


app = FastAPI(title="maa-bh3 Dashboard", lifespan=lifespan)
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class RunRequest(BaseModel):
    modules: list[str] | None = None


class TapRequest(BaseModel):
    x: int
    y: int


class SwipeRequest(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    duration: int = 300


class StreamControlRequest(BaseModel):
    paused: bool | None = None


class KeyRequest(BaseModel):
    key: int


class LanguageRequest(BaseModel):
    language: str


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def get_status() -> JSONResponse:
    cfg = load_config()
    w, h = runner.get_resolution()
    return JSONResponse(
        {
            "running": runner.state.running,
            "current_module": runner.state.current_module,
            "statuses": runner.state.statuses,
            "last_completed": runner.state.last_completed,
            "stats": runner.state.stats,
            "logs": runner.state.logs[-100:],
            "stream_paused": _stream_paused,
            "stream_fps": _stream_fps,
            "resolution": {"width": w, "height": h},
            "modules": MODULE_ORDER,
            "config": cfg,
        }
    )


@app.get("/api/stream")
async def sse_stream() -> StreamingResponse:
    q: asyncio.Queue[str] = asyncio.Queue()
    with _sub_lock:
        _subscribers.append(q)

    async def event_gen():
        try:
            init_data = {
                "running": runner.state.running,
                "current_module": runner.state.current_module,
                "statuses": runner.state.statuses,
                "stream_paused": _stream_paused,
                "stream_fps": _stream_fps,
            }
            yield f"event: status\ndata: {json.dumps(init_data, ensure_ascii=False)}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield msg
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            with _sub_lock:
                if q in _subscribers:
                    _subscribers.remove(q)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/api/video")
async def mjpeg_video() -> StreamingResponse:
    async def frame_gen():
        global _stream_fps, _video_clients
        with _video_lock:
            _video_clients += 1
        timestamps: list[float] = []
        last_emit = 0.0
        last_seq = 0
        use_scrcpy = ScrcpyStreamer.is_available()
        try:
            while True:
                if _stream_paused:
                    _stream_fps = 0.0
                    streamer.stop()
                    await asyncio.sleep(0.3)
                    continue
                jpeg = None
                try:
                    if use_scrcpy:
                        if not streamer._running:
                            await asyncio.to_thread(streamer.start)
                        jpeg, last_seq = await asyncio.to_thread(streamer.get_frame, last_seq, 1.0)
                    else:
                        if runner.state.running:
                            jpeg = runner.get_latest_jpeg()
                        else:
                            jpeg = await asyncio.to_thread(runner.grab_jpeg)
                        await asyncio.sleep(0.3 if runner.state.running else 0.05)

                    if jpeg:
                        now = time.monotonic()
                        timestamps.append(now)
                        timestamps = [t for t in timestamps if now - t <= 2.0]
                        if len(timestamps) >= 2:
                            span = timestamps[-1] - timestamps[0]
                            _stream_fps = round((len(timestamps) - 1) / span, 1) if span > 0 else 0.0
                        if now - last_emit >= 0.8:
                            last_emit = now
                            _broadcast("fps", {"stream_fps": _stream_fps})
                        yield (
                            b"--frame\r\n"
                            b"Content-Type: image/jpeg\r\n"
                            b"Content-Length: " + str(len(jpeg)).encode() + b"\r\n\r\n"
                            + jpeg
                            + b"\r\n"
                        )
                except Exception as exc:
                    runner.log(f"Stream frame error (fallback to ADB): {exc}")
                    streamer.stop()
                    use_scrcpy = False
                    await asyncio.sleep(1.5)
        finally:
            with _video_lock:
                _video_clients = max(0, _video_clients - 1)
                if _video_clients == 0:
                    streamer.stop()
            _stream_fps = 0.0
            _broadcast("fps", {"stream_fps": 0.0})

    return StreamingResponse(
        frame_gen(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/api/stream/toggle")
def toggle_stream(req: StreamControlRequest | None = None) -> JSONResponse:
    global _stream_paused
    if req is not None and req.paused is not None:
        _stream_paused = req.paused
    else:
        _stream_paused = not _stream_paused
    if _stream_paused:
        streamer.stop()
    _on_status(runner.state)
    return JSONResponse({"stream_paused": _stream_paused})


@app.get("/api/screenshot")
def get_screenshot() -> Response:
    jpeg = runner.get_latest_jpeg()
    if not jpeg:
        return Response(status_code=204)
    return Response(content=jpeg, media_type="image/jpeg")


@app.post("/api/tap")
async def remote_tap(req: TapRequest) -> JSONResponse:
    if runner.state.running:
        raise HTTPException(status_code=409, detail="Cannot tap manually while tasks are running")
    ok = await asyncio.to_thread(runner.tap, req.x, req.y)
    await asyncio.sleep(0.4)
    if not _stream_paused:
        await asyncio.to_thread(runner.grab_jpeg)
    return JSONResponse({"ok": ok, "x": req.x, "y": req.y})


@app.post("/api/swipe")
async def remote_swipe(req: SwipeRequest) -> JSONResponse:
    if runner.state.running:
        raise HTTPException(status_code=409, detail="Cannot swipe manually while tasks are running")
    ok = await asyncio.to_thread(runner.swipe, req.x1, req.y1, req.x2, req.y2, req.duration)
    await asyncio.sleep(0.4)
    if not _stream_paused:
        await asyncio.to_thread(runner.grab_jpeg)
    return JSONResponse({"ok": ok})


@app.post("/api/key")
async def remote_key(req: KeyRequest) -> JSONResponse:
    if runner.state.running:
        raise HTTPException(status_code=409, detail="Cannot send keys manually while tasks are running")
    ok = await asyncio.to_thread(runner.press_key, req.key)
    await asyncio.sleep(0.4)
    if not _stream_paused:
        await asyncio.to_thread(runner.grab_jpeg)
    return JSONResponse({"ok": ok, "key": req.key})


@app.post("/api/run")
def start_run(req: RunRequest) -> JSONResponse:
    if runner.state.running:
        raise HTTPException(status_code=409, detail="Runner is already running")
    mods = req.modules or _enabled_modules_from_config(load_config())
    invalid = [m for m in mods if m not in MODULE_ORDER]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid modules: {invalid}")
    threading.Thread(target=runner.run_all, args=(mods,), daemon=True).start()
    return JSONResponse({"started": True, "modules": mods})


@app.post("/api/stop")
def stop_run() -> JSONResponse:
    if not runner.state.running:
        return JSONResponse({"stopped": False, "detail": "Not running"})
    runner.stop()
    return JSONResponse({"stopped": True})


@app.post("/api/sync")
async def sync_stats() -> JSONResponse:
    if runner.state.running:
        raise HTTPException(status_code=409, detail="Cannot sync while tasks are running")
    ok = await asyncio.to_thread(runner.sync_stats, True)
    return JSONResponse({"ok": ok, "stats": runner.state.stats})


@app.post("/api/config")
def update_config(new_cfg: dict[str, Any]) -> JSONResponse:
    if runner.state.running:
        raise HTTPException(status_code=409, detail="Cannot update config while running")
    save_config(new_cfg)
    runner.reload_config()
    dev = new_cfg.get("device", {})
    streamer.update_target(dev.get("adb_path", "adb"), dev.get("address", ""))
    _apply_schedule(new_cfg)
    return JSONResponse({"saved": True, "config": new_cfg})


@app.post("/api/notify/test")
async def test_notification(cfg_override: dict[str, Any] | None = None) -> JSONResponse:
    cfg = cfg_override or load_config()
    tr = get_notify_strings(cfg)
    results = await asyncio.to_thread(
        send_notifications,
        cfg,
        tr["test_title"],
        tr["test_body"],
        runner.log,
    )
    return JSONResponse({"results": results})


@app.post("/api/language")
def update_language(req: LanguageRequest) -> JSONResponse:
    if req.language not in ("zh-TW", "zh-CN", "en"):
        raise HTTPException(status_code=400, detail="Unsupported language")
    cfg = load_config()
    cfg.setdefault("web", {})["language"] = req.language
    save_config(cfg)
    runner.cfg = cfg
    return JSONResponse({"saved": True, "language": req.language})


def main() -> None:
    import uvicorn

    cfg = load_config()
    web = cfg.get("web", {})
    uvicorn.run(
        "src.web:app",
        host=web.get("host", "127.0.0.1"),
        port=int(web.get("port", 18333)),
        reload=False,
    )


if __name__ == "__main__":
    main()
