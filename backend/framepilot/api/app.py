"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from framepilot.api.security import SessionStore, require_http, require_ws
from framepilot.core.coordinator import Coordinator
from framepilot.core.ui_layout import load_ui_layout, save_ui_layout
from framepilot.credentials import CredentialError, remove_key, status as key_status, store_key
from framepilot.desktop.fake import FakeDesktop
from framepilot.provider.adapter import OpenAIAdapter
from framepilot.provider.fake import FakeProvider
from framepilot.storage.frames import read_frame_bytes
from framepilot.storage.runs import clear_all_runs, get_run, list_runs

FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def create_app(
    *,
    nonce: str | None = None,
    coordinator: Coordinator | None = None,
    use_fake: bool | None = None,
) -> FastAPI:
    fake = use_fake if use_fake is not None else os.environ.get("FRAMEPILOT_FAKE") == "1"
    if coordinator is None:
        if fake:
            coordinator = Coordinator(desktop=FakeDesktop(), provider=FakeProvider(), use_fake=True)
        else:
            from framepilot.desktop.adapter import WorkerDesktop

            desktop = WorkerDesktop()
            desktop.start()
            coordinator = Coordinator(desktop=desktop, provider=OpenAIAdapter(), use_fake=False)

    store = SessionStore()
    app = FastAPI(title="Framepilot", docs_url=None, redoc_url=None)
    app.state.coordinator = coordinator
    app.state.session = store
    app.state.nonce = nonce or os.environ.get("FRAMEPILOT_NONCE", "")

    if hasattr(coordinator.desktop, "console_marker"):
        coordinator.desktop.console_marker = store.console_marker

    @app.on_event("startup")
    async def bind_hotkeys() -> None:
        loop = asyncio.get_running_loop()

        def on_hotkey(action: str) -> None:
            asyncio.run_coroutine_threadsafe(coordinator.handle_hotkey(action), loop)

        setter = getattr(coordinator.desktop, "set_hotkey_handler", None)
        if setter:
            setter(on_hotkey)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.url.path not in {"/api/health", "/api/session"}:
            mutation = request.method not in {"GET", "HEAD", "OPTIONS"}
            try:
                require_http(request, store, mutation=mutation)
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        elif request.url.path.startswith("/api/") and request.url.path != "/api/health":
            try:
                require_http(request, store, mutation=False)
            except HTTPException as exc:
                if request.url.path != "/api/session":
                    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    async def health():
        return {"ok": True, "nonce": app.state.nonce, "name": "framepilot"}

    @app.get("/api/session")
    async def session(request: Request):
        response = JSONResponse(
            {
                "csrf": store.csrf,
                "console_marker": store.console_marker,
                "state": coordinator.snapshot(),
                "ui_layout": load_ui_layout(),
            }
        )
        store.attach(response)
        return response

    @app.get("/api/state")
    async def state():
        return coordinator.snapshot()

    @app.get("/api/ui-layout")
    async def ui_layout_get():
        return load_ui_layout()

    @app.put("/api/ui-layout")
    async def ui_layout_put(payload: dict):
        try:
            return save_ui_layout(payload)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/commands")
    async def commands(payload: dict):
        try:
            snapshot = await coordinator.command(
                payload.get("id") or "",
                payload.get("revision"),
                payload.get("name") or "",
                payload.get("payload") or {},
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return snapshot

    @app.get("/api/displays")
    async def displays():
        return {"displays": coordinator.snapshot()["displays"]}

    @app.get("/api/runs")
    async def runs():
        return {"runs": list_runs()}

    @app.get("/api/runs/{run_id}")
    async def run_detail(run_id: str):
        run = get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        return run

    @app.post("/api/preview")
    async def preview():
        try:
            png = await coordinator.preview()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return Response(content=png, media_type="image/png")

    @app.get("/api/frames/{frame_id}")
    async def frame_image(frame_id: str, thumb: int = 0):
        for frame in coordinator.runtime.frames:
            if frame["id"] == frame_id:
                path = frame["abs_thumb"] if thumb else frame["abs_path"]
                try:
                    data = read_frame_bytes(path)
                except FileNotFoundError:
                    raise HTTPException(status_code=404, detail="Frame unavailable")
                return Response(content=data, media_type="image/png")
        raise HTTPException(status_code=404, detail="Frame not found")

    @app.get("/api/spend")
    async def spend():
        return coordinator.spend_breakdown()

    @app.get("/api/credentials")
    async def credentials_status():
        key = key_status()
        return {"configured": key.configured, "source": key.source, "environment_still_applies": key.environment_still_applies}

    @app.post("/api/credentials")
    async def credentials_store(payload: dict):
        try:
            result = store_key(str(payload.get("key") or ""))
        except CredentialError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if hasattr(coordinator.provider, "reset_client"):
            coordinator.provider.reset_client()
        return {"configured": result.configured, "source": result.source}

    @app.delete("/api/credentials")
    async def credentials_remove():
        try:
            result = remove_key()
        except CredentialError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if hasattr(coordinator.provider, "reset_client"):
            coordinator.provider.reset_client()
        return {
            "configured": result.configured,
            "source": result.source,
            "environment_still_applies": result.environment_still_applies,
        }

    @app.post("/api/history/clear")
    async def history_clear(payload: dict):
        if not payload.get("confirmed"):
            raise HTTPException(status_code=400, detail="Clear All Runs requires confirmation")
        if coordinator.runtime.state not in {"idle", "stopped"}:
            raise HTTPException(status_code=400, detail="Stop the active run before clearing history")
        return clear_all_runs()

    @app.websocket("/api/events")
    async def events(websocket: WebSocket):
        await require_ws(websocket, store)
        await websocket.accept()
        queue = coordinator.subscribe()
        try:
            await websocket.send_json({"kind": "snapshot", "state": coordinator.snapshot(), "sequence": 0})
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            coordinator.unsubscribe(queue)
            if coordinator.runtime.controller_id:
                try:
                    await coordinator.command(f"disconnect-{id(websocket)}", None, "controller_lost", {})
                except Exception:
                    pass
        finally:
            coordinator.unsubscribe(queue)

    if FRONTEND_DIST.exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{full_path:path}")
        async def spa(full_path: str):
            index = FRONTEND_DIST / "index.html"
            if full_path and (FRONTEND_DIST / full_path).is_file():
                return FileResponse(FRONTEND_DIST / full_path)
            if full_path and Path(full_path).suffix:
                raise HTTPException(status_code=404, detail="Not found")
            return FileResponse(index)

    return app
