// The open building: loading, changing, undo, saving by itself, and the checks.
import { get, api, post, copy, note } from "./util.js";
import { versionOf } from "./shape.js";

export const state = {
  project: null, rev: 0, version: null, floor: 0, mode: "plan", tool: "select", selected: null,
  check: null, about: null, saving: "saved",
  job: null, jobProject: null, report: null, bottleneck: null, // results screen
};

const listeners = new Set();
export const onChange = (f) => listeners.add(f);
export function changed(what = "all") { for (const f of listeners) f(what); }

export const version = () => versionOf(state.project, state.version);
export const floor = () => version().floors[Math.min(state.floor, version().floors.length - 1)];

let undoStack = [], redoStack = [], last = null, saveTimer, checkTimer, checkNo = 0, saving = null;

export async function open(id) {
  await flush();
  const d = await get(`/api/projects/${encodeURIComponent(id)}`);
  state.project = d.project; state.rev = d.rev; state.version = d.project.versions[0].id;
  state.floor = 0; state.selected = null; state.check = null; state.job = state.jobProject = state.report = state.bottleneck = null;
  undoStack = []; redoStack = []; last = JSON.stringify(d.project); state.saving = "saved";
  history.replaceState(null, "", `#${id}`);
  runCheck(0);
  changed("open");
}

/** Call after changing state.project. Several calls with the same `group` in a row undo together. */
let lastGroup = null, lastTime = 0;
export function commit(group = null, silent = false) {
  const now = JSON.stringify(state.project);
  if (now === last) { changed(); return; }
  if (!silent && !(group && group === lastGroup && Date.now() - lastTime < 1500)) { undoStack.push(last); if (undoStack.length > 200) undoStack.shift(); }
  lastGroup = group; lastTime = Date.now(); redoStack = []; last = now;
  touched();
}

function touched() {
  const v = version();
  state.version = v.id;
  state.floor = Math.min(state.floor, v.floors.length - 1);
  if (state.selected && !find(state.selected.id)) state.selected = null;
  state.saving = "saving";
  clearTimeout(saveTimer); saveTimer = setTimeout(save, 500);
  runCheck();
  changed();
}

export const canUndo = () => undoStack.length > 0;
export const canRedo = () => redoStack.length > 0;
export function undo() { if (undoStack.length) { redoStack.push(last); swap(undoStack.pop()); } }
export function redo() { if (redoStack.length) { undoStack.push(last); swap(redoStack.pop()); } }
function swap(text) { last = text; lastGroup = null; state.project = JSON.parse(text); touched(); }

async function save() {
  if (saving) await saving;
  if (state.saving === "conflict") return;
  const sent = last, id = state.project.id;
  saving = (async () => {
    try {
      const r = await (await api("PUT", `/api/projects/${id}`, { rev: state.rev, project: JSON.parse(sent) })).json();
      if (state.project.id === id) { state.rev = r.rev; if (sent === last) state.saving = "saved"; else { clearTimeout(saveTimer); saveTimer = setTimeout(save, 300); } }
    } catch (e) {
      if (e.status === 409) { state.saving = "conflict"; note("This building was changed in another window. Reload the page to see the newest version; changes made here since then are not saved.", "error"); }
      else { state.saving = "failed"; note(`Not saved. ${e.message}`, "error"); if (e.status === 0) saveTimer = setTimeout(save, 4000); }
    }
    saving = null;
    changed("saving");
  })();
  await saving;
}

/** Make sure everything is on disk, for example before opening another building. */
export async function flush() {
  clearTimeout(saveTimer);
  if (state.project && state.saving === "saving") await save();
  if (saving) await saving;
}
window.addEventListener("beforeunload", (e) => { if (state.saving === "saving" || state.saving === "failed") { save(); e.preventDefault(); } });

export function runCheck(delay = 200) {
  clearTimeout(checkTimer);
  const no = ++checkNo;
  checkTimer = setTimeout(async () => {
    try {
      const r = await post("/api/check", { project: state.project, version: version().id });
      if (no === checkNo) state.check = { ...r, version: version().id };
    } catch (e) {
      if (no === checkNo) state.check = { ok: false, issues: [{ level: "error", text: e.message }], areas: [], outlook: state.check?.outlook, version: version().id };
    }
    if (no === checkNo) changed("check");
  }, delay);
}

/** {kind, item, floor index} for an id anywhere in the open version. */
export function find(id) {
  const v = version();
  for (const [i, f] of v.floors.entries()) {
    if (f.id === id) return { kind: "floor", item: f, floor: i };
    for (const [kind, list] of [["room", f.rooms], ["void", f.voids], ["wall", f.walls], ["door", f.doors], ["exit", f.exits]]) {
      const item = list.find((o) => o.id === id);
      if (item) return { kind, item, floor: i };
    }
  }
  const link = v.links.find((k) => k.id === id);
  return link ? { kind: "link", item: link, floor: v.floors.findIndex((f) => f.id === link.lower) } : null;
}

export function select(id, kind) { state.selected = id ? { id, kind: kind || find(id)?.kind } : null; changed("select"); }

export function remove(id) {
  const hit = find(id);
  if (!hit) return;
  const v = version(), f = v.floors[hit.floor];
  if (hit.kind === "room") { f.rooms = f.rooms.filter((o) => o.id !== id); f.doors = f.doors.filter((d) => d.host !== id); }
  if (hit.kind === "wall") { f.walls = f.walls.filter((o) => o.id !== id); f.doors = f.doors.filter((d) => d.host !== id); }
  if (hit.kind === "void") f.voids = f.voids.filter((o) => o.id !== id);
  if (hit.kind === "door") f.doors = f.doors.filter((o) => o.id !== id);
  if (hit.kind === "exit") f.exits = f.exits.filter((o) => o.id !== id);
  if (hit.kind === "link") v.links = v.links.filter((o) => o.id !== id);
  if (hit.kind === "floor") {
    if (v.floors.length === 1) { note("A building needs at least one floor.", "error"); return; }
    const below = v.floors[hit.floor - 1];
    v.links = v.links.filter((k) => k.lower !== id && k.lower !== below?.id);
    v.floors.splice(hit.floor, 1);
    state.floor = Math.max(0, hit.floor - 1);
  }
  state.selected = null;
  commit();
}

/** A copy of a version. Ids stay the same, so the copy gets the same random people. */
export function addVersion() {
  const names = new Set(state.project.versions.map((v) => v.name));
  let n = state.project.versions.length + 1;
  while (names.has(`Version ${n}`)) n++;
  let k = 1;
  const ids = new Set(state.project.versions.map((v) => v.id));
  while (ids.has(`v${k}`)) k++;
  const v = { ...copy(version()), id: `v${k}`, name: `Version ${n}` };
  state.project.versions.push(v);
  state.version = v.id;
  commit();
  return v;
}
