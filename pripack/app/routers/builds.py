# File: pripack/app/routers/builds.py
# Version: v1.6.2
"""Packaging endpoints: build zip from branch and serve artifacts."""
from __future__ import annotations
import os
import time
import uuid
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from ..schemas import BuildFromBranchRequest, BuildFromBranchResponse
from ..packager import create_zip_from_branch

router = APIRouter()

ARTIFACTS_DIR = Path(os.environ.get("PRIPACK_ARTIFACTS", "artifacts")).resolve()
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/branch", response_model=BuildFromBranchResponse)
def build_from_branch(req: BuildFromBranchRequest) -> BuildFromBranchResponse:
    """Create a temporary worktree for the branch, zip tracked files, and return a download URL."""
    pack_id = uuid.uuid4().hex[:12]
    ts = int(time.time())
    try:
        zip_path = create_zip_from_branch(
            repo_git_path=Path(req.repo_git_path).resolve(),
            branch=req.branch,
            artifacts_dir=ARTIFACTS_DIR,
            pack_id=pack_id,
            timestamp=ts,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except RuntimeError as re:
        raise HTTPException(status_code=500, detail=str(re))
    url = f"/api/builds/download/{pack_id}"
    return BuildFromBranchResponse(
        pack_id=pack_id,
        filename=zip_path.name,
        url=url,
        size_bytes=zip_path.stat().st_size,
    )


@router.get("/download/{pack_id}")
def download_pack(pack_id: str) -> FileResponse:
    """Serve the zip file by pack_id."""
    matches = list(ARTIFACTS_DIR.glob(f"{pack_id}*.zip"))
    if not matches:
        raise HTTPException(status_code=404, detail="Pack not found.")
    return FileResponse(
        path=str(matches[0]),
        media_type="application/zip",
        filename=matches[0].name,
    )
