# File: pripack/app/routers/fs.py
# Version: v1.7.0
"""
Local filesystem helpers (safe, read‑only).

Endpoints
- GET /api/fs/roots
- GET /api/fs/list?path=<abs_path>

Notes
- Read‑only listing; no file contents are sent.
- Hidden items (.*) are included; filter in UI as desired.
- Designed for local tooling on the user's machine (no remote access).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import List

from fastapi import APIRouter, HTTPException, Query

router = APIRouter()


def _safe_abs(p: str) -> Path:
    try:
        return Path(p).expanduser().resolve()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid path: {p!r}") from e


@router.get("/roots")
def roots() -> dict:
    """Return useful starting points to browse from."""
    home = Path.home()
    cwd = Path.cwd()
    candidates: List[Path] = []

    # Add home and cwd
    candidates.extend([home, cwd])

    # macOS common dev folders if they exist
    for d in ["Development", "Projects", "Documents"]:
        q = home / d
        if q.exists():
            candidates.append(q)

    # De‑dupe while preserving order
    seen = set()
    roots = []
    for p in candidates:
        rp = str(p)
        if rp in seen:
            continue
        seen.add(rp)
        roots.append(rp)

    return {"roots": roots}


@router.get("/list")
def list_dir(path: str = Query(..., description="Absolute path to start from")) -> dict:
    """List immediate children of a directory and mark whether they contain a .git."""
    base = _safe_abs(path)
    if not base.exists():
        raise HTTPException(status_code=404, detail=f"Path not found: {base}")
    if not base.is_dir():
        raise HTTPException(status_code=400, detail="Path is not a directory")

    items = []
    try:
        for entry in sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            try:
                is_dir = entry.is_dir()
                has_git = False
                if is_dir:
                    dotgit = entry / ".git"
                    has_git = dotgit.exists()
                items.append(
                    {
                        "name": entry.name,
                        "path": str(entry),
                        "is_dir": is_dir,
                        "has_git": has_git,
                    }
                )
            except PermissionError:
                # skip
                continue
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")

    # Also indicate if current folder itself has a .git
    current_git = (base / ".git").exists()

    return {"path": str(base), "has_git": current_git, "items": items}
