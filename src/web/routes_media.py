import asyncio
import time
from typing import Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from src.stream import ScrcpyStreamer
from src.web.runtime import WebRuntime
from src.web.schemas import (
    KeyRequest,
    StreamControlRequest,
    StreamModeRequest,
    SwipeRequest,
    TapRequest,
)


async def _exec_remote_input(rt: WebRuntime, action: Callable[[], bool]) -> bool:
    """Execute a blocking device input action when idle and refresh preview frame if streaming."""
    if rt.runner.state.running:
        raise HTTPException(status_code=409, detail="Cannot control manually while tasks are running")
    ok = await asyncio.to_thread(action)
    await asyncio.sleep(0.4)
    if not rt.stream_paused:
        await asyncio.to_thread(rt.runner.grab_jpeg)
    return ok


def create_media_router(rt: WebRuntime) -> APIRouter:
    """Create routes for live video streaming, screenshots, and remote input control."""
    router = APIRouter()

    @router.get("/api/video")
    async def mjpeg_video(request: Request) -> StreamingResponse:
        async def frame_gen():
            rt.enter_video_client()
            timestamps: list[float] = []
            last_emit = 0.0
            last_seq = 0
            use_scrcpy = ScrcpyStreamer.is_available()
            try:
                while True:
                    if await request.is_disconnected():
                        break
                    if rt.stream_paused:
                        rt.stream_fps = 0.0
                        rt.streamer.stop()
                        await asyncio.sleep(0.3)
                        continue
                    jpeg = None
                    try:
                        if use_scrcpy:
                            if not rt.streamer.is_running:
                                await asyncio.to_thread(rt.streamer.start)
                            jpeg, last_seq = await asyncio.to_thread(
                                rt.streamer.get_frame, last_seq, 1.0
                            )
                        else:
                            if rt.runner.state.running:
                                jpeg = rt.runner.get_latest_jpeg()
                            else:
                                jpeg = await asyncio.to_thread(rt.runner.grab_jpeg)
                            await asyncio.sleep(0.3 if rt.runner.state.running else 0.05)

                        if await request.is_disconnected():
                            break
                        if jpeg:
                            now = time.monotonic()
                            timestamps.append(now)
                            timestamps = [t for t in timestamps if now - t <= 2.0]
                            if len(timestamps) >= 2:
                                span = timestamps[-1] - timestamps[0]
                                rt.stream_fps = (
                                    round((len(timestamps) - 1) / span, 1) if span > 0 else 0.0
                                )
                            if now - last_emit >= 0.8:
                                last_emit = now
                                rt.set_fps(rt.stream_fps, broadcast=True)
                            yield (
                                b"--frame\r\n"
                                b"Content-Type: image/jpeg\r\n"
                                b"Content-Length: "
                                + str(len(jpeg)).encode()
                                + b"\r\n\r\n"
                                + jpeg
                                + b"\r\n"
                            )
                    except Exception as exc:
                        rt.runner.log(f"Stream frame error (fallback to ADB): {exc}")
                        rt.streamer.stop()
                        use_scrcpy = False
                        await asyncio.sleep(1.5)
            finally:
                rt.leave_video_client()

        return StreamingResponse(
            frame_gen(),
            media_type="multipart/x-mixed-replace; boundary=frame",
        )

    @router.post("/api/stream/mode")
    def set_stream_mode(req: StreamModeRequest) -> JSONResponse:
        mode, paused = rt.set_stream_mode(req.mode, persist=True)
        return JSONResponse({"stream_mode": mode, "stream_paused": paused})

    @router.post("/api/stream/toggle")
    def toggle_stream(req: StreamControlRequest | None = None) -> JSONResponse:
        paused = rt.set_stream_paused(req.paused if req is not None else None)
        return JSONResponse({"stream_mode": rt.stream_mode, "stream_paused": paused})

    @router.get("/api/screenshot")
    def get_screenshot() -> Response:
        jpeg = rt.runner.get_latest_jpeg()
        if not jpeg:
            return Response(status_code=204)
        return Response(content=jpeg, media_type="image/jpeg")

    @router.post("/api/tap")
    async def remote_tap(req: TapRequest) -> JSONResponse:
        ok = await _exec_remote_input(rt, lambda: rt.runner.tap(req.x, req.y))
        return JSONResponse({"ok": ok, "x": req.x, "y": req.y})

    @router.post("/api/swipe")
    async def remote_swipe(req: SwipeRequest) -> JSONResponse:
        ok = await _exec_remote_input(
            rt, lambda: rt.runner.swipe(req.x1, req.y1, req.x2, req.y2, req.duration)
        )
        return JSONResponse({"ok": ok})

    @router.post("/api/key")
    async def remote_key(req: KeyRequest) -> JSONResponse:
        ok = await _exec_remote_input(rt, lambda: rt.runner.press_key(req.key))
        return JSONResponse({"ok": ok, "key": req.key})

    return router
