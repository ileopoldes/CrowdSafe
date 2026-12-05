// Drawing and changing the plan with the mouse.
import { state, version, floor, commit, changed, select, find, remove, undo, redo } from "./state.js";
import { C, trace, drawFloor, drawLink, exitPlace, doorPlace } from "./plan.js";
import { dist, edgeOf, nearest, inside, isRect, linkShape, linksOn, bounds, centre, hostOf, onEdge, strip } from "./shape.js";
import { newId, copy, note, clamp } from "./util.js";

export const TOOLS = [
  ["select", "Select", "V", "Click something to change it. Drag to move it. Drag empty space to move the plan."],
  ["room", "Shop", "S", "Drag a rectangle. It gets a door towards the corridor."],
  ["door", "Door", "D", "Click a shop wall or an inner wall."],
  ["wall", "Wall", "W", "Drag a line."],
  ["void", "Blocked area", "B", "Drag a rectangle nobody can walk on: an opening to the floor below, a fountain, a kiosk."],
  ["exit", "Exit", "E", "Click an outside wall."],
  ["stair", "Stair", "T", "Click where the stair stands. Press R to turn it. It joins this floor to the one above (from the top floor: to the one below)."],
  ["escalator", "Escalator", "L", "Click where it stands. Press R to turn it."],
];

export class Editor {
  constructor(view) {
    this.view = view; this.canvas = view.canvas; this.drag = null; this.ghost = null; this.rot = 0; this.hover = null; this.space = false; this.fitted = null;
    const on = (n, f, o) => this.canvas.addEventListener(n, f.bind(this), o);
    on("pointerdown", this.down); on("pointermove", this.move); on("pointerup", this.up); on("pointercancel", this.cancel);
    on("pointerleave", () => { if (!this.drag) { this.ghost = null; this.draw(); } });
    on("dblclick", this.double); on("wheel", this.wheel, { passive: false });
    on("contextmenu", (e) => e.preventDefault());
  }
  get active() { return state.mode === "plan"; }
  point(e) { const r = this.canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
  snap([x, y], e) {
    const g = e?.altKey ? 0.1 : 0.5, f = (v) => Math.round(Math.round(v / g) * g * 100) / 100;
    return [clamp(f(x), -50, 550), clamp(f(y), -50, 550)];
  }
  setTool(t) { state.tool = t; this.ghost = null; this.drag = null; if (t !== "select") state.selected = null; changed("tool"); }
  fit() { this.view.fit(floor().outline); this.fitted = state.project.id; }

  // -- what is under the mouse --
  hit(p) {
    const f = floor(), v = version(), tol = 7 / this.view.scale;
    for (const e of f.exits) { const q = exitPlace(f, e); if (q && inside(strip([q.at[0] + q.out[0] * 0.7, q.at[1] + q.out[1] * 0.7], q.u, Math.max(e.width, 2 * tol), 1.1 + tol / 2, 1.1 + tol / 2), p)) return { id: e.id, kind: "exit" }; }
    for (const d of f.doors) { const q = doorPlace(f, d); if (q && inside(strip(q.at, q.u, Math.max(d.width, 2 * tol), Math.max(0.35, tol), Math.max(0.35, tol)), p)) return { id: d.id, kind: "door" }; }
    for (const l of linksOn(v, state.floor)) if (inside(linkShape(l.link, l.height).footprint, p)) return { id: l.link.id, kind: "link" };
    for (const w of f.walls) if (nearest(w.points, p, false).d < Math.max(0.2, tol)) return { id: w.id, kind: "wall" };
    for (const o of [...f.voids].reverse()) if (inside(o.points, p)) return { id: o.id, kind: "void" };
    for (const r of [...f.rooms].reverse()) if (inside(r.points, p)) return { id: r.id, kind: "room" };
    if (inside(f.outline, p) || nearest(f.outline, p).d < tol) return { id: f.id, kind: "floor" };
    return null;
  }
  shapeOf(sel) {
    const h = sel && find(sel.id);
    if (!h || h.kind === "link" || h.kind === "door" || h.kind === "exit" || (h.floor !== state.floor)) return null;
    return h.kind === "floor" ? h.item.outline : h.item.points;
  }
  corner(p) {
    const pts = this.shapeOf(state.selected);
    if (!pts) return -1;
    const i = pts.findIndex((q) => dist(q, p) < 8 / this.view.scale);
    return i;
  }

  // -- mouse --
  down(e) {
    if (!this.active) return;
    this.canvas.focus({ preventScroll: true });
    const s = this.point(e), w = this.view.toWorld(s), p = this.snap(w, e), f = floor();
    if (e.button === 1 || e.button === 2 || this.space) { this.grab(e, { type: "pan", s, x: this.view.x, y: this.view.y }); return; }
    if (e.button !== 0) return;
    const t = state.tool;
    if (t === "select") {
      const c = this.corner(w);
      if (c >= 0) { const pts = this.shapeOf(state.selected); this.grab(e, { type: "corner", i: c, pts, old: copy(pts), rect: isRect(pts), before: JSON.stringify(state.project) }); return; }
      const hit = this.hit(w);
      if (!hit || hit.kind === "floor") { this.grab(e, { type: "pan", s, x: this.view.x, y: this.view.y, click: hit }); return; }
      if (state.selected?.id !== hit.id) select(hit.id, hit.kind);
      this.grab(e, { type: "move", hit, from: w, old: copy(find(hit.id).item), before: JSON.stringify(state.project), e });
      return;
    }
    if (t === "room" || t === "void" || t === "wall") { this.grab(e, { type: "draw", a: p, b: p }); return; }
    if (t === "door") { const g = this.nearWall(w); if (g) { const d = { id: newId("d"), host: g.host, edge: g.edge, t: g.t, width: g.width }; f.doors.push(d); commit(); select(d.id, "door"); } return; }
    if (t === "exit") {
      const g = this.nearOutline(w);
      if (g) { const x = { id: newId("x"), name: this.name("Exit", f.exits), edge: g.edge, t: g.t, width: g.width, open: true, main: version().floors.every((o) => !o.exits.length) }; f.exits.push(x); commit(); select(x.id, "exit"); }
      return;
    }
    if (t === "stair" || t === "escalator") this.placeLink(p);
  }
  grab(e, d) { this.drag = d; this.canvas.setPointerCapture(e.pointerId); }

  move(e) {
    if (!this.active) return;
    const s = this.point(e), w = this.view.toWorld(s), p = this.snap(w, e), d = this.drag;
    this.mouse = s;
    if (!d) { this.preview(w, p); return; }
    if (d.type === "pan") {
      if (!d.moved && Math.hypot(s[0] - d.s[0], s[1] - d.s[1]) < 4) return;
      d.moved = true; this.view.x = d.x - (s[0] - d.s[0]) / this.view.scale; this.view.y = d.y - (s[1] - d.s[1]) / this.view.scale;
    } else if (d.type === "draw") {
      d.b = state.tool === "wall" && !e.altKey ? straight(d.a, p) : p;
    } else if (d.type === "corner") {
      const q = d.old[d.i], n = d.pts.length;
      d.pts[d.i] = p;
      if (d.rect) { // keep it a rectangle
        for (const k of [(d.i + 1) % n, (d.i + n - 1) % n]) d.pts[k] = d.old[k][0] === q[0] ? [p[0], d.old[k][1]] : [d.old[k][0], p[1]];
      }
    } else if (d.type === "move") this.moveItem(d, w, e);
    this.draw();
  }
  moveItem(d, w, e) {
    if (!d.moved && dist(w, d.from) * this.view.scale < 4) return;
    d.moved = true;
    const h = find(d.hit.id), item = h.item, f = floor();
    const shift = (q) => this.snap([q[0] + w[0] - d.from[0], q[1] + w[1] - d.from[1]], e);
    if (h.kind === "door") { const g = this.nearWall(w, d.old.width, true); if (g) Object.assign(item, { host: g.host, edge: g.edge, t: g.t }); }
    else if (h.kind === "exit") { const g = nearest(f.outline, w); Object.assign(item, { edge: g.edge, t: this.along(f.outline, g, item.width) }); }
    else if (h.kind === "link") { const [x, y] = shift([d.old.x, d.old.y]); item.x = x; item.y = y; }
    else { // move by whole grid steps so that the shape keeps its size
      const a = d.old.points[0], b = shift(a);
      item.points = d.old.points.map((q) => [Math.round((q[0] + b[0] - a[0]) * 100) / 100, Math.round((q[1] + b[1] - a[1]) * 100) / 100]);
    }
  }
  up(e) {
    const d = this.drag;
    this.drag = null;
    if (!d || !this.active) return;
    if (d.type === "pan") { if (!d.moved && e.button === 0 && state.tool === "select") select(d.click?.id || null, d.click?.kind); this.draw(); return; }
    if (d.type === "draw") { this.finish(d); return; }
    if (d.type === "corner" || d.moved) commit();
    this.draw();
  }
  cancel() { const d = this.drag; this.drag = null; if (d?.before) state.project = JSON.parse(d.before); changed(); }
  finish({ a, b }) {
    const f = floor(), t = state.tool;
    if (t === "wall") {
      if (dist(a, b) < 0.5) { this.draw(); return; }
      f.walls.push({ id: newId("w"), points: [a, b] });
    } else {
      const x0 = Math.min(a[0], b[0]), x1 = Math.max(a[0], b[0]), y0 = Math.min(a[1], b[1]), y1 = Math.max(a[1], b[1]);
      if (x1 - x0 < 1 || y1 - y0 < 1) { this.draw(); note("Drag from one corner to the opposite one.", "info"); return; }
      const points = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
      if (t === "void") f.voids.push({ id: newId("o"), points });
      else {
        const r = { id: newId("r"), name: this.name("Shop", f.rooms), kind: "shop", points, draw: 1, fixed: null };
        f.rooms.push(r);
        const edge = this.bestSide(r);
        if (edge >= 0) { const [p, q] = edgeOf(points, edge); f.doors.push({ id: newId("d"), host: r.id, edge, t: 0.5, width: Math.min(1.6, Math.round((dist(p, q) - 0.4) * 10) / 10) }); }
      }
    }
    commit();
  }
  /** The side of a new shop that looks onto the most open space. */
  bestSide(r) {
    const f = floor(), c = centre(r.points);
    let best = -1, top = 0;
    r.points.forEach((_, i) => {
      const [a, b] = edgeOf(r.points, i), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], n = [m[0] - c[0], m[1] - c[1]], l = Math.hypot(...n);
      let free = 0;
      for (let k = 1; k <= 8; k++) {
        const q = [m[0] + (n[0] / l) * k, m[1] + (n[1] / l) * k];
        if (!inside(f.outline, q) || f.rooms.some((o) => o !== r && inside(o.points, q)) || f.voids.some((o) => inside(o.points, q))) break;
        free = k;
      }
      const score = free * Math.min(dist(a, b), 10);
      if (free && score > top) { top = score; best = i; }
    });
    return best;
  }
  name(base, list) { let n = list.length + 1; const has = new Set(list.map((o) => o.name)); while (has.has(`${base} ${n}`)) n++; return `${base} ${n}`; }

  double(e) { // on a side: add a corner
    if (!this.active || state.tool !== "select") return;
    const w = this.view.toWorld(this.point(e)), pts = this.shapeOf(state.selected), h = state.selected && find(state.selected.id);
    if (!pts || h.kind === "wall") return;
    const g = nearest(pts, w);
    if (g.d > 9 / this.view.scale || this.corner(w) >= 0) return;
    const f = floor(), attached = h.kind === "floor" ? f.exits : f.doors.filter((d) => d.host === h.item.id);
    const places = attached.map((d) => { const [a, b] = edgeOf(pts, d.edge); return onEdge(a, b, d.t, d.width).at; });
    pts.splice(g.edge + 1, 0, this.snap(g.at, e));
    attached.forEach((d, i) => { const q = nearest(pts, places[i]); d.edge = q.edge; d.t = q.t; });
    commit();
  }
  wheel(e) {
    e.preventDefault();
    if (!this.active) return;
    this.view.zoom(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015)), this.point(e));
    this.draw();
  }

  // -- snapping to walls --
  along(pts, g, width) {
    const [a, b] = edgeOf(pts, g.edge), len = dist(a, b), s = Math.round(g.t * len * 2) / 2;
    return clamp(s / len, 0, 1) || 0;
  }
  nearWall(w, width = 1.6, far = false) {
    const f = floor();
    let best = null;
    for (const [list, closed] of [[f.rooms, true], [f.walls, false]]) for (const o of list) {
      const g = nearest(o.points, w, closed);
      if ((!best || g.d < best.d - 1e-6) && (far || g.d < Math.max(0.6, 14 / this.view.scale))) best = { ...g, host: o.id, points: o.points };
    }
    if (!best) return null;
    const [a, b] = edgeOf(best.points, best.edge);
    return { ...best, t: this.along(best.points, best, width), width: Math.min(width, Math.max(0.8, Math.round((dist(a, b) - 0.4) * 10) / 10)) };
  }
  nearOutline(w) {
    const f = floor(), g = nearest(f.outline, w), [a, b] = edgeOf(f.outline, g.edge);
    return g.d < Math.max(1.2, 18 / this.view.scale) ? { ...g, t: this.along(f.outline, g, 2), width: Math.min(2, Math.round((dist(a, b) - 0.2) * 10) / 10) } : null;
  }
  linkFor(p) {
    const v = version();
    if (v.floors.length < 2) return null;
    const lower = state.floor < v.floors.length - 1 ? state.floor : state.floor - 1, esc = state.tool === "escalator";
    return { height: v.floors[lower].height, end: lower === state.floor ? "low" : "high",
      link: { id: newId("s"), name: this.name(esc ? "Escalator" : "Stair", v.links.filter((k) => k.kind === state.tool)), kind: state.tool, shape: "straight",
        state: esc ? "down" : "open", width: esc ? 1 : 1.8, x: p[0], y: p[1], rot: this.rot, lower: v.floors[lower].id } };
  }
  placeLink(p) {
    const l = this.linkFor(p);
    if (!l) { note("Add a second floor first, with “+ Floor above” at the lower left.", "error"); return; }
    version().links.push(l.link);
    commit();
    select(l.link.id, "link");
  }
  preview(w, p) {
    const t = state.tool;
    this.ghost = null;
    if (t === "door") { const g = this.nearWall(w); if (g) { const [a, b] = edgeOf(g.points, g.edge); this.ghost = { strip: onEdge(a, b, g.t, g.width), width: g.width, colour: C.blue }; } }
    else if (t === "exit") { const g = this.nearOutline(w); if (g) { const [a, b] = edgeOf(floor().outline, g.edge); this.ghost = { strip: onEdge(a, b, g.t, g.width), width: g.width, colour: C.exit }; } }
    else if (t === "stair" || t === "escalator") { const l = this.linkFor(p); if (l) this.ghost = { link: l }; }
    else if (t === "select") {
      const c = this.corner(w), h = c >= 0 ? null : this.hit(w);
      this.canvas.style.cursor = c >= 0 ? "nwse-resize" : h && h.kind !== "floor" ? "move" : "grab";
      if (h?.id !== this.hover) this.hover = h?.id; else return;
      this.draw(); return;
    }
    this.canvas.style.cursor = "crosshair";
    this.draw();
  }

  // -- keyboard --
  key(e) {
    if (!this.active) return false;
    const ctrl = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
    if (ctrl && k === "z") { e.shiftKey ? redo() : undo(); return true; }
    if (ctrl && k === "y") { redo(); return true; }
    if (ctrl && k === "d") { this.duplicate(); return true; }
    if (ctrl || e.metaKey) return false;
    if (k === "escape") { if (this.drag) this.cancel(); else if (state.tool !== "select") this.setTool("select"); else select(null); return true; }
    if ((k === "delete" || k === "backspace") && state.selected && state.selected.kind !== "floor") { remove(state.selected.id); return true; }
    if (k === "r" && (state.tool === "stair" || state.tool === "escalator")) { this.rot = (this.rot + 90) % 360; if (this.mouse) { const w = this.view.toWorld(this.mouse); this.preview(w, this.snap(w)); } return true; }
    if (k === "r" && state.selected?.kind === "link") { const l = find(state.selected.id).item; l.rot = (l.rot + 90) % 360; commit(); return true; }
    if (k.startsWith("arrow") && state.selected) return this.nudge(k, e.altKey ? 0.1 : 0.5);
    if (k === "0") { this.fit(); this.draw(); return true; }
    const t = TOOLS.find((x) => x[2].toLowerCase() === k);
    if (t) { this.setTool(t[0]); return true; }
    return false;
  }
  nudge(k, by) {
    const h = find(state.selected.id), dx = k === "arrowleft" ? -by : k === "arrowright" ? by : 0, dy = k === "arrowup" ? -by : k === "arrowdown" ? by : 0;
    const r = (v) => Math.round(v * 100) / 100;
    if (h.kind === "link") { h.item.x = r(h.item.x + dx); h.item.y = r(h.item.y + dy); }
    else if (h.item.points) h.item.points = h.item.points.map(([x, y]) => [r(x + dx), r(y + dy)]);
    else if (h.kind === "door" || h.kind === "exit") {
      const pts = h.kind === "door" ? hostOf(floor(), h.item).points : floor().outline, [a, b] = edgeOf(pts, h.item.edge), len = dist(a, b);
      h.item.t = clamp(h.item.t + (dx * (b[0] - a[0]) + dy * (b[1] - a[1])) / len / len, 0, 1);
    } else return false;
    commit(`nudge${h.item.id}`);
    return true;
  }
  duplicate() {
    const h = state.selected && find(state.selected.id), f = floor();
    if (!h) return;
    if (h.kind === "room" || h.kind === "void") {
      const [x0, , x1] = bounds(h.item.points), dx = x1 - x0, n = { ...copy(h.item), id: newId(h.kind[0]), points: h.item.points.map(([x, y]) => [x + dx, y]) };
      if (h.kind === "room") { n.name = this.name("Shop", f.rooms); f.rooms.push(n); for (const d of f.doors.filter((q) => q.host === h.item.id)) f.doors.push({ ...d, id: newId("d"), host: n.id }); } else f.voids.push(n);
      commit(); select(n.id);
    } else if (h.kind === "link") {
      const n = { ...copy(h.item), id: newId("s"), name: this.name(h.item.kind === "stair" ? "Stair" : "Escalator", version().links), x: h.item.x + 3, y: h.item.y + 3 };
      version().links.push(n); commit(); select(n.id);
    } else note("Only shops, blocked areas and stairs can be copied.");
  }

  // -- drawing --
  draw() {
    if (state.mode !== "plan" && state.mode !== "people") return;
    const v = this.view, ver = version();
    const areas = state.mode === "people" && state.check?.version === ver.id ? Object.fromEntries(state.check.areas.map((a) => [a.id, a.people])) : null;
    drawFloor(v, ver, state.floor, { grid: state.mode === "plan", labels: areas ? "people" : "names", people: areas });
    const c = v.world(), px = 1 / v.scale;
    if (state.mode === "plan") this.issues(c, px);
    if (state.mode !== "plan") return;
    const mark = (id, colour, width) => {
      const h = id && find(id);
      if (!h || (h.kind !== "link" && h.floor !== state.floor)) return;
      c.strokeStyle = colour; c.lineWidth = width * px;
      if (h.kind === "link") trace(c, linkShape(h.item, ver.floors[h.floor].height).footprint);
      else if (h.kind === "door") { const p = doorPlace(floor(), h.item); if (!p) return; trace(c, strip(p.at, p.u, h.item.width, 0.4, 0.4)); }
      else if (h.kind === "exit") { const p = exitPlace(floor(), h.item); if (!p) return; trace(c, strip([p.at[0] + p.out[0] * 0.8, p.at[1] + p.out[1] * 0.8], p.u, h.item.width + 0.3, 1.2, 1.2)); }
      else trace(c, h.kind === "floor" ? h.item.outline : h.item.points, h.kind !== "wall");
      c.stroke();
    };
    if (this.hover && this.hover !== state.selected?.id && this.hover !== floor().id && state.tool === "select") mark(this.hover, "#7fb1d0", 2);
    if (state.selected) {
      mark(state.selected.id, C.blue, 3);
      const pts = this.shapeOf(state.selected);
      for (const q of pts || []) { c.fillStyle = "#fff"; c.strokeStyle = C.blue; c.lineWidth = 2 * px; c.beginPath(); c.rect(q[0] - 4.5 * px, q[1] - 4.5 * px, 9 * px, 9 * px); c.fill(); c.stroke(); }
      if (pts && (this.drag?.type === "corner" || state.selected.kind === "wall")) this.sizes(pts, state.selected.kind !== "wall");
    }
    const g = this.ghost;
    if (g?.link) drawLink(v.world(), g.link, px, true);
    if (g?.strip) { c.globalAlpha = 0.6; c.fillStyle = g.colour; trace(c, strip(g.strip.at, g.strip.u, g.width, 0.45, 0.45)); c.fill(); c.globalAlpha = 1; }
    const d = this.drag;
    if (d?.type === "draw") {
      const pts = state.tool === "wall" ? [d.a, d.b] : [[d.a[0], d.a[1]], [d.b[0], d.a[1]], [d.b[0], d.b[1]], [d.a[0], d.b[1]]];
      const w = v.world(); w.strokeStyle = C.blue; w.lineWidth = state.tool === "wall" ? 0.2 : 2 * px; w.fillStyle = "rgba(11,92,143,.10)";
      trace(w, pts, state.tool !== "wall"); if (state.tool !== "wall") w.fill(); w.stroke();
      this.sizes(pts, state.tool !== "wall", 2);
    }
  }
  sizes(pts, closed, max = 99) {
    const c = this.view.screen(); c.font = '600 12px "Barlow Semi Condensed", sans-serif'; c.textAlign = "center"; c.textBaseline = "middle";
    for (let i = 0; i < Math.min(closed ? pts.length : pts.length - 1, max); i++) {
      const [a, b] = edgeOf(pts, i), len = dist(a, b);
      if (len * this.view.scale < 24) continue;
      const [x, y] = this.view.toScreen([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]), t = `${Math.round(len * 10) / 10} m`, w = c.measureText(t).width + 10;
      c.fillStyle = C.blue; c.beginPath(); c.roundRect(x - w / 2, y - 9, w, 18, 4); c.fill(); c.fillStyle = "#fff"; c.fillText(t, x, y + 0.5);
    }
    this.view.world();
  }
  issues(c, px) {
    const id = floor().id;
    if (state.check?.version !== state.version) return;
    for (const i of state.check.issues) {
      if (i.floor !== id || !i.at) continue;
      const [x, y] = i.at, r = 10 * px;
      c.fillStyle = i.level === "error" ? C.red : C.amber; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill();
      c.strokeStyle = "#fff"; c.lineWidth = 2 * px; c.stroke();
      const s = this.view.screen(), [sx, sy] = this.view.toScreen([x, y]); s.fillStyle = "#fff"; s.font = '600 14px "Barlow", sans-serif'; s.textAlign = "center"; s.textBaseline = "middle"; s.fillText("!", sx, sy + 1); this.view.world();
    }
  }
}

function straight(a, b) { return Math.abs(a[0] - b[0]) > Math.abs(a[1] - b[1]) ? [b[0], a[1]] : [a[0], b[1]]; }
