"""P9: can a quick model find the best exit layout, and how many detailed runs does that save?

Question the user will ask: "I can afford 3 emergency exits; where should they go?"
Mall floor of P1 (40 shops, ring corridor), 10 possible exit places, 3 to choose: 120 layouts.
About 500 people, 1.2 m exits. Shops at the east end (food court) and one anchor shop draw more people.

detailed  JuPedSim, everybody walks to the nearest of the 3 exits after a personal start delay
quick     same people, same exits, same delays, but no bodies: each person arrives after
          distance / speed and then queues at an exit that lets 1.3 people per metre per second out
Score     time until 95 % of people are out (lower is better), averaged over 5 random days.
          A "day" fixes how many people there are, where, how fast and how slow to react.
          The same 5 days are used for every layout.

We run the detailed model on ALL 120 layouts to know the true answer, then ask how well the quick
model would have done. Headcount, attraction and delays are invented; only the method is tested.
"""
import itertools
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import jupedsim as jps
import numpy as np
from shapely import Point, box, unary_union

from common import RESULTS, PassageMonitor, load, model_and_params, save
from p1_scale import H, W, mall_floor

R, DT, WIDTH, FLOW, DAYS, TMAX = load("p6_body")["provisional_radius_m"], 0.05, 1.2, 1.3, 5, 900
PLACES = [(x, y) for y in (20.0, H - 20.0) for x in (28, 54, 80, 106, 132)]
LAYOUTS = list(itertools.combinations(range(len(PLACES)), 3))


def exit_boxes(i):
    x, y = PLACES[i]
    s = 1 if y < H / 2 else -1  # the exits lead into the central block
    door = box(x - WIDTH / 2, min(y, y + s * 1.4), x + WIDTH / 2, max(y, y + s * 1.4))
    goal = box(x - WIDTH / 2, min(y + s * 0.6, y + s * 1.4), x + WIDTH / 2, max(y + s * 0.6, y + s * 1.4))
    return door, goal


def base_floor():
    floor, old = mall_floor()
    for e in old:  # remove the exits of P1
        floor = floor - box(e.bounds[0], 20.0, e.bounds[2], H - 20.0)
    return floor


def day(seed):
    """Everything random about one day, identical for every layout and both models."""
    rng = np.random.default_rng(seed)
    shops, weights = [], []
    for i in range(14):
        x0, x1 = 12 + i * (W - 24) / 14, 12 + (i + 1) * (W - 24) / 14 - 0.3
        shops += [box(x0, 0, x1, 11.5), box(x0, H - 11.5, x1, H)]
        weights += [1, 6 if i == 2 else 1]  # anchor shop in the north-west
    for i in range(6):
        y0, y1 = 12 + i * (H - 24) / 6, 12 + (i + 1) * (H - 24) / 6 - 0.3
        shops += [box(0, y0, 11.5, y1), box(W - 11.5, y0, W, y1)]
        weights += [1, 3]  # food court in the east
    n = int(rng.poisson(500 * rng.gamma(16, 1 / 16)))  # busy and quiet days, +-25 %
    share = np.array(weights, float) / sum(weights) * 0.8
    counts = rng.multinomial(n, [*share, 0.2])  # 20 % are in the corridor
    ring = box(12.3, 12.3, W - 12.3, H - 12.3) - box(19.7, 19.7, W - 19.7, H - 19.7)
    people = []
    for area, c in zip([*shops, ring], counts):
        if c:
            cap = min(int(c), int(area.area * 1.5))
            people += jps.distribute_by_number(polygon=area, number_of_agents=cap, distance_to_agents=0.5,
                                               distance_to_polygon=0.3, seed=int(rng.integers(2**31)))
    m = len(people)
    speed = np.clip(rng.normal(1.25, 0.2, m), 0.5, 2.0)
    delay = np.minimum(rng.lognormal(math.log(25), 0.6, m), 150)
    return people, speed, delay


def distances(seed):
    floor = unary_union([base_floor(), *[exit_boxes(i)[0] for i in range(len(PLACES))]])
    engine = jps.RoutingEngine(floor)
    people, _, _ = day(seed)
    goals = [exit_boxes(i)[1].centroid.coords[0] for i in range(len(PLACES))]
    out = np.empty((len(people), len(goals)))
    for a, p in enumerate(people):
        for b, g in enumerate(goals):
            pts = engine.compute_waypoints(tuple(p), g)
            out[a, b] = sum(math.dist(u, v) for u, v in zip(pts, pts[1:]))
    return out


def quick(layout, d, speed, delay):
    d = d[:, layout]
    pick, arrive = d.argmin(1), delay + d.min(1) / speed
    gone = []
    for k in range(len(layout)):
        t = -1.0
        for a in np.sort(arrive[pick == k]):
            t = max(a, t + 1 / (FLOW * WIDTH))
            gone.append(t)
    return float(np.quantile(gone, 0.95))


def detailed(args):
    layout, seed, pick = args
    people, speed, delay = day(seed)
    boxes = [exit_boxes(i) for i in layout]
    model, make = model_and_params("collision_free_speed", R)
    sim = jps.Simulation(model=model, geometry=unary_union([base_floor(), *[b[0] for b in boxes]]), dt=DT)
    ids = [sim.add_exit_stage(b[1]) for b in boxes]
    js = [sim.add_journey(jps.JourneyDescription([i])) for i in ids]
    waiting = {}
    for p, v, w, k in zip(people, speed, delay, pick):
        a = sim.add_agent(make(tuple(p), js[k], ids[k], 0.0))
        waiting[a] = (w, float(v))
    n, need, t95 = len(people), math.floor(0.05 * len(people)), None
    watch = []
    for b in boxes:
        x0, y0, x1, y1 = b[0].bounds
        for m, wait in ((0.4, 3.0), (1.5, 5.0)):
            watch.append(PassageMonitor(sim, [(x0 - m, y0 - m), (x1 + m, y0 - m), (x1 + m, y1 + m), (x0 - m, y1 + m)], R, wait=wait))
    while sim.agent_count() > need and sim.elapsed_time() < TMAX:
        sim.iterate(10)
        t = sim.elapsed_time()
        go = [i for i, (w, _) in waiting.items() if w <= t]
        for i in go:
            sim.agent(i).model.desired_speed = waiting.pop(i)[1]
        for w in watch:
            w.step()
    return {"layout": list(layout), "day": seed, "t95": sim.elapsed_time() if sim.agent_count() <= need else None, "people": n}


def spearman(a, b):
    rank = lambda x: np.argsort(np.argsort(x))
    return float(np.corrcoef(rank(a), rank(b))[0, 1])


def analyse(q, t, quick_ms, detailed_s):
    """q, t: arrays [layout, day] of quick and detailed scores."""
    qm, tm = q.mean(1), t.mean(1)
    order, best = np.argsort(qm), tm.min()
    loss = lambda k: round(100 * (tm[order[:k]].min() / best - 1), 1)
    rng = np.random.default_rng(0)
    rand = lambda k: round(100 * (np.mean([tm[rng.choice(len(tm), k, replace=False)].min() for _ in range(5000)]) / best - 1), 1)
    # same days against different days: spread of the difference between two layouts
    pairs = [(i, j) for i, j in itertools.combinations(range(len(tm)), 2)]
    same = np.mean([np.var(t[i] - t[j], ddof=1) for i, j in pairs])
    diff = np.mean([np.var(t[i], ddof=1) + np.var(t[j], ddof=1) for i, j in pairs])
    # the search: quick model keeps 12, then a race in the detailed model
    alive, runs, tcrit = list(order[:12]), 0, {2: 6.31, 3: 2.92, 4: 2.35, 5: 2.13, 6: 2.02}  # one-sided 95 %
    for d in range(1, t.shape[1] + 1):
        runs += len(alive)
        if d < 3:
            continue
        lead = min(alive, key=lambda i: t[i, :d].mean())
        keep = []
        for i in alive:
            g = t[i, :d] - t[lead, :d]
            se = g.std(ddof=1) / math.sqrt(d)
            if i == lead or g.mean() <= tcrit[d] * se:
                keep.append(i)
        alive = keep
        if len(alive) == 1:
            break
    win = min(alive, key=lambda i: t[i, :d].mean())
    return {
        "layouts": len(tm), "days": t.shape[1], "quick_ms_per_score": quick_ms, "detailed_s_per_run": detailed_s,
        "best_s": round(float(best), 1), "worst_s": round(float(tm.max()), 1), "median_s": round(float(np.median(tm)), 1),
        "rank_agreement": round(spearman(qm, tm), 3),
        "quick_over_detailed_time_mean": round(float((qm / tm).mean()), 3),
        "quick_over_detailed_time_range": [round(float(x), 2) for x in ((qm / tm).min(), (qm / tm).max())],
        "position_of_true_best_in_quick_list": int(np.where(order == tm.argmin())[0][0]) + 1,
        "loss_pct_if_we_keep_quick_top": {str(k): loss(k) for k in (1, 3, 5, 12)},
        "loss_pct_if_we_keep_random": {str(k): rand(k) for k in (1, 3, 5, 12)},
        "same_days_need_this_many_times_fewer_runs": round(float(diff / same), 1),
        "race": {"start": 12, "runs_used": runs, "runs_for_everything": int(t.size), "left": len(alive),
                 "winner_loss_pct": round(100 * (tm[win] / best - 1), 1),
                 "winner": [PLACES[i] for i in LAYOUTS[win]], "true_best": [PLACES[i] for i in LAYOUTS[int(tm.argmin())]]},
    }


def fresh_check(days=range(101, 111)):
    """Was the winner just lucky on those 5 days? Ten new days, winner against other layouts."""
    old = load("p9_search")
    t = np.array(old["scores"]["detailed"]).mean(1)
    order = np.argsort(t)
    chosen = {"winner": int(order[0]), "second": int(order[1]), "third": int(order[2]),
              "quick model's first": int(np.argmin(np.array(old["scores"]["quick"]).mean(1))),
              "middle layout": int(order[len(order) // 2])}
    with ProcessPoolExecutor(4) as ex:
        dist = dict(zip(days, ex.map(distances, days)))
        res = list(ex.map(detailed, [(LAYOUTS[i], s, dist[s][:, LAYOUTS[i]].argmin(1)) for i in chosen.values() for s in days]))
    n, rows = len(days), []
    for k, name in enumerate(chosen):
        v = np.array([r["t95"] or TMAX for r in res[k * n:k * n + n]])
        first = v if k == 0 else first
        gap = v - first
        rows.append({"layout": name, "old_days_s": round(float(t[chosen[name]]), 1), "new_days_s": round(float(v.mean()), 1),
                     "slower_than_winner_s": round(float(gap.mean()), 1),
                     "margin_95pct_s": round(2.26 * float(gap.std(ddof=1)) / math.sqrt(n), 1)})
        print(rows[-1])
    old = {k: v for k, v in old.items() if k not in ("probe", "versions")}
    save("p9_search", {**old, "fresh_days": {"days": n, "rows": rows}})


if __name__ == "__main__":
    if "--fresh" in sys.argv:
        fresh_check()
        sys.exit()
    seeds = range(1, DAYS + 1)
    with ProcessPoolExecutor(4) as ex:
        dist = dict(zip(seeds, ex.map(distances, seeds)))
        days = {s: day(s) for s in seeds}
        print("people per day:", [len(days[s][0]) for s in seeds], flush=True)
        t0 = time.perf_counter()
        q = np.array([[quick(l, dist[s], *days[s][1:]) for s in seeds] for l in LAYOUTS])
        quick_ms = round(1000 * (time.perf_counter() - t0) / q.size, 2)
        todo = [(l, s, dist[s][:, l].argmin(1)) for l in LAYOUTS for s in seeds]
        if "--test" in sys.argv:
            t0 = time.perf_counter()
            print(detailed(todo[0]), quick(LAYOUTS[0], dist[1], *days[1][1:]), time.perf_counter() - t0)
            sys.exit()
        t0, res = time.perf_counter(), []
        for i, r in enumerate(ex.map(detailed, todo), 1):
            res.append(r)
            if i % 60 == 0:
                print(i, "of", len(todo), round(time.perf_counter() - t0), "s", flush=True)
        detailed_s = round(4 * (time.perf_counter() - t0) / len(todo), 1)
    failed = [r for r in res if r["t95"] is None]
    if failed:
        print("runs that did not finish:", len(failed), failed[:3])
    t = np.array([r["t95"] or TMAX for r in res]).reshape(q.shape)
    out = analyse(q, t, quick_ms, detailed_s)
    print(json.dumps(out, indent=1))
    save("p9_search", {"unfinished_runs": len(failed), **out,
                       "scores": {"quick": q.round(1).tolist(), "detailed": t.round(1).tolist(), "layouts": LAYOUTS}})
