// Draws one floor on a canvas. Used by the editor, the playback, the comparison and the report.
import { edgeOf, onEdge, strip, area, centre, bounds, linkShape, linksOn, hostOf } from "./shape.js";

export const C = {
  ground: "#dfe5e9", floor: "#ffffff", ink: "#16202a", shop: "#edf1f4", food: "#f6edda", shut: "#d3dae0", blocked: "#c3ccd3",
  exit: "#00824a", shutExit: "#b3392a", stair: "#f7f9fa", blue: "#0b5c8f", amber: "#d98a00", red: "#c2321f", muted: "#5d6b78", wait: "#93a0ab",
  slow: "#e07b00", stop: "#c2321f",
};

export class View {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.scale = 10; this.x = 0; this.y = 0; this.w = 0; this.h = 0; this.dpr = 1;
  }
  resize() {
    const r = this.canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const w = Math.max(1, Math.round(r.width)), h = Math.max(1, Math.round(r.height));
    if (w === this.w && h === this.h && dpr === this.dpr) return false;
    if (this.w > 1) { this.x += (this.w - w) / 2 / this.scale; this.y += (this.h - h) / 2 / this.scale; } // keep the middle in the middle
    this.w = w; this.h = h; this.dpr = dpr;
    this.canvas.width = Math.round(w * dpr); this.canvas.height = Math.round(h * dpr);
    return true;
  }
  fit(points, pad = 56, bottom = 0) {
    const [x0, y0, x1, y1] = bounds(points);
    this.scale = Math.max(0.5, Math.min((this.w - 2 * pad) / Math.max(x1 - x0, 1), (this.h - 2 * pad - bottom) / Math.max(y1 - y0, 1), 60));
    this.x = (x0 + x1) / 2 - this.w / 2 / this.scale;
    this.y = (y0 + y1) / 2 - (this.h - bottom) / 2 / this.scale;
  }
  toWorld([px, py]) { return [px / this.scale + this.x, py / this.scale + this.y]; }
  toScreen([x, y]) { return [(x - this.x) * this.scale, (y - this.y) * this.scale]; }
  zoom(factor, at) {
    const before = this.toWorld(at);
    this.scale = Math.min(Math.max(this.scale * factor, 1.5), 160);
    this.x = before[0] - at[0] / this.scale; this.y = before[1] - at[1] / this.scale;
  }
  start() {
    const c = this.ctx;
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    c.fillStyle = C.ground;
    c.fillRect(0, 0, this.w, this.h);
    c.setTransform(this.dpr * this.scale, 0, 0, this.dpr * this.scale, -this.x * this.scale * this.dpr, -this.y * this.scale * this.dpr);
    return c;
  }
  screen() { this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); return this.ctx; }
  world() { this.ctx.setTransform(this.dpr * this.scale, 0, 0, this.dpr * this.scale, -this.x * this.scale * this.dpr, -this.y * this.scale * this.dpr); return this.ctx; }
}

export function trace(c, pts, close = true) {
  c.beginPath();
  pts.forEach((p, i) => (i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1])));
  if (close) c.closePath();
}

function hatch(c, pts, step, colour, px) {
  const [x0, y0, x1, y1] = bounds(pts);
  c.save(); trace(c, pts); c.clip();
  c.beginPath(); c.strokeStyle = colour; c.lineWidth = px;
  for (let d = x0 - (y1 - y0); d < x1; d += step) { c.moveTo(d, y1); c.lineTo(d + (y1 - y0), y0); }
  c.stroke(); c.restore();
}

/**
 * options: {grid, labels: "names"|"people"|"none", people: {areaId: n}, heat(c), plain}
 */
export function drawFloor(view, version, index, options = {}) {
  const c = view.start(), floor = version.floors[index], px = 1 / view.scale;
  if (!floor) return;
  c.lineJoin = "miter"; c.lineCap = "butt";
  trace(c, floor.outline); c.fillStyle = C.floor; c.fill();
  if (options.grid && view.scale > 5) grid(c, view, floor.outline, px);
  for (const r of floor.rooms) {
    trace(c, r.points);
    c.fillStyle = r.kind === "food" ? C.food : r.kind === "closed" ? C.shut : C.shop;
    c.fill();
    if (r.kind === "closed") hatch(c, r.points, 1, "#b9c3cb", px);
  }
  for (const v of floor.voids) { trace(c, v.points); c.fillStyle = C.blocked; c.fill(); hatch(c, v.points, 1.4, "#aab6bf", px); }
  if (options.heat) options.heat(c);
  // walls
  c.strokeStyle = C.ink; c.lineWidth = 0.2;
  for (const r of floor.rooms) { trace(c, r.points); c.stroke(); }
  for (const w of floor.walls) { trace(c, w.points, false); c.lineCap = "square"; c.stroke(); c.lineCap = "butt"; }
  // outside wall: drawn on its outer side, thicker
  c.lineWidth = 0.45; trace(c, floor.outline); c.stroke();
  for (const d of floor.doors) drawDoor(c, floor, d);
  for (const l of linksOn(version, index)) drawLink(c, l, px);
  for (const e of floor.exits) drawExit(c, floor, e);
  if (options.labels !== "none") labels(view, version, index, options);
}

function grid(c, view, outline, px) {
  const [x0, y0, x1, y1] = bounds(outline);
  c.save(); trace(c, outline); c.clip();
  for (const [step, col] of view.scale > 14 ? [[1, "#eef2f4"], [5, "#dde4e9"]] : [[5, "#e6ebef"]]) {
    c.beginPath(); c.strokeStyle = col; c.lineWidth = px;
    for (let x = Math.ceil(x0 / step) * step; x <= x1; x += step) { c.moveTo(x, y0); c.lineTo(x, y1); }
    for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) { c.moveTo(x0, y); c.lineTo(x1, y); }
    c.stroke();
  }
  c.restore();
}

export function doorPlace(floor, d) {
  const host = hostOf(floor, d);
  if (!host || d.edge >= host.points.length) return null;
  const [a, b] = edgeOf(host.points, d.edge);
  return onEdge(a, b, d.t, d.width);
}

function drawDoor(c, floor, d) {
  const p = doorPlace(floor, d);
  if (!p) return;
  const w = Math.min(d.width, p.len);
  trace(c, strip(p.at, p.u, w, 0.16, 0.16)); c.fillStyle = C.floor; c.fill();
  c.strokeStyle = C.ink; c.lineWidth = 0.07;
  c.beginPath();
  for (const s of [-1, 1]) { // door frame
    const x = p.at[0] + (p.u[0] * w * s) / 2, y = p.at[1] + (p.u[1] * w * s) / 2;
    c.moveTo(x - p.u[1] * 0.28, y + p.u[0] * 0.28); c.lineTo(x + p.u[1] * 0.28, y - p.u[0] * 0.28);
  }
  c.stroke();
}

export function exitPlace(floor, e) {
  if (e.edge >= floor.outline.length) return null;
  const [a, b] = edgeOf(floor.outline, e.edge), p = onEdge(a, b, e.t, e.width);
  const s = area(floor.outline) > 0 ? 1 : -1; // outwards
  p.out = [p.u[1] * s, -p.u[0] * s];
  return p;
}

function drawExit(c, floor, e) {
  const p = exitPlace(floor, e);
  if (!p) return;
  const w = Math.min(e.width, p.len), [ox, oy] = p.out, col = e.open ? C.exit : C.shutExit;
  trace(c, strip(p.at, p.u, w, 0.3, 0.3)); c.fillStyle = e.open ? C.floor : C.shutExit; c.fill();
  const at = (a, b) => [p.at[0] + p.u[0] * a + ox * b, p.at[1] + p.u[1] * a + oy * b];
  trace(c, [at(-w / 2, 0.35), at(w / 2, 0.35), at(w / 2, 1.75), at(-w / 2, 1.75)]); c.fillStyle = col; c.fill();
  c.strokeStyle = "#fff"; c.lineWidth = 0.16; c.lineCap = "round"; c.lineJoin = "round";
  c.beginPath();
  if (e.open) {
    c.moveTo(...at(0, 0.6)); c.lineTo(...at(0, 1.45)); c.moveTo(...at(-0.32, 1.12)); c.lineTo(...at(0, 1.45)); c.lineTo(...at(0.32, 1.12));
  } else { c.moveTo(...at(-0.35, 0.7)); c.lineTo(...at(0.35, 1.4)); c.moveTo(...at(0.35, 0.7)); c.lineTo(...at(-0.35, 1.4)); }
  c.stroke(); c.lineCap = "butt"; c.lineJoin = "miter";
}

export function drawLink(c, { link, end, height }, px, ghost = false) {
  const g = linkShape(link, height), closed = link.state === "closed", esc = link.kind === "escalator";
  c.save();
  if (ghost) c.globalAlpha = 0.55;
  trace(c, g.footprint); c.fillStyle = closed ? C.shut : C.stair; c.fill();
  for (const f of g.flights) {
    const n = Math.max(2, Math.round(Math.hypot(f.to[0] - f.from[0], f.to[1] - f.from[1]) / (esc ? 0.45 : 0.36)));
    const u = [(f.to[0] - f.from[0]) / n, (f.to[1] - f.from[1]) / n], len = Math.hypot(...u), w = link.width / 2, nx = (-u[1] / len) * w, ny = (u[0] / len) * w;
    c.beginPath(); c.strokeStyle = esc ? "#8fa3b3" : "#a9b5bf"; c.lineWidth = Math.max(px, 0.035);
    for (let i = 1; i < n; i++) { const x = f.from[0] + u[0] * i, y = f.from[1] + u[1] * i; c.moveTo(x + nx, y + ny); c.lineTo(x - nx, y - ny); }
    c.stroke();
  }
  c.strokeStyle = esc ? C.blue : C.ink; c.lineWidth = 0.16; trace(c, g.footprint); c.stroke();
  // opening on this floor
  const door = end === "low" ? g.low : g.high, other = end === "low" ? g.flights[0].to : g.flights[g.flights.length - 1].from;
  const d = Math.hypot(other[0] - door[0], other[1] - door[1]), u = [(other[0] - door[0]) / d, (other[1] - door[1]) / d], w = link.width / 2 - 0.08;
  c.strokeStyle = closed ? C.shut : C.stair; c.lineWidth = 0.26; c.beginPath();
  c.moveTo(door[0] - u[1] * w, door[1] + u[0] * w); c.lineTo(door[0] + u[1] * w, door[1] - u[0] * w); c.stroke();
  // arrow: the way people can go
  if (!closed) {
    const down = link.state !== "up", leaving = end === "high" ? down : link.state !== "down" && !down;
    const a = [door[0] + u[0] * 0.7, door[1] + u[1] * 0.7], b = [door[0] + u[0] * 2.6, door[1] + u[1] * 2.6];
    const [p, q] = leaving ? [a, b] : [b, a], s = leaving ? 1 : -1;
    c.strokeStyle = esc ? C.blue : C.muted; c.lineWidth = 0.14; c.lineCap = "round"; c.beginPath();
    c.moveTo(...p); c.lineTo(...q);
    c.moveTo(q[0] - s * u[0] * 0.45 - u[1] * 0.3, q[1] - s * u[1] * 0.45 + u[0] * 0.3); c.lineTo(...q);
    c.lineTo(q[0] - s * u[0] * 0.45 + u[1] * 0.3, q[1] - s * u[1] * 0.45 - u[0] * 0.3); c.stroke();
  } else {
    c.strokeStyle = C.red; c.lineWidth = 0.14; const f = g.footprint; c.beginPath(); c.moveTo(...f[0]); c.lineTo(...f[2]); c.moveTo(...f[1]); c.lineTo(...f[3]); c.stroke();
  }
  c.restore();
}

const FONT = (size, weight = 500) => `${weight} ${size}px "Barlow Semi Condensed", "Arial Narrow", sans-serif`;

function fitText(c, text, max) {
  if (c.measureText(text).width <= max) return text;
  for (let n = text.length - 1; n > 2; n--) { const t = text.slice(0, n).trimEnd() + "…"; if (c.measureText(t).width <= max) return t; }
  return "";
}

function labels(view, version, index, options) {
  const c = view.screen(), floor = version.floors[index];
  c.textAlign = "center"; c.textBaseline = "middle";
  for (const r of floor.rooms) {
    const [x0, y0, x1, y1] = bounds(r.points), w = (x1 - x0) * view.scale - 10, hgt = (y1 - y0) * view.scale, [x, y] = view.toScreen(centre(r.points));
    const size = Math.min(15, Math.max(11, view.scale * 1.15));
    c.font = FONT(size); c.fillStyle = r.kind === "closed" ? C.muted : C.ink;
    const n = options.labels === "people" && options.people ? options.people[r.id] : undefined;
    const two = n !== undefined && hgt > 34, t = fitText(c, r.name, w);
    if (t && hgt > 14) c.fillText(t, x, two ? y - size * 0.6 : y);
    if (two) { c.font = FONT(size, 600); c.fillStyle = C.blue; c.fillText(String(n), x, y + size * 0.65); }
  }
  if (options.labels === "people" && options.people) {
    const n = options.people[`corridor_${floor.id}`];
    if (n !== undefined) pill(c, view.toScreen([bounds(floor.outline)[0], bounds(floor.outline)[1]]), `Corridors: ${n}`, C.blue, "left", -22);
  }
  c.font = FONT(12, 600);
  for (const e of floor.exits) {
    const p = exitPlace(floor, e);
    if (!p) continue;
    const [x, y] = view.toScreen([p.at[0] + p.out[0] * 2.1, p.at[1] + p.out[1] * 2.1]);
    c.fillStyle = e.open ? C.exit : C.shutExit;
    const side = Math.abs(p.out[0]) > Math.abs(p.out[1]);
    if (side) { // beside the building: write along the wall so that it never runs off the screen
      c.save(); c.translate(x + Math.sign(p.out[0]) * 8, y); c.rotate(p.out[0] > 0 ? Math.PI / 2 : -Math.PI / 2); c.fillText(e.open ? e.name : `${e.name} (closed)`, 0, 0); c.restore();
    } else c.fillText(e.open ? e.name : `${e.name} (closed)`, x, y + Math.sign(p.out[1]) * 8);
  }
}

export function pill(c, [x, y], text, colour, align = "center", dy = 0) {
  c.font = FONT(13, 600);
  const w = c.measureText(text).width + 14, left = align === "left" ? x : x - w / 2;
  c.fillStyle = colour; c.beginPath(); c.roundRect(left, y + dy - 10, w, 20, 4); c.fill();
  c.fillStyle = "#fff"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(text, left + w / 2, y + dy + 0.5);
}
