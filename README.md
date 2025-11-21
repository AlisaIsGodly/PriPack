# File: README.md
# Version: v1.6.2

# PriPack v1.6.2

**New:** Hierarchical *branch lanes* graph. Selecting a branch:
- Filters the **Commit** dropdown to that branch's commits only.
- Highlights the branch lane; optional toggle to filter the graph.
- Nodes (commits) are placed left→right by time; edges show merges across lanes.

**New:** Side‑by‑side commit diff with syntax highlighting, modern macOS‑style UI, and a changed‑files list with status & stats. Diff opens in a separate window and reads raw `git diff` via the API.


## Run
```bash
pip install -e ".[dev]"
make dev
# open http://localhost:8000
```
