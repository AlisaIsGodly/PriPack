// File: pripack/app/static/app.js
// Version: v1.11.6 — align text measurement with new graph font/size
/* global d3 */

// ---------- DOM ----------
const $ = (id) => document.getElementById(id);
const gitPathEl = $("gitPath");
const loadBtn = $("loadBtn");
const metaEl = $("meta");
const graphEl = $("graph");
const browseBtn = $("browseBtn");

// selectors
const branchSelectEl = $("branchSelect");
const commitSelectEl = $("commitSelect");
const downloadCommitBtn = $("downloadCommitBtn");

// compare
const commitAEl = $("commitA");
const commitBEl = $("commitB");
const viewDiffBtn = $("viewDiffBtn");
const downloadBtn = $("downloadBtn");
const swapBtn = $("swapBtn");

// text areas
const commitMsgEl = $("commitMsg");
const commitDetailsEl = $("commitDetails");

// hidden/kept
const commitCountEl = document.getElementById("commitCount") || { value: "800" };

// modal
const modal = $("modal");
const closeModalBtn = $("closeModal");
const rootsSel = $("roots");
const goRootBtn = $("goRoot");
const curPathEl = $("curPath");
const goUpBtn = $("goUp");
const dirListEl = $("dirList");
const useThisDirBtn = $("useThisDir");

// ---------- State ----------
const state = {
  data: null,
  laneWidth: 24,
  rowHeight: 48,
  margin: { top: 24, right: 360, bottom: 24, left: 24 },
  nodesById: {},
  tooltip: null,
  selectedA: null,
  selectedB: null,
  browse: { current: null },
};

// ---------- Responsive height ----------
function resizeGraphContainer() {
  const header = document.querySelector(".topbar");
  const footer = document.querySelector(".footer");
  const rows = Array.from(document.querySelectorAll(".panel .row"));
  const rowsH = rows.reduce((s, el) => s + el.offsetHeight, 0);
  const metaH = metaEl.offsetHeight || 0;
  const pad = 40;
  let h = window.innerHeight - (header?.offsetHeight || 0) - (footer?.offsetHeight || 0) - rowsH - metaH - pad;
  h = Math.max(280, h);
  graphEl.style.height = `${Math.floor(h)}px`;
}

// ---------- Repo Browser ----------
async function openBrowser() {
  modal.classList.remove("hidden");
  const r = await fetch("/api/fs/roots");
  const { roots } = await r.json();
  rootsSel.innerHTML = roots.map((p) => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join("");
  curPathEl.value = roots[0] || "/";
  await listDir(curPathEl.value);
}
async function listDir(path) {
  const res = await fetch(`/api/fs/list?path=${encodeURIComponent(path)}`);
  if (!res.ok) { alert(await res.text()); return; }
  const data = await res.json();
  state.browse.current = data.path;
  curPathEl.value = data.path;
  dirListEl.innerHTML = data.items.map((it) => `
    <div class="dir-item">
      <div>${it.is_dir ? "📁" : "📄"} <b>${escapeHtml(it.name)}</b> ${it.is_dir && it.has_git ? ' <span class="badge">.git</span>' : ""}</div>
      <div>
        ${it.is_dir ? `<button class="secondary" onclick="window.__open('${encodeURIComponent(it.path)}')">Open</button>` : ""}
        ${it.is_dir && it.has_git ? `<button class="primary" onclick="window.__useGit('${encodeURIComponent(it.path)}')">Use .git</button>` : ""}
      </div>
    </div>`).join("");
}
window.__open = async (p) => listDir(decodeURIComponent(p));
window.__useGit = (p) => { const base = decodeURIComponent(p); gitPathEl.value = `${base}/.git`; closeBrowser(); };
function closeBrowser() { modal.classList.add("hidden"); }
function goUp() {
  const cur = curPathEl.value.trim();
  if (!cur || cur === "/") return;
  const parent = cur.replace(/\/+$/, "").split("/").slice(0, -1).join("/") || "/";
  listDir(parent);
}

// ---------- Load Graph ----------
loadBtn.onclick = loadGraph;
async function loadGraph() {
  const path = gitPathEl.value.trim();
  const maxCommits = parseInt(commitCountEl.value || "800", 10);
  if (!path) { alert("Enter a path to a .git directory or use Browse…"); return; }
  loadBtn.disabled = true;
  try {
    const res = await fetch("/api/git/load", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ repo_git_path: path, max_commits: maxCommits }),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();

    state.nodesById = Object.fromEntries(data.nodes.map((n) => [n.id, n]));
    data.nodesById = state.nodesById;

    metaEl.innerHTML = `Repo: <code>${escapeHtml(data.repo_root)}</code> · Default branch: <b>${escapeHtml(
      data.default_branch
    )}</b> · Commits loaded: ${data.nodes.length}`;

    // Branch selector
    branchSelectEl.innerHTML = data.branches
      .map((b) => `<option value="${escapeHtml(b.name)}">${escapeHtml(b.name)}</option>`)
      .join("");
    branchSelectEl.value = data.default_branch;

    // Prefill compare menus from graph (latest first)
    const options = data.nodes.slice(0, 200).map((n) =>
      `<option value="${n.id}">${escapeHtml(shortSha(n.id) + " — " + n.message)}</option>`
    ).join("");
    commitBEl.innerHTML = `<option value="">(newer/target)</option>${options}`;
    commitAEl.innerHTML = `<option value="">(older/base)</option>${options}`;
    if (data.nodes.length) {
      const head = data.nodes[0];
      selectCommit(head.id, "b", { silent: true });
      if (head.parents && head.parents[0]) selectCommit(head.parents[0], "a", { silent: true });
    }

    state.data = data;
    resizeGraphContainer();
    renderGraph(data);

    // And load the branch commit list for details/download
    await populateCommitsForBranch();
  } catch (e) {
    alert("Failed: " + e);
  } finally {
    loadBtn.disabled = false;
  }
}

// ---------- Populate commit dropdown + message/details ----------
branchSelectEl.onchange = populateCommitsForBranch;
async function populateCommitsForBranch() {
  const branch = branchSelectEl.value;
  const repo = gitPathEl.value.trim();
  const maxCommits = parseInt(commitCountEl.value || "800", 10);
  if (!branch || !repo) return;

  const res = await fetch(`/api/git/commits?repo_git_path=${encodeURIComponent(repo)}&branch=${encodeURIComponent(branch)}&max_commits=${maxCommits}`);
  if (!res.ok) { alert(await res.text()); return; }
  const commits = await res.json();

  commitSelectEl.innerHTML = `<option value="">(select a commit)</option>` + commits
    .map((c) => `<option value="${c.id}">${escapeHtml(shortSha(c.id) + " — " + c.subject)}</option>`)
    .join("");

  if (commits.length) {
    commitSelectEl.value = commits[0].id; // HEAD
    await showCommitDetails(commits[0].id);
    selectCommit(commits[0].id, "b");
  }
}

commitSelectEl.onchange = async () => {
  const sha = commitSelectEl.value;
  if (sha) {
    await showCommitDetails(sha);
    selectCommit(sha, "b");
  }
};

async function showCommitDetails(sha) {
  const repo = gitPathEl.value.trim();
  const res = await fetch(`/api/git/commit?repo_git_path=${encodeURIComponent(repo)}&sha=${encodeURIComponent(sha)}`);
  if (!res.ok) { alert(await res.text()); return; }
  const d = await res.json();
  commitMsgEl.value = d.subject + (d.body ? `\n\n${d.body}` : "");
  commitDetailsEl.value = `SHA: ${d.id}
Author: ${d.author_name}${d.author_email ? " <" + d.author_email + ">" : ""}
Date: ${d.iso_datetime}
Parents: ${d.parents.map(shortSha).join(", ") || "—"}
Branches: ${d.branches.join(", ") || "—"}
`;
}

// ---------- Download selected commit ZIP ----------
downloadCommitBtn.onclick = async () => {
  const repo = gitPathEl.value.trim();
  const sha = commitSelectEl.value || state.selectedB;
  const branch = branchSelectEl.value || "";
  if (!repo || !sha) { alert("Pick a branch and commit first."); return; }
  const url = `/api/git/download?repo_git_path=${encodeURIComponent(repo)}&sha=${encodeURIComponent(sha)}&branch=${encodeURIComponent(branch)}`;
  const res = await fetch(url);
  if (!res.ok) { alert(await res.text()); return; }
  const blob = await res.blob();
  const aTag = document.createElement("a");
  aTag.href = URL.createObjectURL(blob);
  aTag.download = `commit_${shortSha(sha)}.zip`;
  aTag.click();
  URL.revokeObjectURL(aTag.href);
};

// ---------- A/B selection helpers ----------
function selectCommit(id, which = "b", opts = {}) {
  if (!state.nodesById[id]) {
    if (which === "a") { state.selectedA = id; commitAEl.value = id; }
    else { state.selectedB = id; commitBEl.value = id; }
    return;
  }
  if (which === "a") { state.selectedA = id; commitAEl.value = id; }
  else { state.selectedB = id; commitBEl.value = id; }
  if (!opts.silent) updateHighlights();
}
function updateHighlights() {
  d3.selectAll("g.node").classed("selected-a", false).classed("selected-b", false);
  if (state.selectedA) d3.select(`#node-${cssEscape(state.selectedA)}`).classed("selected-a", true);
  if (state.selectedB) d3.select(`#node-${cssEscape(state.selectedB)}`).classed("selected-b", true);
}
commitAEl.onchange = () => { const v = commitAEl.value; if (v) selectCommit(v, "a"); };
commitBEl.onchange = () => { const v = commitBEl.value; if (v) selectCommit(v, "b"); };
swapBtn.onclick = () => {
  const a = state.selectedA, b = state.selectedB;
  state.selectedA = b; state.selectedB = a;
  commitAEl.value = b || ""; commitBEl.value = a || "";
  updateHighlights();
};

// ---------- Diff viewer + patch download ----------
viewDiffBtn.onclick = () => {
  const a = commitAEl.value, b = commitBEl.value;
  if (!a || !b) { alert("Choose both commits (A=older, B=newer)."); return; }
  const url = `/diff.html?repo_git_path=${encodeURIComponent(gitPathEl.value)}&a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}&v=1.11.6`;
  window.open(url, "_blank");
};
downloadBtn.onclick = async () => {
  const a = commitAEl.value, b = commitBEl.value;
  if (!a || !b) { alert("Choose both commits (A and B)."); return; }
  const url = `/api/git/diff?repo_git_path=${encodeURIComponent(gitPathEl.value)}&a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`;
  const res = await fetch(url); const text = await res.text();
  const blob = new Blob([text], { type: "text/plain" });
  const aTag = document.createElement("a");
  aTag.href = URL.createObjectURL(blob);
  aTag.download = `diff_${shortSha(a)}..${shortSha(b)}.patch`;
  aTag.click(); URL.revokeObjectURL(aTag.href);
};

// ---------- Graph rendering ----------
function renderGraph(data) {
  graphEl.innerHTML = "";
  const width = graphEl.clientWidth || 1200;
  const rows = data.nodes.length;
  const lanes = Math.max(...data.nodes.map((n) => n.lane)) + 1;
  const height = graphEl.clientHeight || (state.margin.top + state.margin.bottom + rows * state.rowHeight);

  const svg = d3.select(graphEl).append("svg").attr("class", "git-graph").attr("width", width).attr("height", height);
  const content = svg.append("g");

  const zoomBehavior = d3.zoom().scaleExtent([0.4, 4]).on("zoom", (e) => content.attr("transform", e.transform));
  svg.call(zoomBehavior);

  const x = (lane) => state.margin.left + lane * state.laneWidth;
  const y = (row) => state.margin.top + row * state.rowHeight;
  const r = 6;

  const links = data.edges.map((e) => {
    const src = data.nodesById[e.src];
    const dst = data.nodesById[e.dst];
    return src && dst ? { src, dst } : null;
  }).filter(Boolean);

  function linkPath(d) {
    const x1 = x(d.src.lane), y1 = y(d.src.row);
    const x2 = x(d.dst.lane), y2 = y(d.dst.row);
    const midY = (y1 + y2) / 2;
    return `M ${x1},${y1} C ${x1},${midY} ${x2},${midY} ${x2},${y2}`;
    }

  content.append("g").selectAll("path.link").data(links).enter()
    .append("path").attr("class", (d) => `link lane-${d.src.lane}`).attr("d", linkPath).attr("stroke-width", 2);

  const laneGroup = content.append("g");
  for (let i = 0; i < lanes; i++) {
    laneGroup.append("line")
      .attr("x1", x(i)).attr("y1", state.margin.top - 10)
      .attr("x2", x(i)).attr("y2", height - state.margin.bottom + 10)
      .attr("stroke", "rgba(0,0,0,.05)").attr("stroke-dasharray", "3,6");
  }

  state.tooltip = state.tooltip || makeTooltip();

  const nodeG = content.append("g").selectAll("g.node").data(data.nodes).enter().append("g")
    .attr("class", (d) => `node lane-${d.lane}`)
    .attr("id", (d) => `node-${d.id}`)
    .attr("transform", (d) => `translate(${x(d.lane)},${y(d.row)})`)
    .on("mouseenter", (e, d) => showTooltip(d, e.pageX, e.pageY))
    .on("mouseleave", () => hideTooltip())
    .on("click", (e, d) => {
      const setA = e.shiftKey || e.altKey || e.metaKey;
      selectCommit(d.id, setA ? "a" : "b");
      if (!setA) {
        commitSelectEl.value = d.id;
        showCommitDetails(d.id);
      }
    });

  nodeG.append("circle").attr("r", r).attr("class", (d) => `fill-lane-${d.lane}`);
  nodeG.append("text").attr("class", "label sha").attr("x", 12).attr("y", -2).text((d) => shortSha(d.id));
  nodeG.append("text").attr("class", "label").attr("x", 12 + 78).attr("y", -2).text((d) => d.message);

  nodeG.each(function (d) {
    if (!d.branch_badges || d.branch_badges.length === 0) return;
    const g = d3.select(this);
    let x0 = 12 + 78 + 8 + measureTextWidth(d.message) + 8;
    d.branch_badges.forEach((b) => {
      g.append("foreignObject").attr("x", x0).attr("y", -12).attr("width", 220).attr("height", 24)
        .append("xhtml:span").attr("class", "badge").text(b);
      x0 += 8 + measureTextWidth(b) + 14;
    });
  });

  updateHighlights();
}

// ---------- Tooltip / utils ----------
function makeTooltip() { const t = document.createElement("div"); t.className = "tooltip"; t.style.display="none"; document.body.appendChild(t); return t; }
function showTooltip(d, pageX, pageY) {
  const t = state.tooltip || (state.tooltip = makeTooltip());
  const parents = (d.parents || []).map((p) => shortSha(p)).join(", ");
  const badges = (d.branch_badges || []).map((b) => `<span class="badge">${escapeHtml(b)}</span>`).join(" ");
  t.innerHTML = `<div><b>${escapeHtml(d.message)}</b></div>
  <div>SHA: <code>${escapeHtml(d.id)}</code> ${badges}</div>
  <div>Author: ${escapeHtml(d.author)}</div>
  <div>Parents: ${parents || "—"}</div>`;
  t.style.left = pageX + 12 + "px"; t.style.top = pageY + 12 + "px"; t.style.display = "block";
}
function hideTooltip(){ if(state.tooltip) state.tooltip.style.display="none"; }
function shortSha(s){ return (s||"").substring(0,7); }
function escapeHtml(s){ return (s||"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;"); }
function measureTextWidth(text){
  const ctx = measureTextWidth._ctx || (measureTextWidth._ctx = document.createElement("canvas").getContext("2d"));
  // Match CSS: .git-graph text { font-family: var(--graph-font); font-size: 13px; }
  ctx.font = "13px Inter, system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial";
  return ctx.measureText(text).width;
}
function cssEscape(id){ return (id||"").replace(/[^a-zA-Z0-9_-]/g, s => `\\${s}`); }

// Init sizing
window.addEventListener("load", resizeGraphContainer);
window.addEventListener("resize", () => resizeGraphContainer());

// Browser modal buttons
browseBtn.onclick = openBrowser;
closeModalBtn.onclick = closeBrowser;
goRootBtn.onclick = () => listDir(rootsSel.value);
goUpBtn.onclick = goUp;
useThisDirBtn.onclick = () => { const base = curPathEl.value.trim(); gitPathEl.value = base.endsWith("/.git") ? base : `${base}/.git`; closeBrowser(); };
