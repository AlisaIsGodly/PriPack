# File: pripack/app/routers/git.py
# Version: v1.12.1
"""Git operations: graph, commit lists/details, diff, and ZIP download.

v1.12.1
- Robust parsing using control-char separators (%x1f field, %x1e record).
  This removes the accidental '|||' that appeared in subjects/messages.
- No functional API changes.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import subprocess

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse, FileResponse
from starlette.background import BackgroundTask

from ..schemas.git import (
    GitLoadRequest,
    GitLoadResponse,
    GitBranch,
    GitGraphNode,
    GitGraphEdge,
    GitCommitSummary,
    GitCommitDetail,
)

router = APIRouter()


# --------------------------- helpers ---------------------------

def _run_git(repo_root: Path, args: List[str]) -> str:
    try:
        out = subprocess.check_output(["git", *args], cwd=str(repo_root))
        return out.decode("utf-8", errors="replace").strip()
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=400, detail=f"git {' '.join(args)} failed: {e}")


def _ensure_git_dir(repo_git_path: Path) -> Path:
    if not repo_git_path.exists():
        raise HTTPException(status_code=404, detail=f"Path not found: {repo_git_path}")
    if repo_git_path.is_file():
        data = repo_git_path.read_text(encoding="utf-8", errors="ignore")
        for line in data.splitlines():
            if line.startswith("gitdir:"):
                gitdir = (repo_git_path.parent / line.split(":", 1)[1].strip()).resolve()
                if not gitdir.exists():
                    raise HTTPException(status_code=400, detail="Invalid .git file pointer")
                repo_git_path = gitdir
                break
    if not (repo_git_path / "config").exists():
        raise HTTPException(status_code=400, detail="Invalid .git directory (missing config).")
    repo_root = repo_git_path.parent
    _ = _run_git(repo_root, ["rev-parse", "--show-toplevel"])
    return repo_root


def _short_sha(sha: str) -> str:
    return sha[:10]


# --------------------------- lane layout ---------------------------

def assign_lanes(order: List[str], parents: Dict[str, List[str]]) -> Dict[str, int]:
    from typing import Optional as _Optional
    lanes: List[_Optional[str]] = []
    sha_to_lane: Dict[str, int] = {}

    for sha in order:
        lane_idx = None
        for i, tip in enumerate(lanes):
            if tip == sha:
                lane_idx = i
                break
        if lane_idx is None:
            try:
                lane_idx = lanes.index(None)
                lanes[lane_idx] = sha
            except ValueError:
                lane_idx = len(lanes)
                lanes.append(sha)
        else:
            lanes[lane_idx] = sha

        sha_to_lane[sha] = lane_idx

        p = parents.get(sha, [])
        if p:
            lanes[lane_idx] = p[0]
            for extra in p[1:]:
                try:
                    idx = lanes.index(None)
                    lanes[idx] = extra
                except ValueError:
                    lanes.append(extra)
        else:
            lanes[lane_idx] = None

    return sha_to_lane


# --------------------------- git parsing ---------------------------

FIELD_SEP = "\x1f"  # unit separator
REC_SEP = "\x1e"    # record separator


def _parse_log_records(raw: str) -> List[List[str]]:
    """Split git pretty-format output using control separators."""
    records = []
    for rec in raw.split(REC_SEP):
        rec = rec.strip()
        if not rec:
            continue
        fields = rec.split(FIELD_SEP)
        records.append(fields)
    return records


def topo_order(repo_root: Path, max_commits: int) -> Tuple[List[str], Dict[str, List[str]], Dict[str, Dict[str, str]]]:
    """Return (ordered SHAs, parents map, meta map). Newest first."""
    fmt = f"%H{FIELD_SEP}%P{FIELD_SEP}%at{FIELD_SEP}%an{FIELD_SEP}%s{REC_SEP}"
    raw = _run_git(repo_root, ["log", f"--max-count={max_commits}", f"--pretty=format:{fmt}", "--all", "--date-order"])
    order: List[str] = []
    parents: Dict[str, List[str]] = {}
    meta: Dict[str, Dict[str, str]] = {}
    for fields in _parse_log_records(raw):
        if len(fields) < 5:
            # Defensive: skip malformed record
            continue
        sha, parents_str, ts, author, subject = fields[:5]
        parent_list = [p for p in parents_str.split() if p]
        order.append(sha)
        parents[sha] = parent_list
        meta[sha] = {"ts": ts, "author": author, "subject": subject}
    return order, parents, meta


def local_branches(repo_root: Path) -> Tuple[str, List[GitBranch], Dict[str, List[str]]]:
    try:
        default_branch = _run_git(repo_root, ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"]).split("/", 1)[1]
    except Exception:
        try:
            default_branch = _run_git(repo_root, ["symbolic-ref", "--short", "HEAD"])
        except Exception:
            default_branch = "main"

    fmt = "%(refname:short)|%(objectname)|%(committerdate:unix)|%(authorname)|%(subject)"
    refs_raw = _run_git(repo_root, ["for-each-ref", f"--format={fmt}", "refs/heads"])
    branches: List[GitBranch] = []
    branch_to_sha: Dict[str, str] = {}
    for line in refs_raw.splitlines():
        name, obj, ts, author, subject = (line + "||||").split("|", 4)[:5]
        branches.append(GitBranch(name=name, head=obj, head_author=author, head_ts=int(ts), head_message=subject))
        branch_to_sha[name] = obj

    sha_to_branches: Dict[str, List[str]] = {}
    for b, sha in branch_to_sha.items():
        sha_to_branches.setdefault(sha, []).append(b)

    return default_branch, branches, sha_to_branches


# --------------------------- routes ---------------------------

@router.post("/load", response_model=GitLoadResponse)
def load_repo(req: GitLoadRequest) -> GitLoadResponse:
    repo_root = _ensure_git_dir(Path(req.repo_git_path).resolve())

    default_branch, branches, sha_to_branch_names = local_branches(repo_root)
    order, parents, meta = topo_order(repo_root, req.max_commits)
    lane_map = assign_lanes(order, parents)

    nodes: List[GitGraphNode] = []
    edges: List[GitGraphEdge] = []

    for row, sha in enumerate(order):
        node = GitGraphNode(
            id=sha,
            ts=int(meta[sha]["ts"]),
            author=meta[sha]["author"],
            message=meta[sha]["subject"],
            parents=parents.get(sha, []),
            row=row,
            lane=lane_map.get(sha, 0),
            branch_badges=sha_to_branch_names.get(sha, []),
        )
        nodes.append(node)
        for p in parents.get(sha, []):
            edges.append(GitGraphEdge(src=sha, dst=p, lane_hint=lane_map.get(sha)))

    return GitLoadResponse(
        repo_root=str(repo_root),
        default_branch=default_branch,
        branches=branches,
        nodes=nodes,
        edges=edges,
    )


@router.get("/commits", response_model=List[GitCommitSummary])
def list_commits(
    repo_git_path: str = Query(...),
    branch: str = Query(..., description="Branch ref, e.g. 'main'"),
    max_commits: int = Query(200, ge=1, le=2000),
) -> List[GitCommitSummary]:
    repo_root = _ensure_git_dir(Path(repo_git_path).resolve())
    fmt = f"%H{FIELD_SEP}%P{FIELD_SEP}%at{FIELD_SEP}%an{FIELD_SEP}%s{REC_SEP}"
    raw = _run_git(repo_root, ["log", f"--max-count={max_commits}", f"--pretty=format:{fmt}", branch])
    out: List[GitCommitSummary] = []
    for fields in _parse_log_records(raw):
        if len(fields) < 5:
            continue
        sha, parents_str, ts, author, subject = fields[:5]
        parent_list = [p for p in parents_str.split() if p]
        out.append(GitCommitSummary(id=sha, ts=int(ts), author=author, subject=subject, parents=parent_list))
    return out


@router.get("/commit", response_model=GitCommitDetail)
def commit_detail(
    repo_git_path: str = Query(...),
    sha: str = Query(...),
) -> GitCommitDetail:
    repo_root = _ensure_git_dir(Path(repo_git_path).resolve())
    header_fmt = f"%H{FIELD_SEP}%P{FIELD_SEP}%at{FIELD_SEP}%an{FIELD_SEP}%ae{FIELD_SEP}%s"
    raw = _run_git(repo_root, ["show", "-s", f"--pretty=format:{header_fmt}%n%b", sha])
    header, *body_lines = raw.split("\n")
    parts = header.split(FIELD_SEP)
    if len(parts) < 6:
        raise HTTPException(status_code=500, detail="Unexpected commit header format")
    commit_sha, parents_str, ts, author_name, author_email, subject = parts[:6]
    body = "\n".join(body_lines).rstrip()

    _, _, sha_to_branches = local_branches(repo_root)
    branches = sha_to_branches.get(commit_sha, [])

    iso = datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()

    return GitCommitDetail(
        id=commit_sha,
        ts=int(ts),
        author_name=author_name,
        author_email=author_email,
        subject=subject,
        body=body,
        parents=[p for p in parents_str.split() if p],
        branches=branches,
        iso_datetime=iso,
    )


@router.get("/download")
def download_zip(
    repo_git_path: str = Query(...),
    sha: str = Query(...),
    branch: Optional[str] = Query(None),
    prefix: str = Query(""),
) -> FileResponse:
    repo_root = _ensure_git_dir(Path(repo_git_path).resolve())
    det = commit_detail(repo_git_path=str(repo_git_path), sha=sha)

    raw_files = _run_git(repo_root, ["ls-tree", "-r", "--name-only", sha]).splitlines()
    files = sorted([f for f in raw_files if f.strip() != ""])
    folders, tree = _build_folder_lists_from_files(files)

    tmpdir = Path(tempfile.mkdtemp())
    zip_path = tmpdir / f"{_short_sha(sha)}.zip"
    args = ["archive", "-o", str(zip_path)]
    if prefix:
        args.extend(["--prefix", prefix])
    args.append(sha)
    _run_git(repo_root, args)

    import zipfile
    manifest = {
        "repo_root": str(repo_root),
        "repo_name": Path(repo_root).name,
        "sha": det.id,
        "short_sha": _short_sha(det.id),
        "subject": det.subject,
        "author_name": det.author_name,
        "author_email": det.author_email,
        "timestamp": det.ts,
        "iso_datetime": det.iso_datetime,
        "parents": det.parents,
        "branches": det.branches,
        "branch_context": branch,
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "prefix": prefix,
        "total_files": len(files),
        "files": files,
        "folders": folders,
        "tree": tree,
    }
    with zipfile.ZipFile(str(zip_path), mode="a", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    def _cleanup():
        try:
            os.remove(zip_path)
            os.rmdir(tmpdir)
        except Exception:
            pass

    return FileResponse(
        path=str(zip_path),
        media_type="application/zip",
        filename=f"{Path(repo_root).name}_{_short_sha(sha)}.zip",
        background=BackgroundTask(_cleanup),
    )


@router.get("/diff", response_class=PlainTextResponse)
def diff_text(
    repo_git_path: str = Query(...),
    a: str = Query(...),
    b: str = Query(...),
    path: Optional[str] = Query(None),
) -> str:
    repo_root = _ensure_git_dir(Path(repo_git_path).resolve())
    base_args = ["diff", "--find-renames", "--find-copies", "--break-rewrites", "-U3", a, b]
    if path:
        base_args.extend(["--", path])
    diff = _run_git(repo_root, base_args)
    return diff


# ---------- helpers for manifest ----------
def _build_folder_lists_from_files(files: List[str]) -> Tuple[List[str], Dict]:
    folders_set = set([""])
    for f in files:
        parts = f.split("/")
        for i in range(1, len(parts)):
            folders_set.add("/".join(parts[:i]))
    folders = sorted(folders_set)

    root = {"name": "", "type": "dir", "children": {}}
    for f in files:
        parts = f.split("/")
        node = root
        for i, part in enumerate(parts):
            is_last = i == len(parts) - 1
            node.setdefault("children", {})
            if is_last:
                node["children"][part] = {"name": part, "type": "file"}
            else:
                node = node["children"].setdefault(part, {"name": part, "type": "dir", "children": {}})

    def _to_list(n: Dict) -> Dict:
        if n.get("type") == "file":
            return {"name": n["name"], "type": "file"}
        children_list = []
        for child in sorted(n.get("children", {}).values(), key=lambda x: (x["type"] != "dir", x["name"].lower())):
            children_list.append(_to_list(child))
        return {"name": n["name"], "type": "dir", "children": children_list}

    return folders, _to_list(root)
