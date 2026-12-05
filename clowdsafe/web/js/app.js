// Puts the screen together.
import { h, show, get, fonts, post, whole, note, ask, newId, copy, plural } from "./util.js";
import { state, version, open, commit, changed, onChange, undo, redo, canUndo, canRedo, addVersion, select, flush, runCheck } from "./state.js";
import { View } from "./plan.js";
import { Editor, TOOLS } from "./editor.js";
import { planPanel, peoplePanel } from "./panels.js";
import { resultsPanel, playbar, tickBar, makePlayer, drawResults, counts, start, refreshHistory, openJob } from "./results.js";
import { versionOf, bounds } from "./shape.js";

const $ = (id) => document.getElementById(id);
const views = [new View($("plan")), new View($("plan2"))];
const editor = new Editor(views[0]);
const player = makePlayer(() => { draw(); tickBar(); floors(); });

// -- drawing -------------------------------------------------------------------------------------

let asked = false;
function draw() { if (!asked) { asked = true; requestAnimationFrame(() => { asked = false; paint(); }); } }
function paint() {
  const two = state.mode === "results" && state.job?.versions.length === 2;
  $("stage").classList.toggle("two", two);
  if (two) { // side by side, or one above the other: whichever shows the building larger
    const o = versionOf(state.jobProject, state.job.versions[0]).floors[0].outline, [x0, y0, x1, y1] = bounds(o), r = $("sheets").getBoundingClientRect(), w = x1 - x0 + 14, hh = y1 - y0 + 14;
    $("sheets").classList.toggle("stacked", Math.min(r.width / w, r.height / 2 / hh) > Math.min(r.width / 2 / w, r.height / hh));
  } else $("sheets").classList.remove("stacked");
  const sizes = views.map((v, i) => (i === 0 || two) && v.resize());
  if (!state.project) return;
  if (state.mode === "results" && state.job) {
    const key = `${state.job.id}/${two}`;
    if (sizes.some(Boolean) || paint.key !== key) { paint.key = key; views.forEach((v, i) => { const ver = state.job.versions[i]; if (ver) v.fit(versionOf(state.jobProject, ver).floors[state.floor]?.outline || versionOf(state.jobProject, ver).floors[0].outline, two ? 34 : 44); }); }
    drawResults(views);
  } else {
    if (editor.fitted !== state.project.id || paint.key) { paint.key = null; editor.fit(); }
    state.mode === "results" ? (editor.active, drawEmpty()) : editor.draw();
  }
}
function drawEmpty() { const m = state.mode; state.mode = "people"; editor.draw(); state.mode = m; }

// zoom and move the plan while watching
for (const v of views) {
  let from = null;
  const at = (e) => { const r = v.canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const both = (f) => { const n = state.job?.versions.length || 1; views.slice(0, n).forEach(f); };
  v.canvas.addEventListener("pointerdown", (e) => { if (state.mode === "plan") return; from = { s: at(e), o: views.map((q) => [q.x, q.y]) }; v.canvas.setPointerCapture(e.pointerId); });
  v.canvas.addEventListener("pointermove", (e) => { if (!from || state.mode === "plan") return; const s = at(e); both((q, i) => { q.x = from.o[i][0] - (s[0] - from.s[0]) / q.scale; q.y = from.o[i][1] - (s[1] - from.s[1]) / q.scale; }); draw(); });
  v.canvas.addEventListener("pointerup", () => { from = null; });
  v.canvas.addEventListener("wheel", (e) => { if (state.mode === "plan") return; e.preventDefault(); const p = at(e); both((q) => q.zoom(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015)), p)); draw(); }, { passive: false });
}
new ResizeObserver(draw).observe($("stage"));

// -- header --------------------------------------------------------------------------------------

function header() {
  const p = state.project;
  $("name").value = p.name;
  $("saving").textContent = { saved: "Saved", saving: "Saving…", failed: "Not saved", conflict: "Changed in another window" }[state.saving];
  $("saving").className = state.saving;
  show($("versions"), h("label", {}, h("span", {}, "Version"), h("select", { key: "version", onchange: (e) => { state.version = e.target.value; state.selected = null; state.floor = Math.min(state.floor, version().floors.length - 1); runCheck(0); changed(); } }, p.versions.map((v) => h("option", { value: v.id, selected: v.id === state.version }, v.name)))),
    h("button", { title: "Make a copy of this version and change it, to compare the two", onclick: () => { if (p.versions.length >= 12) { note("12 versions are the limit.", "error"); return; } const v = addVersion(); setMode("plan"); note(`${v.name} is a copy. Change it, then run both to compare.`); } }, "Copy version"),
    p.versions.length > 1 && h("button", { class: "quiet", title: "Delete this version", onclick: async () => { if (await ask(`Delete ${version().name}?`, "The other versions stay. You can still undo this.", "Delete version")) { p.versions = p.versions.filter((v) => v.id !== state.version); state.version = p.versions[0].id; state.selected = null; commit(); } } }, "Delete"));
  for (const b of document.querySelectorAll("#modes button")) b.setAttribute("aria-pressed", String(b.dataset.mode === state.mode));
  $("undo").disabled = !canUndo(); $("redo").disabled = !canRedo();
}

export function setMode(m) {
  state.mode = m; state.selected = null;
  if (m !== "results") { player.pause(); state.floor = Math.min(state.floor, version().floors.length - 1); }
  else { refreshHistory().then(() => changed("history")); if (state.job) state.floor = Math.min(state.floor, versionOf(state.jobProject, state.job.versions[0]).floors.length - 1); }
  changed("mode");
}

// -- tools and floors ----------------------------------------------------------------------------

function tools() {
  $("tools").hidden = state.mode !== "plan";
  show($("tools"), TOOLS.map(([id, name, key, tip]) => h("button", { "aria-pressed": String(state.tool === id), title: `${tip} (${key})`, onclick: () => editor.setTool(id) }, h("span", { class: `icon ${id}` }), name, h("kbd", {}, key))));
  const t = TOOLS.find((x) => x[0] === state.tool);
  $("hint").hidden = state.mode !== "plan";
  $("hint").textContent = t[3];
}

function legend() {
  const on = state.mode === "results" && state.job;
  $("legend").hidden = !on;
  if (on && !$("legend").childElementCount) show($("legend"), h("h2", {}, "People"), [["#93a0ab", "Not moving yet"], ["#0b5c8f", "Walking"], ["#e07b00", "Slowed down"], ["#c2321f", "Standing in a queue"]].map(([c, t]) => h("span", {}, h("i", { style: { background: c } }), t)));
}

/** The floor buttons look and work like those in a lift. */
function floors() {
  const results = state.mode === "results" && state.job, v = results ? versionOf(state.jobProject, state.job.versions[0]) : version(), n = results ? state.job.versions.map(counts) : [];
  const sig = JSON.stringify([v.floors.map((f) => f.name), state.floor, state.mode, n, results && state.job.id]);
  if (floors.sig === sig) return;
  floors.sig = sig;
  const tell = (i) => (n.length && n.every(Boolean) ? n.map((c) => whole(c.on[i] || 0)).join(" and ") : null);
  show($("floors"), h("h2", {}, "Floors"),
    state.mode === "plan" && v.floors.length < 12 && h("button", { class: "add", title: "Add a floor above, with the same outside walls", onclick: addFloor }, "+ Floor above"),
    v.floors.map((f, i) => h("button", { class: n.length > 1 ? "floor two" : "floor", key: `floor${i}`, "aria-pressed": String(i === state.floor), onclick: () => { state.floor = i; state.selected = null; if (state.mode === "plan") select(f.id, "floor"); else changed("floor"); } }, h("span", {}, f.name), tell(i) !== null && h("b", {}, tell(i)))).reverse(),
    n.length > 0 && n.every(Boolean) && h("p", { class: "out" }, h("span", {}, "Out"), h("b", {}, n.map((c) => whole(c.out)).join(" and "))));
}
function addFloor() {
  const v = version(), top = v.floors[v.floors.length - 1], n = v.floors.length;
  v.floors.push({ id: newId("f"), name: n === 1 ? "Upper floor" : `Floor ${n}`, height: 5, draw: 1, outline: copy(top.outline), rooms: [], voids: [], walls: [], doors: [], exits: [] });
  state.floor = n;
  commit();
  note("New floor added. Place a stair so that people can get down.");
}

// -- running -------------------------------------------------------------------------------------

function runDialog() {
  const p = state.project, d = $("run-dialog");
  let other = p.versions.find((v) => v.id !== state.version)?.id || null, compare = false, runs = p.runs, seed = p.seed;
  const body = () => show(d, h("h2", {}, "Run the evacuation"),
    p.versions.length > 1 ? h("fieldset", { class: "choice" }, h("legend", {}, "What to run"), h("div", { class: "stack" },
      h("label", {}, h("input", { type: "radio", name: "what", key: "one", checked: !compare, onchange: () => { compare = false; body(); } }), h("span", {}, `${version().name} only`)),
      h("label", {}, h("input", { type: "radio", name: "what", key: "two", checked: compare, onchange: () => { compare = true; body(); } }), h("span", {}, "Compare it with"), h("select", { key: "other", disabled: !compare, onchange: (e) => { other = e.target.value; } }, p.versions.filter((v) => v.id !== state.version).map((v) => h("option", { value: v.id, selected: v.id === other }, v.name))))))
      : h("p", { class: "help" }, "To compare two ideas, close this and press “Copy version” first."),
    h("fieldset", { class: "choice" }, h("legend", {}, "How often"), h("div", { class: "segments" }, [1, 5, 10, 20, 50].map((n) => h("label", {}, h("input", { type: "radio", name: "runs", key: `runs${n}`, checked: n === runs, onchange: () => { runs = n; body(); } }), h("span", {}, String(n)))))),
    h("p", { class: "help" }, runs === 1 ? "One run shows what can happen, not how likely it is." : `${runs} runs with different random people give a range. ${state.about ? `This computer works on ${state.about.cores} at a time.` : ""}`),
    h("details", {}, h("summary", {}, "Repeat an earlier calculation"), h("label", { class: "field" }, h("span", {}, "Start number of the random people"), h("span", { class: "unit" }, h("input", { type: "number", key: "seed", min: 1, max: 1000000, value: String(seed), oninput: (e) => { const v = Math.round(Number(e.target.value)); if (v >= 1 && v <= 1e6) seed = v; } })), h("small", {}, "The same number gives exactly the same people and the same result."))),
    h("div", { class: "row end" }, h("button", { onclick: () => d.close() }, "Close"), h("button", { class: "primary", key: "go", onclick: async (e) => {
      e.target.disabled = true;
      if (p.runs !== runs || p.seed !== seed) { p.runs = runs; p.seed = seed; commit(null, true); }
      const both = p.versions.map((v) => v.id).filter((v) => v === state.version || v === other); // the older version first
      const ok = await start(compare && other ? both : [state.version], runs);
      if (ok) { d.close(); refreshHistory(); } else e.target.disabled = false;
    } }, compare ? `Run both, ${plural(runs, "time")} each` : `Run ${plural(runs, "time")}`)));
  body();
  d.showModal();
  d.querySelector('[data-key="go"]').focus();
}
async function run() {
  const bad = state.check?.version === state.version && !state.check.ok;
  if (bad) { setMode("plan"); note(`This version cannot run yet. ${state.check.issues.find((i) => i.level === "error").text}`, "error"); return; }
  runDialog();
}

// -- buildings -----------------------------------------------------------------------------------

async function buildingsDialog() {
  await flush();
  const d = $("buildings-dialog"), list = await get("/api/projects");
  const make = async (body) => { try { const { id } = await post("/api/projects", body); d.close(); await open(id); setMode("plan"); } catch (e) { note(e.message, "error"); } };
  show(d, h("h2", {}, "Buildings"), h("ul", { class: "buildings" }, list.map((b) => h("li", {}, h("button", { class: "link", "aria-current": String(b.id === state.project?.id), onclick: async () => { d.close(); await open(b.id); setMode("plan"); } }, b.name),
      h("span", { class: "muted" }, `${plural(b.floors, "floor")}, ${plural(b.versions, "version")}`),
      b.id !== state.project?.id && h("button", { class: "quiet danger", "aria-label": `Delete ${b.name}`, onclick: async () => { if (await ask(`Delete ${b.name}?`, "This cannot be undone. Save a copy first if you may need it.", "Delete building")) { await fetch(`/api/projects/${b.id}`, { method: "DELETE" }); buildingsDialog(); } } }, "Delete")))),
    h("div", { class: "row" }, h("button", { onclick: () => make({ kind: "empty" }) }, "New empty building"), h("button", { onclick: () => make({ kind: "sample" }) }, "New example mall")),
    h("div", { class: "row" }, h("label", { class: "button" }, "Open a file…", h("input", { type: "file", accept: ".json,application/json", class: "sr", onchange: async (e) => { const f = e.target.files[0]; if (!f) return; try { await make({ kind: "import", project: JSON.parse(await f.text()) }); } catch { note("This file cannot be read. Choose a file saved with “Save a copy”.", "error"); } } })),
      h("a", { class: "button", href: `/api/projects/${state.project.id}/file`, download: "" }, "Save a copy of this building")),
    h("p", { class: "help" }, "Buildings stay on this computer. When a file is opened, e-mail addresses, phone numbers and anything ClowdSafe does not use are removed."),
    h("div", { class: "row end" }, h("button", { onclick: () => d.close() }, "Close")));
  if (!d.open) d.showModal();
}

// -- keeping the screen up to date ---------------------------------------------------------------

onChange((what) => {
  if (!state.project) return;
  header();
  if (what === "saving") return;
  tools(); floors(); legend();
  if (state.mode === "plan") planPanel($("panel")); else if (state.mode === "people") { if (what !== "select") peoplePanel($("panel")); } else if (what !== "playbar" || state.job) resultsPanel($("panel"), { run });
  playbar($("playbar"));
  $("panel").dataset.mode = state.mode;
  $("caption").textContent = state.mode === "results" && state.job?.versions.length === 2 ? versionOf(state.jobProject, state.job.versions[0]).name : "";
  $("caption2").textContent = state.mode === "results" && state.job?.versions.length === 2 ? versionOf(state.jobProject, state.job.versions[1]).name : "";
  if (what === "mode" || what === "open") $("panel").scrollTop = 0;
  draw();
});

$("name").addEventListener("change", (e) => { const v = e.target.value.trim(); if (v) { state.project.name = v; commit(); } else header(); });
$("name").addEventListener("keydown", (e) => { if (e.key === "Enter") e.target.blur(); });
$("undo").addEventListener("click", undo); $("redo").addEventListener("click", redo);
$("run").addEventListener("click", run); $("open").addEventListener("click", buildingsDialog);
for (const b of document.querySelectorAll("#modes button")) b.addEventListener("click", () => setMode(b.dataset.mode));
window.addEventListener("keydown", (e) => {
  if (!state.project || document.querySelector("dialog[open]")) return;
  const field = /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName), typing = field && /^(text|number)$/.test(e.target.type), ctrl = e.ctrlKey || e.metaKey;
  if (typing || (field && !ctrl && !(e.target.id === "seek" && e.key === " "))) return;
  if (e.key === " " && state.mode === "results" && e.target.tagName !== "BUTTON") { e.preventDefault(); player.toggle(); return; }
  if (e.key === " " && state.mode === "plan" && e.target.tagName !== "BUTTON") { e.preventDefault(); editor.space = true; return; }
  if (state.mode !== "plan" && ctrl && /^[zy]$/i.test(e.key)) { e.preventDefault(); e.shiftKey || /y/i.test(e.key) ? redo() : undo(); return; }
  if (editor.key(e)) e.preventDefault();
});
window.addEventListener("keyup", (e) => { if (e.key === " ") editor.space = false; });

(async () => {
  try {
    state.about = await get("/api/about");
    const list = await get("/api/projects"), [want, job] = location.hash.slice(1).split("/");
    if (!list.length) list.push(await post("/api/projects", { kind: "sample" }));
    await open(list.some((p) => p.id === want) ? want : list[0].id);
    await fonts();
    await refreshHistory();
    if (job) await openJob(job).catch(() => {});
    document.body.classList.add("ready");
    draw();
  } catch (e) { note(e.message, "error"); }
})();
window.clowdsafe = { state, editor, player, views }; // for the automatic screen tests
