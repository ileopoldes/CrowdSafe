// Where doors, exits and stairs are on the plan. The same rules as clowdsafe/geometry.py.

export const STAIR_RUN = 1.8;

export const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
export const edgeOf = (pts, i) => [pts[i % pts.length], pts[(i + 1) % pts.length]];

export function onEdge(a, b, t, width) {
  const len = dist(a, b) || 1e-9;
  const u = [(b[0] - a[0]) / len, (b[1] - a[1]) / len];
  const at = width <= len ? Math.min(Math.max(t * len, width / 2), len - width / 2) : len / 2;
  return { at: [a[0] + u[0] * at, a[1] + u[1] * at], u, len };
}

export function strip(at, u, width, back, front) {
  const n = [-u[1], u[0]], w = width / 2;
  return [[-w, -back], [w, -back], [w, front], [-w, front]].map(([a, b]) => [at[0] + u[0] * a + n[0] * b, at[1] + u[1] * a + n[1] * b]);
}

export function area(pts) {
  let a = 0;
  for (let i = 0; i < pts.length; i++) { const [p, q] = edgeOf(pts, i); a += p[0] * q[1] - q[0] * p[1]; }
  return a / 2;
}

export function centre(pts) {
  const a = area(pts);
  if (Math.abs(a) < 1e-6) return pts[0];
  let x = 0, y = 0;
  for (let i = 0; i < pts.length; i++) {
    const [p, q] = edgeOf(pts, i), c = p[0] * q[1] - q[0] * p[1];
    x += (p[0] + q[0]) * c; y += (p[1] + q[1]) * c;
  }
  return [x / (6 * a), y / (6 * a)];
}

export function inside(pts, [x, y]) {
  let yes = false;
  for (let i = 0; i < pts.length; i++) {
    const [a, b] = edgeOf(pts, i);
    if ((a[1] > y) !== (b[1] > y) && x < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0]) yes = !yes;
  }
  return yes;
}

export function bounds(pts) {
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

/** Nearest place on the sides of a shape: {edge, t, at, d} */
export function nearest(pts, p, closed = true) {
  let best = { d: Infinity };
  const n = closed ? pts.length : pts.length - 1;
  for (let i = 0; i < n; i++) {
    const [a, b] = edgeOf(pts, i), len2 = dist(a, b) ** 2 || 1e-9;
    const t = Math.min(Math.max(((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / len2, 0), 1);
    const at = [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])], d = dist(at, p);
    if (d < best.d) best = { edge: i, t, at, d };
  }
  return best;
}

export const isRect = (p) => p.length === 4 && p.every((_, i) => { const [a, b] = edgeOf(p, i); return (a[0] === b[0]) !== (a[1] === b[1]); });

function turn([x, y], link) {
  const r = (link.rot * Math.PI) / 180, c = Math.round(Math.cos(r)), n = Math.round(Math.sin(r));
  return [x * c - y * n + link.x, x * n + y * c + link.y];
}

/** Footprint, openings and walking line of a stair or escalator. */
export function linkShape(link, height) {
  const w = link.width, run = height * STAIR_RUN, box = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map((p) => turn(p, link));
  if (link.shape === "turning") {
    const flight = run / 2, tw = 2 * w + 0.3, tl = flight + w, y0 = -tl / 2, x = (w + 0.3) / 2;
    return {
      footprint: box(-tw / 2, -tl / 2, tw / 2, tl / 2),
      flights: [{ box: box(-x - w / 2, y0, -x + w / 2, y0 + flight), from: turn([-x, y0], link), to: turn([-x, y0 + flight], link) },
        { box: box(x - w / 2, y0, x + w / 2, y0 + flight), from: turn([x, y0 + flight], link), to: turn([x, y0], link) }],
      low: turn([-x, y0], link), high: turn([x, y0], link), size: [tw, tl],
    };
  }
  return {
    footprint: box(-w / 2, -run / 2, w / 2, run / 2),
    flights: [{ box: box(-w / 2, -run / 2, w / 2, run / 2), from: turn([0, -run / 2], link), to: turn([0, run / 2], link) }],
    low: turn([0, -run / 2], link), high: turn([0, run / 2], link), size: [w, run],
  };
}

export const versionOf = (project, id) => project.versions.find((v) => v.id === id) || project.versions[0];
export const lowerIndex = (version, link) => version.floors.findIndex((f) => f.id === link.lower);
/** Stairs that touch a floor, with `end` = "low" (their foot is here) or "high" (their top is here). */
export function linksOn(version, floorIndex) {
  const out = [];
  for (const link of version.links) {
    const i = lowerIndex(version, link);
    if (i === floorIndex) out.push({ link, end: "low", height: version.floors[i].height });
    if (i + 1 === floorIndex && i >= 0) out.push({ link, end: "high", height: version.floors[i].height });
  }
  return out;
}
export const hostOf = (floor, door) => {
  const room = floor.rooms.find((r) => r.id === door.host);
  if (room) return { points: room.points, closed: true, name: room.name };
  const wall = floor.walls.find((w) => w.id === door.host);
  return wall ? { points: wall.points, closed: false, name: "wall" } : null;
};
