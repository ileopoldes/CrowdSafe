// Charts as plain SVG, shared by the results screen and the report.
import { s, clock, whole } from "./util.js";

export const LINE = ["#0b5c8f", "#b35c00"];

/** Share of people out over time: the band spans all runs, the line is the middle one. */
export function curve(series, { W = 320, H = 170, now = null } = {}) {
  const end = Math.max(...series.map((q) => q.curve[q.curve.length - 1][0]), 60), L = 34, R = 10, T = 10, B = 24;
  const X = (t) => L + (t / end) * (W - L - R), Y = (v) => H - B - v * (H - T - B), step = [30, 60, 120, 300, 600, 1200].find((x) => end / x <= 5) || 1800;
  const ticks = []; for (let t = 0; t <= end; t += step) ticks.push(t);
  return s("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": "Share of people out of the building over time" },
    [0, 0.5, 0.95, 1].map((v) => [s("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: "grid" }), v !== 1 && s("text", { x: L - 5, y: Y(v) + 4, class: "end" }, `${v * 100}%`)]),
    ticks.map((t) => s("text", { x: X(t), y: H - 8, class: "mid" }, clock(t))),
    series.map((q, i) => {
      const up = q.curve.map((p) => `${X(Math.min(p[0], end)).toFixed(1)},${Y(p[3]).toFixed(1)}`), low = q.curve.map((p) => `${X(Math.min(p[0], end)).toFixed(1)},${Y(p[1]).toFixed(1)}`).reverse();
      return [s("polygon", { points: [...up, ...low].join(" "), fill: LINE[i], opacity: 0.16 }), s("polyline", { points: q.curve.map((p) => `${X(Math.min(p[0], end)).toFixed(1)},${Y(p[2]).toFixed(1)}`).join(" "), fill: "none", stroke: LINE[i], "stroke-width": 2 })];
    }),
    s("line", { x1: X(now || 0), x2: X(now || 0), y1: T, y2: H - B, class: "now", "data-x0": L, "data-w": W - L - R, "data-end": end, style: now === null ? "display:none" : "" }));
}

export function moveNow(svg, t) {
  const l = svg?.querySelector(".now");
  if (!l) return;
  const x = Number(l.dataset.x0) + (Math.min(t, Number(l.dataset.end)) / Number(l.dataset.end)) * Number(l.dataset.w);
  l.setAttribute("x1", x); l.setAttribute("x2", x); l.style.display = "";
}

export const people = (r) => (r.low === r.high ? whole(r.low) : `${whole(r.low)} to ${whole(r.high)}`);
