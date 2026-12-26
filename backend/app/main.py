from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    routes_brands,
    routes_conversations,
    routes_dashboard,
    routes_eval,
    routes_health,
    routes_ndr,
    routes_webhooks,
)
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.database import Base, SessionLocal, engine
from app.services.ndr_processor import poll_tms_ndrs, process_due_reminders, ws_manager
from app.services.seed_service import seed_pilot_pack_if_empty

logger = setup_logging()


async def _background_worker(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    while not stop_event.is_set():
        try:
            with SessionLocal() as db:
                if settings.ENABLE_BACKGROUND_POLLING and settings.TMS_API_KEY:
                    await poll_tms_ndrs(db)
                process_due_reminders(db)
        except Exception as exc:
            logger.error("Background worker error: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.POLL_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_pilot_pack_if_empty(db)
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(_background_worker(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass


settings = get_settings()
app = FastAPI(
    title="Dellivery NDR Rescue API",
    version="1.0.0",
    description="AI-Powered Failed Delivery Recovery Platform & Mock TMS Integration",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS if settings.CORS_ORIGINS != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_health.router)
app.include_router(routes_eval.router)
app.include_router(routes_dashboard.router)
app.include_router(routes_ndr.router)
app.include_router(routes_conversations.router)
app.include_router(routes_brands.router)
app.include_router(routes_webhooks.router)


@app.websocket("/ws/updates")
async def websocket_updates(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)


# Serve built frontend SPA when available (prevents white pages on unified deployments)
_dist_dir: Path = settings.FRONTEND_DIST_DIR
_assets_dir = _dist_dir / "assets"
if _assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
async def spa_fallback(full_path: str):
    if full_path.startswith("api/") or full_path.startswith("ws/") or full_path == "health":
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    index_file = _dist_dir / "index.html"
    if index_file.exists():
        candidate = (_dist_dir / full_path).resolve()
        if full_path and candidate.exists() and candidate.is_file() and str(candidate).startswith(str(_dist_dir.resolve())):
            return FileResponse(str(candidate))
        return FileResponse(str(index_file))
    return JSONResponse(
        status_code=200,
        content={
            "service": settings.APP_NAME,
            "status": "backend_running",
            "docs": "/docs",
            "health": "/health",
        },
    )
