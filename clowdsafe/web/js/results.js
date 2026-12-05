// Starting calculations, following them, and showing what came out.
import { h, show, get, post, api, clock, range, whole, plural, note } from "./util.js";
import { state, changed, flush } from "./state.js";
import { versionOf } from "./shape.js";
import { loadRun, countAt, heatLegend, Player, drawRun } from "./playback.js";
import { curve, moveNow, people, LINE } from "./charts.js";

export const watch = { runs: {}, pick: 0, heat: null, showPeople: true, loading: false, error: null };
export let player;
export function makePlayer(onTick) { player = new Player(onTick); return player; }

let poll = null, history_ = [], loadNo = 0;

// -- starting and following ----------------------------------------------------------------------

export async function start(versions, runs) {
  await flush();
  try {
    const job = await post("/api/jobs", { project: state.project, versions, runs });
    await openJob(job.id);
  } catch (e) { note(e.message, "error"); return false; }
  return true;
}

export async function openJob(id) {
  const job = await get(`/api/jobs/${id}`);
  if (job.kind === "bottleneck") { if (job.of) return openJob(job.of); return null; }
  state.jobProject = await get(`/api/jobs/${id}/project`);
  state.job = job; state.report = null; state.bottleneck = null; state.mode = "results"; state.floor = Math.min(state.floor, versionOf(state.jobProject, job.versions[0]).floors.length - 1);
  watch.runs = {}; watch.pick = 0; watch.error = null; player.pause(); player.t = 0; player.end = 0;
  changed("results"); follow();
  const known = (await get(`/api/jobs?project=${state.jobProject.id}`)).find((j) => j.kind === "bottleneck" && j.of === id && j.status !== "cancelled");
  if (known && state.job?.id === id) { state.bottleneck = { job: await get(`/api/jobs/${known.id}`), report: null }; follow(); }
}

const count = (job) => job.tasks.filter((t) => t.status === "done").length;

async function follow() {
  clearTimeout(poll);
  const job = state.job, no = job?.id;
  if (!job) return;
  try {
    const before = state.report ? state.report.done : -1, j = job.status === "running" || !state.report ? await get(`/api/jobs/${job.id}`) : job;
    if (state.job?.id !== no) return;
    state.job = j;
    const done = count(j);
    if (done !== before || j.status !== state.report?.status) {
      const r = await get(`/api/jobs/${j.id}/report`);
      if (state.job?.id !== no) return;
      state.report = { ...r, done, status: j.status };
      if (done && !Object.keys(watch.runs).length) pick(best(j));
    }
    const b = state.bottleneck;
    if (b && (b.job.status === "running" || !b.report)) {
      b.job = await get(`/api/jobs/${b.job.id}`);
      if (b.job.status !== "running") b.report = await get(`/api/jobs/${b.job.id}/report`);
    }
    changed("progress");
    if (j.status === "running" || (b && b.job.status === "running")) poll = setTimeout(follow, 500);
  } catch (e) { if (e.status === 0) { poll = setTimeout(follow, 3000); note(e.message, "error"); } else note(e.message, "error"); }
}

export async function cancel(id) { await api("DELETE", `/api/jobs/${id}`); follow(); }

async function testBottlenecks() {
  try { state.bottleneck = { job: await post(`/api/jobs/${state.job.id}/bottlenecks`, { version: state.job.versions[0] }), report: null }; changed("progress"); follow(); } catch (e) { note(e.message, "error"); }
}

// -- which run to watch --------------------------------------------------------------------------

/** First run number that is finished for every version shown. */
function best(job) {
  for (let i = 0; i < job.runs; i++) if (job.versions.every((v) => taskOf(job, v, i) >= 0)) return i;
  return null;
}
const taskOf = (job, v, run) => job.tasks.findIndex((t) => t.version === v && t.run === run && t.status === "done");

export async function pick(run) {
  if (run === null || !state.job) return;
  const no = ++loadNo, job = state.job;
  watch.loading = true; watch.error = null; changed("playbar");
  try {
    const got = {};
    await Promise.all(job.versions.map(async (v) => { const t = taskOf(job, v, run); if (t >= 0) got[v] = await loadRun(job.id, t); }));
    if (no !== loadNo) return;
    watch.runs = got; watch.pick = run;
    player.load(Math.max(0, ...Object.values(got).map((r) => r.end)));
  } catch (e) { watch.error = e.message; note(e.message, "error"); }
  if (no === loadNo) { watch.loading = false; changed("playbar"); player.onTick(); }
}

export function drawResults(views) {
  const job = state.job;
  if (!job) return;
  job.versions.forEach((v, i) => views[i] && drawRun(views[i], state.jobProject, v, state.floor, watch.runs[v], player.t, { heat: watch.heat, people: watch.showPeople }));
}

export function counts(v) {
  const run = watch.runs[v];
  return run ? countAt(run, player.t, versionOf(state.jobProject, v).floors.length) : null;
}

// -- the panel -----------------------------------------------------------------------------------

export async function refreshHistory() { history_ = (await get(`/api/jobs?project=${state.project.id}`)).filter((j) => j.kind === "run"); }

const sameBuilding = () => { const strip = (p) => JSON.stringify({ v: p.versions.filter((v) => state.job.versions.includes(v.id)).map(({ name, ...r }) => r), p: p.people }); return strip(state.project) === strip(state.jobProject); };

export function resultsPanel(root, ui) {
  const job = state.job, rep = state.report;
  if (!job) { show(root, h("section", {}, h("header", { class: "part" }, h("h2", {}, "No results yet"), h("p", {}, "Press Run to simulate an evacuation of this building.")), h("button", { class: "primary", onclick: ui.run }, "Run…")), earlier()); return; }
  const names = job.versions.map((v) => versionOf(state.jobProject, v).name), two = job.versions.length === 2;
  const stats = rep ? job.versions.map((v) => rep.versions[v]) : [];
  const ready = stats.length && stats.every((x) => x?.most_out_s);
  show(root,
    progress(job),
    job.status === "failed" && h("section", {}, h("p", { class: "bad" }, `The calculation did not work: ${job.tasks.find((t) => t.error)?.error || "unknown reason"}`)),
    !sameBuilding() && h("p", { class: "banner" }, "The building or its people have changed since this calculation. You are looking at the earlier state. ", h("button", { class: "link", onclick: ui.run }, "Run again")),
    stats.some((x) => x?.failed) && h("p", { class: "banner warn" }, stats.map((x, i) => x?.failed ? `${two ? names[i] + ": " : ""}${x.failed} of ${plural(x.runs, "run")} got stuck and ${x.failed === 1 ? "is" : "are"} left out. ${x.reasons[0]} ` : "")),
    ready && (two ? versus(names, stats, rep.compare) : headline(stats[0], job)),
    ready && h("section", {}, h("h3", {}, "People out over time"), two && h("p", { class: "key" }, names.map((n, i) => h("span", {}, h("i", { style: { background: LINE[i] } }), n))),
      curve(stats.map((x) => ({ curve: x.curve })), { now: player.t }), stats[0].most_out_s.runs > 1 && h("p", { class: "help" }, "The line is the middle run, the band covers all runs.")),
    ready && floorsTable(names, stats, two),
    ready && ways(names, stats, two),
    ready && !two && bottlenecks(stats[0], job),
    ready && crowding(),
    ready && h("section", {}, h("a", { class: "button", href: `/report?job=${job.id}`, target: "_blank", rel: "noopener" }, "Open the report"), h("p", { class: "help" }, "One page to print or hand over, with everything this result rests on.")),
    ready && basis(), earlier());
}

function progress(job) {
  if (job.status === "cancelled") return h("p", { class: "banner" }, `Cancelled after ${count(job)} of ${plural(job.tasks.length, "run")}.`);
  if (job.status !== "running") return null;
  const share = job.tasks.reduce((n, t) => n + (t.status === "done" || t.status === "error" ? 1 : t.progress ? (t.progress[1] / t.progress[2]) * 0.95 : 0), 0) / job.tasks.length;
  return h("section", { class: "progress", "aria-live": "polite" }, h("div", { class: "row" }, h("strong", {}, `${count(job)} of ${plural(job.tasks.length, "run")} finished`), h("button", { onclick: () => cancel(job.id) }, "Cancel")),
    h("progress", { max: 1, value: share, "aria-label": "Progress" }), h("p", { class: "help" }, count(job) ? "Numbers below use the runs finished so far." : "The first result appears as soon as one run is finished."));
}

function headline(x, job) {
  const n = x.most_out_s.runs, one = n === 1;
  return h("section", { class: "headline" }, h("h2", {}, "95 % of the people are out after"), h("p", { class: "huge" }, range(x.most_out_s)),
    h("p", {}, one ? "In a single run. Another run would give another time: run it 10 times to see the range." : `In ${plural(n, "run")} with different random people. The middle run took ${clock(x.most_out_s.middle)}.`),
    h("dl", {}, h("dt", {}, "Everybody out"), h("dd", {}, range(x.all_out_s)), h("dt", {}, "Half of them out"), h("dd", {}, range(x.half_out_s)), h("dt", {}, "People inside"), h("dd", {}, people(x.people))),
    h("p", { class: "help" }, "“Everybody” depends on the few who react last, so 95 % is the steadier number to compare."));
}

function versus(names, stats, cmp) {
  const d = cmp?.most_out_s, clear = d && d.margin_s !== null && Math.abs(d.difference_s) > d.margin_s;
  const say = !d ? "" : cmp.runs < 3 ? "Run it at least 3 times to compare the versions." : !clear ? `No clear difference: ${names[1]} is ${Math.abs(d.difference_s).toFixed(0)} s ${d.difference_s < 0 ? "faster" : "slower"}, give or take ${d.margin_s.toFixed(0)} s.`
    : `${names[1]} gets 95 % of the people out ${Math.abs(d.difference_s).toFixed(0)} s ${d.difference_s < 0 ? "sooner" : "later"} (give or take ${d.margin_s.toFixed(0)} s). It was faster in ${d.b_faster_in} of ${cmp.runs} runs.`;
  const row = (t, f) => h("tr", {}, h("th", { scope: "row" }, t), stats.map((x) => h("td", { class: "n" }, f(x))));
  return h("section", { class: "headline" }, h("h2", {}, "Comparison"), h("p", { class: "verdict" }, say),
    h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, ""), names.map((n, i) => h("th", { class: "n", style: { color: LINE[i] } }, n)))), h("tbody", {}, row("95 % out", (x) => range(x.most_out_s)), row("Everybody out", (x) => range(x.all_out_s)), row("Half out", (x) => range(x.half_out_s)), row("People inside", (x) => people(x.people)))),
    h("p", { class: "help" }, "Both versions were run with the same random people, so differences come from the building."));
}

function floorsTable(names, stats, two) {
  const ids = [...new Set(stats.flatMap((x) => x.floors.map((f) => f.id)))].reverse(), of = (x, id) => x.floors.find((q) => q.id === id);
  const tell = (f) => (!f ? "–" : f.people.high === 0 && f.clear_s.high === 0 ? "nobody there" : range(f.clear_s));
  const careful = (f) => (f && f.clear_with_margin_s.high > f.clear_s.high ? clock(f.clear_with_margin_s.high) : "");
  const margin = stats.some((x) => x.floors.some(careful));
  return h("section", {}, h("h3", {}, "When each floor is empty"), h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Floor"), two ? names.map((n) => h("th", { class: "n" }, n)) : [h("th", { class: "n" }, "Empty after"), margin && h("th", { class: "n" }, "Plan for")])),
    h("tbody", {}, ids.map((id) => h("tr", {}, h("td", {}, stats.map((x) => of(x, id)?.name).find(Boolean)), stats.map((x) => h("td", { class: "n" }, tell(of(x, id)))), !two && margin && h("td", { class: "n" }, careful(of(stats[0], id))))))),
    margin && !two && h("p", { class: "help" }, `“Plan for” adds ${Math.round((state.about?.floor_margin || 0) * 100)} % to floors that empty over stairs: in our tests such floors came out up to that much too fast.`));
}

function ways(names, stats, two) {
  const rows = stats[0].passages.filter((p) => p.kind !== "door"), all = (k, ref) => stats.map((x) => x.passages.find((p) => p.ref === ref && p.kind === k));
  const extra = two ? stats[1].passages.filter((p) => p.kind !== "door" && !rows.some((r) => r.ref === p.ref && r.kind === p.kind)) : [];
  const table = (kind, title) => { const list = [...rows, ...extra].filter((p) => p.kind === kind); return list.length > 0 && [h("thead", {}, h("tr", {}, h("th", {}, title), two ? names.map((n) => h("th", { class: "n" }, n)) : [h("th", { class: "n" }, "People"), h("th", { class: "n" }, "Longest queue")])),
    h("tbody", {}, list.map((p) => h("tr", {}, h("td", {}, p.name, " ", h("small", {}, `${p.width} m`)), two ? all(kind, p.ref).map((q) => h("td", { class: "n" }, q ? people(q.people) : "–")) : [h("td", { class: "n" }, people(p.people)), h("td", { class: "n" }, people(p.longest_queue))])))]; };
  return h("section", {}, h("h3", {}, "Exits and stairs used"), h("table", {}, table("exit", "Exit"), table("link", "Stair or escalator")));
}

const kinds = { door: "door", exit: "exit", link: "stair or escalator" };
function bottlenecks(x, job) {
  const b = state.bottleneck, top = x.passages.filter((p) => p.share_of_time_lost >= 0.05).sort((p, q) => q.time_lost_s - p.time_lost_s).slice(0, 4);
  let body;
  if (b?.job.status === "running") {
    const n = b.job.tasks.length;
    body = [h("div", { class: "row" }, h("strong", {}, `Testing: ${count(b.job)} of ${plural(n, "run")} finished`), h("button", { onclick: () => cancel(b.job.id) }, "Cancel")), h("progress", { max: n, value: count(b.job), "aria-label": "Progress of the test" })];
  } else if (b?.report && b.job.status === "done") {
    body = [h("ul", { class: "verdicts" }, b.report.bottlenecks.map((q) => h("li", { class: q.answer }, h("strong", {}, q.name), " ", q.answer === "bottleneck" ? `is a bottleneck. At ${q.new_width} m instead of ${q.width} m, 95 % of the people are out ${q.saves_s.toFixed(0)} s sooner (give or take ${q.margin_s.toFixed(0)} s).`
      : q.answer === "not" ? `is not a bottleneck. Widening it to ${q.new_width} m makes no clear difference (${q.saves_s > 0 ? "−" : "+"}${Math.abs(q.saves_s).toFixed(0)} s, give or take ${q.margin_s.toFixed(0)} s).` : "could not be judged: too few runs finished.")),
      b.job.blocked.map((q) => h("li", { class: "unknown" }, h("strong", {}, q.name), ` could not be tested: there is no room to widen it to ${q.new_width} m.`))),
      b.report.bottlenecks.length > 0 && b.report.bottlenecks.every((q) => q.answer === "not") && h("p", {}, "None of these decides how long it takes. In this case it is mostly how fast people react and how far they have to walk."),
      h("p", { class: "help" }, `Each was made half as wide again and run ${b.job.runs} times with the same people.`)];
  } else {
    body = [h("p", {}, top.length ? "People lose most time in front of:" : "Nobody lost much time anywhere."), h("ul", { class: "plain" }, top.map((p) => h("li", {}, p.name, h("b", {}, `${Math.round(p.share_of_time_lost * 100)} % of all waiting`)))),
      top.length > 0 && h("p", { class: "help" }, "A queue alone does not prove a bottleneck. The test widens each of these by half and checks whether the evacuation really gets shorter."),
      top.length > 0 && h("button", { disabled: job.status !== "done", onclick: testBottlenecks }, "Find the real bottlenecks")];
  }
  return h("section", {}, h("h3", {}, "Bottlenecks"), body);
}

function crowding() {
  const job = state.job, run = watch.runs[job.versions[0]];
  const area = run && watch.heat ? run.result.floors.map((f) => [f.name, f.crowded.filter((r) => r[run.result.levels.indexOf(watch.heat) + 2] > 0).length]) : [];
  return h("section", {}, h("h3", {}, "Crowded places"), h("label", { class: "check" }, h("input", { type: "checkbox", key: "heat", checked: watch.heat !== null, onchange: (e) => { watch.heat = e.target.checked ? 4 : null; changed("results"); } }), "Show on the plan, for the run you are watching"),
    watch.heat && [h("label", { class: "field" }, h("span", {}, "People on one square metre: at least"), h("span", { class: "unit" }, h("select", { key: "heatlevel", onchange: (e) => { watch.heat = Number(e.target.value); changed("results"); } }, [2, 3, 4, 5, 6].map((n) => h("option", { value: String(n), selected: n === watch.heat }, `${n} per m²`))))),
      h("p", { class: "key" }, heatLegend.map(([t, c]) => h("span", {}, h("i", { style: { background: c } }), t))), h("p", { class: "help" }, area.map(([n, a]) => `${n}: ${whole(a)} m²`).join(". ") + ". Each square is one square metre; the colour is how long it was that full, including before the alarm.")]);
}

function basis() {
  const a = state.about?.assumptions || [];
  return h("section", {}, h("details", {}, h("summary", {}, "What this result rests on"), h("p", {}, "This is a comparison tool, not a certificate. It has not been validated for approving a building."),
    h("ul", { class: "basis" }, a.map((x) => h("li", {}, h("em", { class: x.status }, x.status), h("strong", {}, x.title), " ", x.text)))));
}

function earlier() {
  const list = history_.filter((j) => j.id !== state.job?.id);
  return list.length > 0 && h("section", {}, h("h3", {}, "Earlier calculations"), h("ul", { class: "plain" }, list.slice(0, 12).map((j) => h("li", {}, h("button", { class: "link", onclick: () => openJob(j.id) }, new Date(j.created * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })), h("b", {}, `${plural(j.runs, "run")}${j.versions.length > 1 ? ", comparison" : ""}${j.status === "cancelled" ? ", cancelled" : ""}`)))), h("p", { class: "help" }, "The last 30 are kept."));
}

// -- the bar under the plan ----------------------------------------------------------------------

export function playbar(root) {
  const job = state.job;
  if (state.mode !== "results" || !job || !Object.keys(watch.runs).length) { root.hidden = !(watch.loading && state.mode === "results"); show(root, watch.loading && h("p", {}, "Loading the run…")); return; }
  root.hidden = false;
  const options = [];
  for (let i = 0; i < job.runs; i++) if (job.versions.every((v) => taskOf(job, v, i) >= 0)) options.push(i);
  show(root,
    h("button", { class: "play", key: "play", "aria-label": player.playing ? "Pause" : "Play", title: "Space", onclick: () => player.toggle() }, player.playing ? "❚❚" : "▶"),
    h("output", { id: "clock" }, clock(player.t)),
    h("input", { id: "seek", key: "seek", type: "range", min: 0, max: player.end, step: 0.5, value: String(player.t), "aria-label": "Time", oninput: (e) => player.seek(Number(e.target.value)) }),
    h("span", { class: "muted" }, clock(player.end)),
    h("label", {}, "Speed", h("select", { key: "speed", onchange: (e) => { player.speed = Number(e.target.value); } }, [1, 2, 4, 8, 16, 32].map((x) => h("option", { value: String(x), selected: x === player.speed }, `${x}×`)))),
    h("label", {}, "Run", h("select", { key: "pick", onchange: (e) => pick(Number(e.target.value)) }, options.map((i) => h("option", { value: String(i), selected: i === watch.pick }, `${i + 1} of ${job.runs}`)))),
  );
}
export function tickBar() {
  const c = document.getElementById("clock"), k = document.getElementById("seek"), b = document.querySelector(".playbar .play");
  if (c) c.textContent = clock(player.t);
  if (k && document.activeElement !== k) k.value = String(player.t);
  if (b) { b.textContent = player.playing ? "❚❚" : "▶"; b.setAttribute("aria-label", player.playing ? "Pause" : "Play"); }
  moveNow(document.querySelector("#panel .chart"), player.t);
}
