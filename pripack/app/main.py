# File: pripack/app/main.py
# Version: v1.7.4
"""FastAPI app assembly for PriPack (static UI + Git graph APIs).

v1.7.4
- Adds DEV no-cache middleware (guarded by env DEV_NOCACHE) to avoid stale
  app.js/app.css during development.
- Keeps FS browser + Git routers mounted.
"""
from __future__ import annotations

import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response

from .routers import git, fs

app = FastAPI(title="PriPack", version="1.7.4")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(git.router, prefix="/api/git", tags=["git"])
app.include_router(fs.router, prefix="/api/fs", tags=["fs"])

# Static files
_static_dir = Path(__file__).resolve().parent / "static"
app.mount("/", StaticFiles(directory=str(_static_dir), html=True), name="static")


# --- DEV no-cache middleware (prevents stale JS/CSS) ---
DEV_NOCACHE = os.getenv("DEV_NOCACHE", "1")  # default ON for `make dev`

if DEV_NOCACHE and DEV_NOCACHE != "0":
    @app.middleware("http")
    async def _no_cache_middleware(request: Request, call_next):
        resp: Response = await call_next(request)
        p = request.url.path.lower()
        if request.method == "GET" and (
            p.endswith(".js")
            or p.endswith(".css")
            or p.endswith(".html")
            or p.endswith(".svg")
            or p in {"/", "/index.html"}
        ):
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
        return resp


@app.get("/api/health")
def health() -> dict:
    """Healthcheck for readiness probes."""
    return {"status": "ok", "version": app.version}
