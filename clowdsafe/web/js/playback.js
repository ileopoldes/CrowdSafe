// Plays one simulated run on the plan.
import { C, drawFloor } from "./plan.js";
import { versionOf } from "./shape.js";
import { api } from "./util.js";

const OUT = 255;

/** One finished run: the numbers and the position of everybody twice a second. */
export async function loadRun(job, task) {
  const [r, b] = await Promise.all([api("GET", `/api/jobs/${job}/${task}.json`), api("GET", `/api/jobs/${job}/${task}.bin`)]);
  const result = await r.json(), raw = new Uint8Array(await b.arrayBuffer()), n = result.people, size = 5 * n, floor = [], x = [], y = [];
  for (let f = 0; f < result.frames; f++) {
    const at = f * size;
    floor.push(raw.subarray(at, at + n));
    const xy = new DataView(raw.buffer, raw.byteOffset + at + n, 4 * n), fx = new Float32Array(n), fy = new Float32Array(n);
    for (let i = 0; i < n; i++) { fx[i] = xy.getUint16(2 * i, true) / 100 - result.origin; fy[i] = xy.getUint16(2 * (n + i), true) / 100 - result.origin; }
    x.push(fx); y.push(fy);
  }
  return { result, floor, x, y, n, end: (result.frames - 1) * result.frame_s };
}

/** How many people are on each floor, and out, at time t. Always adds up to everybody. */
export function countAt(run, t, floors) {
  const f = run.floor[Math.min(Math.round(t / run.result.frame_s), run.result.frames - 1)], on = new Array(floors).fill(0);
  let out = 0;
  for (let i = 0; i < run.n; i++) if (f[i] === OUT) out++; else on[f[i]]++;
  return { on, out };
}

export function heatOf(run, floorIndex, level) {
  const k = run.result.levels.indexOf(level) + 2;
  return run.result.floors[floorIndex].crowded.map((r) => [r[0], r[1], r[k]]).filter((r) => r[2] > 0);
}

const HEAT = [[5, "rgba(246,201,69,.55)"], [15, "rgba(240,150,40,.65)"], [45, "rgba(222,86,32,.72)"], [Infinity, "rgba(160,20,30,.8)"]];
export const heatLegend = [["under 5 s", HEAT[0][1]], ["5 to 15 s", HEAT[1][1]], ["15 to 45 s", HEAT[2][1]], ["longer", HEAT[3][1]]];

export function drawRun(view, project, versionId, floorIndex, run, t, { heat = null, people = true, labels = "names" } = {}) {
  const v = versionOf(project, versionId);
  drawFloor(view, v, floorIndex, { labels, heat: run && heat ? (c) => {
    for (const [x, y, sec] of heatOf(run, floorIndex, heat)) { c.fillStyle = HEAT.find((q) => sec < q[0])[1]; c.fillRect(x, y, 1, 1); }
  } : null });
  if (!run || !people) return;
  const step = run.result.frame_s, pos = Math.min(t / step, run.result.frames - 1), a = Math.floor(pos), b = Math.min(a + 1, run.result.frames - 1), u = pos - a;
  const c = view.world(), r = Math.max(0.2, 1.7 / view.scale), back = Math.max(0, a - 3), groups = { wait: [], walk: [], slow: [], stop: [] };
  for (let i = 0; i < run.n; i++) {
    const f = run.floor[a][i];
    if (f !== floorIndex) continue;
    const go = run.floor[b][i] === f;
    const x = go ? run.x[a][i] + (run.x[b][i] - run.x[a][i]) * u : run.x[a][i], y = go ? run.y[a][i] + (run.y[b][i] - run.y[a][i]) * u : run.y[a][i];
    let g = groups.walk;
    if (t * 10 < run.result.start[i]) g = groups.wait;
    else if (a - back >= 2 && run.floor[back][i] === f && t * 10 > run.result.start[i] + 10) {
      const s = Math.hypot(run.x[a][i] - run.x[back][i], run.y[a][i] - run.y[back][i]) / ((a - back) * step) / run.result.speed[i];
      g = s < 0.12 ? groups.stop : s < 0.42 ? groups.slow : g;
    }
    g.push(x, y);
  }
  for (const [k, col] of [["wait", C.wait], ["walk", C.blue], ["slow", C.slow], ["stop", C.stop]]) {
    c.fillStyle = col; c.beginPath();
    for (let i = 0; i < groups[k].length; i += 2) { c.moveTo(groups[k][i] + r, groups[k][i + 1]); c.arc(groups[k][i], groups[k][i + 1], r, 0, 6.283); }
    c.fill();
  }
}

/** The clock shared by one or two canvases. */
export class Player {
  constructor(onTick) { this.t = 0; this.end = 0; this.speed = 8; this.playing = false; this.onTick = onTick; this.last = 0; this.frame = 0; }
  load(end) { this.end = end; this.t = Math.min(this.t, end); }
  toggle() { this.playing ? this.pause() : this.play(); }
  play() {
    if (!this.end) return;
    if (this.t >= this.end) this.t = 0;
    this.playing = true; this.last = performance.now();
    const step = (now) => {
      if (!this.playing) return;
      this.t += (Math.min(now - this.last, 100) / 1000) * this.speed; this.last = now;
      if (this.t >= this.end) { this.t = this.end; this.playing = false; }
      this.onTick();
      if (this.playing) this.frame = requestAnimationFrame(step);
    };
    cancelAnimationFrame(this.frame); this.frame = requestAnimationFrame(step); this.onTick();
  }
  pause() { this.playing = false; cancelAnimationFrame(this.frame); this.onTick(); }
  seek(t) { this.t = Math.min(Math.max(t, 0), this.end); this.onTick(); }
}
