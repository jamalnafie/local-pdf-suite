"""PageForge backend entrypoint. Run: uvicorn app.main:app --port 8000 --host 127.0.0.1"""
from __future__ import annotations
import threading, time
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .utils.storage import ensure_dirs, cleanup_older_than
from .utils import progress as prog
from .api.tools import router

app = FastAPI(
    title="PageForge — Local PDF Suite engine",
    description="All document processing happens on this machine. "
                "No cloud storage, no telemetry, no external calls.",
    version="1.0.0",
)

# Front (127.0.0.1:5173) and same-origin tooling.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173",
                   "http://127.0.0.1:*", "http://localhost:*"],
    allow_origin_regex=r"http://(127\.0\.0\.1|localhost)(:\d+)?",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


def _maintenance():
    ensure_dirs()
    while True:
        time.sleep(900)
        cleanup_older_than(3600 * 12)   # 12h TTL on sessions/outputs
        prog.gc()


threading.Thread(target=_maintenance, daemon=True, name="maintenance").start()


# Serve the built frontend (frontend/dist) from the backend when present,
# so `start.ps1` alone gives a full app at http://127.0.0.1:8000.
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (_DIST / "index.html").exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="ui")
else:
    @app.get("/")
    def root():
        return {"app": "PageForge local PDF engine", "docs": "/docs",
                "ui": "frontend not built yet (cd frontend && npm run build)",
                "processing": "100% local — your files never leave this machine"}
