# File: pripack/app/packager/core.py
# Version: v1.6.2
"""Archive builder: creates a ZIP from a branch tip using a temporary Git worktree.

Key behaviors:
- Validates a real `.git` directory (no bare repo path mixups).
- Creates a detached worktree for the target branch (no dirty state).
- Zips only tracked files and writes a `manifest.json` with repo metadata.
- Cleans up the worktree even if exceptions occur.

This file powers the /api/builds/branch endpoint.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Tuple


@dataclass
class PackStats:
    """Stats for the packaged archive."""
    files: int
    size: int


def _run_git(repo_root: Path, args: List[str]) -> str:
    """Run git and return stdout as text; raises CalledProcessError on failure."""
    cmd = ["git", "-C", str(repo_root), *args]
    out = subprocess.check_output(cmd, stderr=subprocess.STDOUT)
    return out.decode().strip()


def _ls_tracked(repo_root: Path) -> List[str]:
    """List tracked files for the given repo root (worktree)."""
    out = _run_git(repo_root, ["ls-files"])
    return list(filter(None, out.splitlines()))


def _zip_files(base_dir: Path, rel_files: Iterable[str], out_zip: Path, manifest: dict) -> PackStats:
    """Zip relative files from base_dir into out_zip and write manifest.json."""
    files = 0
    total = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in rel_files:
            p = base_dir / rel
            if not p.exists() or not p.is_file():
                continue
            zf.write(p, arcname=rel)
            files += 1
            total += p.stat().st_size
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return PackStats(files=files, size=total)


def _ensure_git_dir(repo_git_path: Path) -> Tuple[Path, Path]:
    """Validate the .git path and return (repo_root, .git)."""
    if not repo_git_path.exists() or not repo_git_path.is_dir() or repo_git_path.name != ".git":
        raise ValueError("Please provide a valid path to a `.git` directory.")
    repo_root = repo_git_path.parent
    _ = _run_git(repo_root, ["rev-parse", "--show-toplevel"])
    return repo_root, repo_git_path


def create_zip_from_branch(
    *, repo_git_path: Path, branch: str, artifacts_dir: Path, pack_id: str, timestamp: int
) -> Path:
    """Create a ZIP from the branch tip using a temporary worktree and include a manifest."""
    repo_root, _ = _ensure_git_dir(repo_git_path)
    try:
        _run_git(repo_root, ["rev-parse", "--verify", f"refs/heads/{branch}"])
    except Exception as e:
        raise ValueError(f"Branch not found: {branch}") from e

    tmp_base = Path(tempfile.mkdtemp(prefix="pripack_wt_"))
    worktree_path = tmp_base / "wt"
    try:
        _run_git(repo_root, ["worktree", "add", "--detach", str(worktree_path), branch])

        # HEAD metadata at the worktree
        head_meta = _run_git(worktree_path, ["log", "-1", "--pretty=format:%H|%ct|%an|%s"])
        head_sha, head_ts, head_author, head_msg = (head_meta.split("|", 3) + ["", "", "", ""])[:4]

        rel_files = _ls_tracked(worktree_path)
        manifest = {
            "pripack_version": "1.6.2",
            "repo_root": str(repo_root),
            "branch": branch,
            "generated_at": timestamp,
            "head": {
                "sha": head_sha,
                "author": head_author,
                "ts": int(head_ts) if head_ts.isdigit() else head_ts,
                "message": head_msg,
            },
            "files": [
                {"path": rf, "size": (worktree_path / rf).stat().st_size}
                for rf in rel_files
                if (worktree_path / rf).exists()
            ],
        }
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        out_zip = artifacts_dir / f"{pack_id}_{branch}_{timestamp}.zip"
        _zip_files(worktree_path, rel_files, out_zip, manifest)
        return out_zip
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"git worktree failed: {e.output.decode().strip()}") from e
    finally:
        # Cleanup is important: remove the worktree and temp dir
        try:
            _run_git(repo_root, ["worktree", "remove", "--force", str(worktree_path)])
        except Exception:
            pass
        try:
            shutil.rmtree(tmp_base, ignore_errors=True)
        except Exception:
            pass
