// One page that can be printed or handed over, and understood without the program.
import { h, get, fonts, clock, range, whole, plural, hour } from "./util.js";
import { curve, people, LINE } from "./charts.js";
import { View } from "./plan.js";
import { loadRun, drawRun, heatLegend } from "./playback.js";
import { versionOf } from "./shape.js";

const page = document.getElementById("page"), id = new URLSearchParams(location.search).get("job"), LEVEL = 4;

async function build() {
  const [about, project, rep] = [await get("/api/about"), await get(`/api/jobs/${id}/project`), await get(`/api/jobs/${id}/report`)];
  const job = rep.job, versions = job.versions.map((v) => versionOf(project, v)), stats = job.versions.map((v) => rep.versions[v]), two = versions.length === 2;
  if (!stats.every((s) => s?.most_out_s)) throw new Error("This calculation has no finished runs yet.");
  const list = await get(`/api/jobs?project=${project.id}`), test = list.find((j) => j.kind === "bottleneck" && j.of === id && j.status === "done");
  const found = test && (await get(`/api/jobs/${test.id}/report`));
  const p = project.people, col = (f) => stats.map((s) => h("td", { class: "n" }, f(s))), heads = two ? versions.map((v) => h("th", { class: "n" }, v.name)) : null;
  document.title = `ClowdSafe report – ${project.name}`;

  await fonts();
  page.replaceChildren();
  page.append(
    h("div", { class: "top" }, h("div", {}, h("h1", {}, `Evacuation of ${project.name}`), h("p", { class: "muted" }, `${versions.map((v) => v.name).join(" compared with ")}. Calculated ${new Date(job.created * 1000).toLocaleString("en-GB", { dateStyle: "long", timeStyle: "short" })} with ClowdSafe ${about.version}.`)), h("button", { onclick: () => print() }, "Print")),
    h("p", { class: "warning" }, h("strong", {}, "This is not a certificate. "), "It compares situations under stated assumptions. ClowdSafe has not been validated for approving a building, and several of its numbers are placeholders (see “What this rests on”). Decisions about safety need a qualified fire engineer."),

    h("h2", {}, "Result"),
    ...(two ? [comparison(versions, stats, rep.compare)] : [h("p", {}, "95 % of the people are out after"), h("p", { class: "huge" }, range(stats[0].most_out_s)), h("p", {}, stats[0].most_out_s.runs === 1 ? "This is a single run. It shows what can happen, not how likely it is." : `This is the range over ${plural(stats[0].most_out_s.runs, "run")} with different random people; the middle run took ${clock(stats[0].most_out_s.middle)}.`)]),
    h("table", {}, two && h("thead", {}, h("tr", {}, h("th", {}, ""), heads)), h("tbody", {},
      h("tr", {}, h("td", {}, "People inside"), col((s) => people(s.people))), h("tr", {}, h("td", {}, "Half of them out"), col((s) => range(s.half_out_s))), two && h("tr", {}, h("td", {}, "95 % out"), col((s) => range(s.most_out_s))),
      h("tr", {}, h("td", {}, "Everybody out (depends on the few who react last)"), col((s) => range(s.all_out_s))),
      h("tr", {}, h("td", {}, "Runs that got stuck and are left out"), col((s) => `${s.failed} of ${s.runs}`)),
      h("tr", {}, h("td", {}, "Times per run the movement model needed help to untangle people"), col((s) => people(s.remedies))))),
    h("p", { class: "help" }, "A stuck run is a weakness of the simulation and says nothing about casualties."),

    h("h2", {}, "People out over time"), two && h("p", { class: "key" }, versions.map((v, i) => h("span", {}, h("i", { style: { background: LINE[i] } }), v.name))) || "", curve(stats.map((s) => ({ curve: s.curve })), { W: 620, H: 230 }),
    stats[0].most_out_s.runs > 1 ? h("p", { class: "help" }, "The line is the middle run, the band covers all runs.") : "",

    h("h2", {}, "Floors"), ...versions.map((v, i) => h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, two ? v.name : "Floor"), h("th", { class: "n" }, "People at the start"), h("th", { class: "n" }, "Empty after"), h("th", { class: "n" }, "Plan for"))),
      h("tbody", {}, [...stats[i].floors].reverse().map((f) => h("tr", {}, h("td", {}, f.name), h("td", { class: "n" }, people(f.people)), h("td", { class: "n" }, range(f.clear_s)), h("td", { class: "n" }, clock(f.clear_with_margin_s.high))))))),
    h("p", { class: "help" }, `“Plan for” is the slowest run, plus ${Math.round(about.floor_margin * 100)} % for floors that empty over stairs: in our tests such floors came out up to that much too fast.`),

    h("h2", {}, "Exits, stairs and doors"), ...versions.map((v, i) => waysTable(v, stats[i], two)),
    h("h2", {}, "Bottlenecks"), ...(found ? verdicts(found) : [h("p", {}, two ? "Bottlenecks are tested on a calculation of a single version." : "Not tested. A queue alone does not prove a bottleneck; use “Find the real bottlenecks” on the results screen.")]),
    h("h2", {}, "Crowded places"), h("p", {}, `Where at least ${LEVEL} people stood on one square metre, and for how long in total. Taken from the middle run.`), h("p", { class: "key" }, heatLegend.map(([t, c]) => h("span", {}, h("i", { style: { background: c } }), t))));
  const plans = h("div", {}); page.append(plans);

  page.append(h("h2", {}, "Who was in the building"), h("dl", {}, ...[
    ["Number of people", p.mode === "typed" ? `${whole(p.count)}, typed in` : `predicted from ${whole(p.visitors)} visitors a day, ${hour(p.opens)} to ${hour(p.closes)}, usual visit ${p.stay_min} min, days differing by ${Math.round(p.spread * 100)} %`],
    ["Moment", p.mode === "typed" ? "not specified" : p.moment === "busiest" ? "busiest time of the day" : p.moment === "hour" ? `at ${hour(p.hour)}` : "any moment of the day"],
    ["In the corridors", `${Math.round(p.corridor * 100)} %`], ["Regular visitors", `${Math.round(p.regulars * 100)} %`], ["Reaction to the alarm", `half of the people within ${p.react_s} s, reacting ${{ alike: "much alike", typical: "typically", mixed: "very differently" }[p.react_spread]}`],
    ["Random people number", `${project.seed} to ${project.seed + job.runs - 1}`]].flatMap(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])),
  h("h2", {}, "What this rests on"), h("ul", { class: "basis" }, about.assumptions.map((x) => h("li", {}, h("em", { class: x.status }, x.status), h("strong", {}, x.title), " ", x.text))),
  h("p", {}, h("br"), h("em", { class: "" }, "tested"), ": checked by ClowdSafe’s own experiments. ", h("em", {}, "textbook"), ": a published value, not tested by us. ", h("em", {}, "placeholder"), ": a guess that must be replaced by data before the result is relied on."),
  h("p", {}, "Not included: fire, smoke, heat, injuries, people who need help, families staying together, and staff guiding people."));

  for (const [i, v] of versions.entries()) {
    const runs = job.tasks.map((t, k) => ({ ...t, k })).filter((t) => t.version === v.id && t.status === "done");
    let pick = null;
    for (const t of runs) { const r = await get(`/api/jobs/${id}/${t.k}.json`); if (!r.failed && (!pick || Math.abs(r.most_out_s - stats[i].most_out_s.middle) < pick.d)) pick = { k: t.k, d: Math.abs(r.most_out_s - stats[i].most_out_s.middle) }; }
    const run = await loadRun(id, pick.k);
    for (let f = v.floors.length - 1; f >= 0; f--) {
      const canvas = h("canvas", { "aria-label": `Plan of ${v.floors[f].name}` }), fig = h("figure", {}, h("figcaption", {}, two ? `${v.name}: ${v.floors[f].name}` : v.floors[f].name), canvas);
      plans.append(fig);
      const view = new View(canvas), xs = v.floors[f].outline.map((q) => q[0]), ys = v.floors[f].outline.map((q) => q[1]), W = 800, H = Math.min(700, Math.round((W - 90) * (Math.max(...ys) - Math.min(...ys)) / (Math.max(...xs) - Math.min(...xs))) + 90);
      Object.assign(view, { w: W, h: H, dpr: 2 }); canvas.width = W * 2; canvas.height = H * 2;
      view.fit(v.floors[f].outline, 45); drawRun(view, project, v.id, f, run, 0, { heat: LEVEL, people: false });
    }
  }
  document.body.classList.add("ready");
}

function comparison(versions, stats, cmp) {
  const d = cmp.most_out_s;
  if (!d || cmp.runs < 3) return h("p", { class: "verdict" }, "There are too few runs to compare the two versions fairly.");
  const clear = Math.abs(d.difference_s) > d.margin_s, w = d.difference_s < 0 ? "sooner" : "later";
  return h("p", { class: "verdict" }, clear ? `${versions[1].name} gets 95 % of the people out ${Math.abs(d.difference_s).toFixed(0)} s ${w} than ${versions[0].name} (give or take ${d.margin_s.toFixed(0)} s), measured with the same random people in ${cmp.runs} runs.`
    : `There is no clear difference between ${versions[0].name} and ${versions[1].name}: ${Math.abs(d.difference_s).toFixed(0)} s ${w}, give or take ${d.margin_s.toFixed(0)} s, in ${cmp.runs} runs.`);
}

function waysTable(v, s, two) {
  const rows = s.passages.filter((p) => p.kind !== "door" || p.share_of_time_lost >= 0.05);
  return h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, two ? v.name : ""), h("th", { class: "n" }, "Width"), h("th", { class: "n" }, "People"), h("th", { class: "n" }, "Longest queue"), h("th", { class: "n" }, "Share of all waiting"))),
    h("tbody", {}, rows.map((p) => h("tr", {}, h("td", {}, p.name), h("td", { class: "n" }, `${p.width} m`), h("td", { class: "n" }, people(p.people)), h("td", { class: "n" }, people(p.longest_queue)), h("td", { class: "n" }, `${Math.round(p.share_of_time_lost * 100)} %`)))));
}

function verdicts(r) {
  return [h("p", {}, `Each suspect was made half as wide again and run ${r.job.runs} times with the same people. It only counts as a bottleneck if the evacuation got clearly shorter.`), h("ul", { class: "verdicts" }, r.bottlenecks.map((q) => h("li", { class: q.answer }, h("strong", {}, q.name), q.answer === "bottleneck" ? ` is a bottleneck: at ${q.new_width} m instead of ${q.width} m, 95 % are out ${q.saves_s.toFixed(0)} s sooner (give or take ${q.margin_s.toFixed(0)} s).` : q.answer === "not" ? ` is not a bottleneck: widening to ${q.new_width} m changes the time by ${Math.round(-q.saves_s)} s (give or take ${q.margin_s.toFixed(0)} s).` : " could not be judged.")), r.job.blocked.map((q) => h("li", { class: "unknown" }, h("strong", {}, q.name), " could not be tested: there is no room to widen it.")))];
}

build().catch((e) => { page.replaceChildren(h("h1", {}, "No report"), h("p", {}, e.message)); });
