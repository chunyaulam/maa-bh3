import asyncio
import json
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from src.config import load_config, save_config
from src.notify import get_notify_strings, send_notifications
from src.runner import MODULE_ORDER
from src.web.runtime import WebRuntime
from src.web.scheduler import enabled_modules_from_config
from src.web.schemas import (
    AppConfigUpdate,
    LanguageRequest,
    RunRequest,
    mask_config_secrets,
    unmask_config_secrets,
)


def create_core_router(rt: WebRuntime, static_dir: Path) -> APIRouter:
    """Create routes for dashboard HTML, status/SSE, task execution, and settings."""
    router = APIRouter()

    @router.get("/")
    def index() -> FileResponse:
        rt.sync_stream_on_connect()
        return FileResponse(static_dir / "index.html")

    @router.get("/api/status")
    def get_status() -> JSONResponse:
        cfg = mask_config_secrets(load_config())
        w, h = rt.runner.get_resolution()
        payload = rt.status_payload()
        payload.update(
            {
                "logs": rt.runner.state.logs[-100:],
                "resolution": {"width": w, "height": h},
                "modules": MODULE_ORDER,
                "config": cfg,
            }
        )
        return JSONResponse(payload)

    @router.get("/api/stream")
    async def sse_stream() -> StreamingResponse:
        q = rt.broker.subscribe()

        async def event_gen():
            try:
                init_data = rt.status_payload()
                yield f"event: status\ndata: {json.dumps(init_data, ensure_ascii=False)}\n\n"
                while True:
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=15.0)
                        yield msg
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                rt.broker.unsubscribe(q)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    @router.post("/api/run")
    def start_run(req: RunRequest) -> JSONResponse:
        if rt.runner.state.running:
            raise HTTPException(status_code=409, detail="Runner is already running")
        mods = req.modules or enabled_modules_from_config(load_config())
        invalid = [m for m in mods if m not in MODULE_ORDER]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Invalid modules: {invalid}")
        threading.Thread(target=rt.runner.run_all, args=(mods,), daemon=True).start()
        return JSONResponse({"started": True, "modules": mods})

    @router.post("/api/stop")
    def stop_run() -> JSONResponse:
        if not rt.runner.state.running:
            return JSONResponse({"stopped": False, "detail": "Not running"})
        rt.runner.stop()
        return JSONResponse({"stopped": True})

    @router.post("/api/sync")
    async def sync_stats() -> JSONResponse:
        if rt.runner.state.running:
            raise HTTPException(status_code=409, detail="Cannot sync while tasks are running")
        try:
            ok = await asyncio.to_thread(rt.runner.sync_stats, True)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JSONResponse({"ok": ok, "stats": rt.runner.state.stats})

    @router.post("/api/config")
    def update_config(payload: AppConfigUpdate) -> JSONResponse:
        if rt.runner.state.running:
            raise HTTPException(status_code=409, detail="Cannot update config while running")
        existing = load_config()
        validated = payload.model_dump()
        merged = unmask_config_secrets(validated, existing)
        save_config(merged)
        rt.runner.reload_config()
        rt.refresh_web_settings(merged)
        dev = merged.get("device", {})
        rt.streamer.update_target(dev.get("adb_path", "adb"), dev.get("address", ""))
        rt.scheduler.apply(merged)
        return JSONResponse({"saved": True, "config": mask_config_secrets(merged)})

    @router.post("/api/notify/test")
    async def test_notification(cfg_override: AppConfigUpdate | None = None) -> JSONResponse:
        existing = load_config()
        if cfg_override is not None:
            cfg = unmask_config_secrets(cfg_override.model_dump(), existing)
        else:
            cfg = existing
        tr = get_notify_strings(cfg)
        results = await asyncio.to_thread(
            send_notifications,
            cfg,
            tr["test_title"],
            tr["test_body"],
            rt.runner.log,
        )
        return JSONResponse({"results": results})

    @router.post("/api/language")
    def update_language(req: LanguageRequest) -> JSONResponse:
        cfg = load_config()
        cfg.setdefault("web", {})["language"] = req.language
        save_config(cfg)
        rt.runner.cfg = cfg
        return JSONResponse({"saved": True, "language": req.language})

    return router
