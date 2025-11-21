# File: tests/test_git_load.py
# Version: v1.5.7
from __future__ import annotations
from pathlib import Path
import subprocess
from fastapi.testclient import TestClient
from pripack.app.main import app

def _run(cmd, cwd):
    subprocess.check_call(cmd, cwd=cwd)

def test_git_load_and_build(tmp_path: Path):
    repo = tmp_path / "repo"; repo.mkdir()
    _run(["git", "init"], cwd=repo)
    (repo / "README.md").write_text("# demo\n")
    _run(["git", "add", "."], cwd=repo); _run(["git", "commit", "-m", "init"], cwd=repo)
    _run(["git", "checkout", "-b", "feature/x"], cwd=repo)
    (repo / "file.txt").write_text("hello\n")
    _run(["git", "add", "."], cwd=repo); _run(["git", "commit", "-m", "add file"], cwd=repo)
    _run(["git", "checkout", "-b", "main"], cwd=repo)

    client = TestClient(app)
    git_dir = repo / ".git"
    res = client.post("/api/git/load", json={"repo_git_path": str(git_dir), "max_commits": 200})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["repo_root"] == str(repo)
    assert isinstance(data["branches"], list) and len(data["branches"]) >= 1
    res2 = client.post("/api/builds/branch", json={"repo_git_path": str(git_dir), "branch": "feature/x"})
    assert res2.status_code == 200, res2.text
    out = res2.json()
    dres = client.get(out["url"])
    assert dres.status_code == 200
    assert dres.headers["content-type"] == "application/zip"
