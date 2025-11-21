# File: pripack/app/schemas/git.py
# Version: v1.9.0
"""Pydantic schemas for Git graph, commits and downloads.

New in v1.9.0
- GitCommitSummary: list view of commits per branch
- GitCommitDetail: full details for a single commit (subject/body/author/time)
- Adds fields to support commit selection UI and ZIP download with manifest.
"""
from __future__ import annotations
from typing import List, Optional, Dict
from pydantic import BaseModel, Field


class GitLoadRequest(BaseModel):
    """Request body for /api/git/load."""
    repo_git_path: str = Field(..., description="Absolute path to the `.git` directory.")
    max_commits: int = Field(800, ge=50, le=10000, description="Upper bound of commits to load")


class GitBranch(BaseModel):
    """A local branch and its current HEAD commit."""
    name: str
    head: str
    head_author: str
    head_ts: int
    head_message: str


class GitGraphNode(BaseModel):
    """A commit node displayed in the graph."""
    id: str = Field(..., description="Commit SHA (full)")
    ts: int = Field(..., description="Unix timestamp of commit (author date)")
    author: str
    message: str
    parents: List[str] = Field(default_factory=list, description="Parent commit SHAs (0..n)")
    row: int = Field(..., description="Row index from newest (0) downward")
    lane: int = Field(..., description="Visual lane index (0..n from left to right)")
    branch_badges: List[str] = Field(default_factory=list, description="Branch names pointing to this commit")


class GitGraphEdge(BaseModel):
    """A directed edge from child -> parent commit."""
    src: str = Field(..., description="Child commit SHA")
    dst: str = Field(..., description="Parent commit SHA")
    lane_hint: Optional[int] = Field(None, description="Optional lane to color like the source lane")


class GitLoadResponse(BaseModel):
    """Response for /api/git/load including branch list and a layouted DAG."""
    repo_root: str
    default_branch: str
    branches: List[GitBranch]
    nodes: List[GitGraphNode]
    edges: List[GitGraphEdge]


# ---------- Commit lists & details ----------

class GitCommitSummary(BaseModel):
    """Compact commit info for dropdowns/lists."""
    id: str
    ts: int
    author: str
    subject: str
    parents: List[str] = []


class GitCommitDetail(BaseModel):
    """Full commit details for info panel and manifest."""
    id: str
    ts: int
    author_name: str
    author_email: Optional[str] = None
    subject: str
    body: str = ""
    parents: List[str] = []
    branches: List[str] = []
    iso_datetime: str
