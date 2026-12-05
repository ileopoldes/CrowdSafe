// The right-hand side while drawing (Building) and while describing the people (People).
import { h, s, show, whole, hour, plural, ask, note } from "./util.js";
import { state, version, floor, commit, select, find, remove, changed } from "./state.js";
import { area, dist, edgeOf, hostOf, linkShape, lowerIndex } from "./shape.js";

/** A labelled number; `set` gets the new value. Wrong input jumps back to the old value. */
export function number(label, key, value, set, { min = 0, max = 1e6, step = 0.1, unit = "", hint = "", digits = 2, empty = null } = {}) {
  const input = h("input", {
    type: "number", key, min, max, step: "any", value: value === null || value === undefined ? "" : String(Math.round(value * 10 ** digits) / 10 ** digits), placeholder: empty || "",
    onchange: (e) => {
      const t = e.target.value.trim();
      if (t === "" && empty !== null) { set(null); commit(); return; }
      const v = Number(t.replace(",", "."));
      if (t === "" || !Number.isFinite(v) || v < min || v > max) { note(`${label}: choose a number from ${min} to ${whole(max)}.`, "error"); changed(); return; }
      set(Math.round(v * 10 ** digits) / 10 ** digits); commit();
    },
    onkeydown: (e) => { if (e.key === "Enter") e.target.blur(); },
  });
  return h("label", { class: "field" }, h("span", {}, label), h("span", { class: "unit" }, input, unit && h("i", {}, unit)), hint && h("small", {}, hint));
}

export function text(label, key, value, set) {
  return h("label", { class: "field wide" }, h("span", {}, label),
    h("input", { type: "text", key, value, maxlength: "60", onchange: (e) => { const v = e.target.value.trim(); if (v) { set(v); commit(); } else changed(); }, onkeydown: (e) => { if (e.key === "Enter") e.target.blur(); } }));
}

export function choice(label, key, value, options, set) {
  return h("fieldset", { class: "choice" }, label && h("legend", {}, label), h("div", { class: "segments" }, options.map(([v, t]) =>
    h("label", {}, h("input", { type: "radio", name: key, key: `${key}-${v}`, checked: v === value, onchange: () => { set(v); commit(); } }), h("span", {}, t)))));
}

const percent = (label, key, value, set, hint) => number(label, key, value * 100, (v) => set(v / 100), { max: 100, unit: "%", digits: 1, hint });

// -- Building ------------------------------------------------------------------------------------

export function planPanel(root) {
  const hit = state.selected && find(state.selected.id);
  const part = !hit ? overview() : hit.kind === "floor" ? floorPart(hit) : hit.kind === "room" ? roomPart(hit) : hit.kind === "door" ? doorPart(hit)
    : hit.kind === "exit" ? exitPart(hit) : hit.kind === "link" ? linkPart(hit) : otherPart(hit);
  show(root, part, checks());
}

const head = (title, sub) => h("header", { class: "part" }, h("h2", {}, title), sub && h("p", {}, sub));
const bin = (id, what) => h("button", { class: "quiet danger", onclick: () => remove(id) }, `Delete ${what}`);

function overview() {
  const v = version(), shops = v.floors.reduce((n, f) => n + f.rooms.length, 0), r = state.project.rules;
  return h("section", {}, head(v.name, `${plural(v.floors.length, "floor")}, ${plural(shops, "shop")}, ${plural(v.floors.reduce((n, f) => n + f.exits.length, 0), "exit")}, ${plural(v.links.length, "stair or escalator", "stairs and escalators")}`),
    h("p", { class: "help" }, "Click a part of the plan to change it, or choose a tool on the left to draw."),
    text("Name of this version", "vname", v.name, (x) => { v.name = x; }),
    h("h3", {}, "Your limits"),
    h("p", { class: "help" }, "ClowdSafe does not know your building code. Type the smallest widths you accept and it will point out anything narrower."),
    number("Doors at least", "r-door", r.door_min, (x) => { r.door_min = x; }, { unit: "m", max: 10 }),
    number("Exits at least", "r-exit", r.exit_min, (x) => { r.exit_min = x; }, { unit: "m", max: 10 }),
    number("Stairs at least", "r-stair", r.stair_min, (x) => { r.stair_min = x; }, { unit: "m", max: 10 }));
}

function checks() {
  const c = state.check;
  if (!c || c.version !== state.version) return h("section", { class: "checks" }, h("h3", {}, "Checks"), h("p", { class: "help" }, "Checking the plan…"));
  const bad = c.issues.filter((i) => i.level === "error"), warn = c.issues.filter((i) => i.level !== "error");
  const line = (i) => h("li", { class: i.level }, h("button", { disabled: !i.ref, onclick: () => {
    const hit = find(i.ref), at = state.project && version().floors.findIndex((f) => f.id === i.floor);
    if (at >= 0) state.floor = at;
    if (hit) select(i.ref, hit.kind); else changed("floor");
  } }, i.text));
  return h("section", { class: "checks", "aria-live": "polite" }, h("h3", {}, "Checks"),
    !c.issues.length && h("p", { class: "good" }, "Nothing wrong found. This version can run."),
    bad.length > 0 && h("p", { class: "help" }, `${plural(bad.length, "mistake")} to fix before it can run:`), bad.length > 0 && h("ul", {}, bad.map(line)),
    warn.length > 0 && h("p", { class: "help" }, "Worth a look:"), warn.length > 0 && h("ul", {}, warn.map(line)));
}

function floorPart({ item: f, floor: i }) {
  const v = version();
  return h("section", {}, head(f.name, `${whole(Math.abs(area(f.outline)))} m² inside the outside walls`),
    text("Name", "name", f.name, (x) => { f.name = x; }),
    i < v.floors.length - 1 && number("Height to the next floor", "height", f.height, (x) => { f.height = x; }, { unit: "m", min: 2.2, max: 15, hint: "Sets how long the stairs are." }),
    h("p", { class: "help" }, "Drag the white corners to change the outside walls. Double-click a wall to add a corner."),
    h("div", { class: "row" }, v.floors.length > 1 && h("button", { class: "quiet danger", onclick: async () => { if (await ask(`Delete ${f.name}?`, "Its shops, exits and the stairs to it go too. You can still undo this.", "Delete floor")) remove(f.id); } }, "Delete floor")));
}

function roomPart({ item: r, floor: i }) {
  const f = version().floors[i], doors = f.doors.filter((d) => d.host === r.id), a = state.check?.areas.find((x) => x.id === r.id);
  return h("section", {}, head(r.name, `${whole(Math.abs(area(r.points)))} m², ${plural(doors.length, "door")}`),
    text("Name", "name", r.name, (x) => { r.name = x; }),
    choice("Used as", "kind", r.kind, [["shop", "Shop"], ["food", "Food"], ["closed", "No visitors"]], (x) => { r.kind = x; r.draw = x === "food" ? 2.5 : 1; if (x === "closed") r.fixed = null; }),
    r.kind !== "closed" && [
      number("Attraction", "draw", r.draw, (x) => { r.draw = x; }, { max: 20, hint: "1 is an ordinary shop. 2 means twice as many people per square metre." }),
      number("People, if you know", "fixed", r.fixed, (x) => { r.fixed = x; }, { max: 20000, digits: 0, empty: a ? `about ${a.people}` : "worked out", hint: "Leave empty to let ClowdSafe spread the people." })],
    h("p", { class: "help" }, "Drag the corners to resize. Double-click a wall to add a corner. Ctrl+D makes a copy next to it."),
    bin(r.id, "shop"));
}

function doorPart({ item: d, floor: i }) {
  const host = hostOf(version().floors[i], d), [a, b] = edgeOf(host.points, d.edge);
  return h("section", {}, head(`Door of ${host.name}`), number("Clear width", "width", d.width, (x) => { d.width = x; }, { unit: "m", min: 0.4, max: Math.min(30, Math.floor(dist(a, b) * 10) / 10), hint: "What a person can really walk through, without the frame." }),
    h("p", { class: "help" }, "Drag the door along the walls to move it."), bin(d.id, "door"));
}

function exitPart({ item: e }) {
  return h("section", {}, head(e.name, e.open ? "Way out of the building" : "Closed: nobody can use it"),
    text("Name", "name", e.name, (x) => { e.name = x; }),
    number("Clear width", "width", e.width, (x) => { e.width = x; }, { unit: "m", min: 0.4, max: 30 }),
    choice("State", "open", e.open, [[true, "Open"], [false, "Closed"]], (x) => { e.open = x; }),
    choice("Who knows it", "main", e.main, [[true, "Entrance for visitors"], [false, "Emergency exit"]], (x) => { e.main = x; }),
    h("p", { class: "help" }, e.main ? "Every visitor came in through one of the entrances and knows that one." : "Few visitors know an emergency exit. Regulars are more likely to."),
    bin(e.id, "exit"));
}

function linkPart({ item: k }) {
  const v = version(), i = lowerIndex(v, k), s = linkShape(k, v.floors[i].height), esc = k.kind === "escalator";
  return h("section", {}, head(k.name, `${v.floors[i].name} to ${v.floors[i + 1].name}, takes up ${s.size[0].toFixed(1)} × ${s.size[1].toFixed(1)} m`),
    text("Name", "name", k.name, (x) => { k.name = x; }),
    number("Width", "width", k.width, (x) => { k.width = x; }, { unit: "m", min: 0.6, max: 10 }),
    !esc && choice("Shape", "shape", k.shape, [["straight", "Straight"], ["turning", "Turns half-way"]], (x) => { k.shape = x; }),
    esc ? choice("In the evacuation", "state", k.state, [["down", "Runs down"], ["up", "Runs up"], ["stopped", "Stopped"], ["closed", "Closed"]], (x) => { k.state = x; })
      : choice("In the evacuation", "state", k.state, [["open", "Open"], ["closed", "Closed"]], (x) => { k.state = x; }),
    esc && h("p", { class: "help" }, "A running escalator only carries people its own way. A stopped one is used like a stair."),
    h("div", { class: "row" }, h("button", { onclick: () => { k.rot = (k.rot + 90) % 360; commit(); } }, "Turn (R)"), bin(k.id, esc ? "escalator" : "stair")));
}

function otherPart({ kind, item }) {
  const what = kind === "wall" ? "inner wall" : "blocked area";
  return h("section", {}, head(kind === "wall" ? "Inner wall" : "Blocked area", kind === "wall" ? `${dist(...item.points).toFixed(1)} m long` : `${whole(Math.abs(area(item.points)))} m² nobody can walk on`),
    h("p", { class: "help" }, "Drag the ends or corners to change it."), bin(item.id, what));
}

// -- People --------------------------------------------------------------------------------------

export function peoplePanel(root) {
  const p = state.project.people, c = state.check, o = c?.outlook;
  show(root, h("section", {}, head("People inside", "Who is in the building when the alarm goes."),
    choice("Number of people", "mode", p.mode, [["typed", "I know it"], ["predicted", "Predict it"]], (x) => { p.mode = x; }),
    p.mode === "typed" ? number("People in the building", "count", p.count, (x) => { p.count = x; }, { min: 1, max: 20000, digits: 0 }) : [
      h("div", { class: "pair" }, number("Opens", "opens", p.opens, (x) => { p.opens = x; }, { max: 23.5, unit: "h" }), number("Closes", "closes", p.closes, (x) => { if (x > p.opens) p.closes = x; else note("The building must close after it opens.", "error"); }, { max: 24, unit: "h" })),
      number("Visitors on an ordinary day", "visitors", p.visitors, (x) => { p.visitors = x; }, { min: 1, max: 500000, digits: 0 }),
      number("Usual length of a visit", "stay", p.stay_min, (x) => { p.stay_min = x; }, { min: 2, max: 720, unit: "min", digits: 0, hint: "Half of the visitors stay longer than this." }),
      percent("Busy and quiet days differ by", "spread", p.spread, (x) => { p.spread = x; }, "25 % means most days are within a quarter of the ordinary day, some are not."),
      choice("Moment of the alarm", "moment", p.moment, [["busiest", "Busiest time"], ["hour", "At"], ["any", "Any moment"]], (x) => { p.moment = x; }),
      p.moment === "hour" && number("Time of day", "hour", p.hour, (x) => { p.hour = x; }, { max: 24, unit: "h", hint: "17.5 means 17:30." }),
      o && dayChart(o, p), o && h("p", { class: "big" }, `${whole(o.low)} to ${whole(o.high)} people`), o && h("p", { class: "help" }, `Average ${whole(o.mean)}. Nine runs in ten fall in this range. The shape of the day is invented until you have real counts.`)],
    h("h3", {}, "Where they are"),
    percent("In the corridors", "corridor", p.corridor, (x) => { p.corridor = x; }),
    spreadTable(c),
    h("h3", {}, "How they behave"),
    percent("Regular visitors", "regulars", p.regulars, (x) => { p.regulars = x; }, "Regulars know more exits. Others go back the way they came in."),
    number("Reaction to the alarm", "react", p.react_s, (x) => { p.react_s = x; }, { max: 900, unit: "s", digits: 0, hint: "Half of the people have started to leave by then." }),
    choice("People react", "react_spread", p.react_spread, [["alike", "Much alike"], ["typical", "Typically"], ["mixed", "Very differently"]], (x) => { p.react_spread = x; })));
}

function spreadTable(c) {
  if (!c || c.version !== state.version || !c.areas.length) return h("p", { class: "help" }, c && c.version === state.version ? "Fix the plan first, then the people can be spread." : "Working it out…");
  const v = version();
  return h("table", { class: "spread" }, h("thead", {}, h("tr", {}, h("th", {}, "Place"), h("th", { class: "n" }, "People"), h("th", { class: "n" }, "Attraction"))),
    v.floors.map((f) => ({ f, rows: c.areas.filter((a) => a.floor === f.id) })).reverse().map(({ f, rows }) => h("tbody", {},
      h("tr", { class: "sum" }, h("td", {}, f.name), h("td", { class: "n" }, whole(rows.reduce((n, a) => n + a.people, 0))), h("td", { class: "n" }, small(`fd-${f.id}`, f.draw, `Attraction of ${f.name}`, (x) => { f.draw = x; }))),
      rows.map((a) => { const r = f.rooms.find((x) => x.id === a.id); return h("tr", {}, h("td", {}, a.corridor ? "Corridors" : a.name), h("td", { class: "n" }, whole(a.people), r?.fixed !== null && r?.fixed !== undefined && h("abbr", { title: "You typed this number for the shop" }, " ✎")), h("td", { class: "n" }, r ? small(`d-${r.id}`, r.draw, `Attraction of ${r.name}`, (x) => { r.draw = x; }) : "")); }))));
}
const small = (key, value, label, set) => h("input", { type: "number", key, step: "any", min: 0, max: 20, value: String(value), "aria-label": label,
  onchange: (e) => { const x = Number(e.target.value); if (e.target.value !== "" && x >= 0 && x <= 20) { set(Math.round(x * 100) / 100); commit(); } else { note("Attraction: choose a number from 0 to 20.", "error"); changed(); } }, onkeydown: (e) => { if (e.key === "Enter") e.target.blur(); } });


function dayChart(o, p) {
  const W = 300, H = 90, x0 = o.hours[0], x1 = o.hours[o.hours.length - 1], top = Math.max(...o.inside, 1), X = (t) => 4 + ((t - x0) / (x1 - x0 || 1)) * (W - 8), Y = (v) => H - 18 - (v / top) * (H - 30);
  const line = o.hours.map((t, i) => `${i ? "L" : "M"}${X(t).toFixed(1)},${Y(o.inside[i]).toFixed(1)}`).join("");
  const at = p.moment === "busiest" ? o.busiest : p.moment === "hour" ? Math.min(Math.max(p.hour, x0), x1) : null;
  return s("svg", { viewBox: `0 0 ${W} ${H}`, class: "day", role: "img", "aria-label": `People inside over the day, most at ${hour(o.busiest)}` },
    s("path", { d: `${line}L${X(x1)},${H - 18}L${X(x0)},${H - 18}Z`, class: p.moment === "any" ? "fill on" : "fill" }), s("path", { d: line, class: "line" }),
    at !== null && s("line", { x1: X(at), x2: X(at), y1: 6, y2: H - 18, class: "mark" }),
    at !== null && s("text", { x: Math.min(Math.max(X(at), 20), W - 20), y: H - 4, class: "strong" }, hour(at)),
    [x0, x1].map((t, i) => (at === null || Math.abs(X(at) - X(t)) > 45) && s("text", { x: X(t), y: H - 4, style: `text-anchor:${i ? "end" : "start"}` }, hour(Math.round(t)))));
}

