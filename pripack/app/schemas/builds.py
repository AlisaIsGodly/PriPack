# File: pripack/app/schemas/builds.py
# Version: v1.6.2
from __future__ import annotations
from pydantic import BaseModel


class BuildFromBranchRequest(BaseModel):
    """Request to build a ZIP from a branch tip."""
    repo_git_path: str
    branch: str


class BuildFromBranchResponse(BaseModel):
    """Response with artifact details and a download URL."""
    pack_id: str
    filename: str
    url: str
    size_bytes: int
