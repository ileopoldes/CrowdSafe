"""P7: does the stair "link" of P3 hold for other widths, for turns, and for three floors?

Step 1  measure the flow of each stair alone (upper floor feeding it, foot kept clear)
Step 2  replace those numbers by one value per metre of width for straight stairs and one for
        turning stairs. (A first version used a single value for both and was 11 % too fast on
        turning stairs.)
Step 3  simulate whole buildings twice, stair fully simulated ("full") and one simulation
        per floor joined by links that use only those two values ("linked"), and compare

Straight stairs 12 m, turning stairs 2 x 6 m plus half-landing. 150 people per floor, 20 x 20 m
floors, 1.6 m final exit, body radius from P6, 4 seeds other than those of step 1.
The slowdown on stairs (0.55) is still a placeholder, so the flow value itself is not a finding;
the finding is whether a value per metre is enough. All runs use the freeze remedy of P8;
without it, 5 of 32 "full" runs and 1 of 32 "linked" runs left people stuck.
"""
from collections import deque
from concurrent.futures import ProcessPoolExecutor

import jupedsim as jps
import numpy as np
from shapely import box, unary_union

from common import PassageMonitor, load, model_and_params, save

R, DT, FACTOR, PLACES_PER_M2 = load("p6_body")["provisional_radius_m"], 0.05, 0.55, 2.5
N, TMAX, SEEDS = 150, 1200, (1, 2, 3, 4)


class Building:
    """Floors, stairs and the final exit, drawn in one plane; floor 0 is the top one."""

    def __init__(self, floors, width, turn):
        self.width, self.turn, self.floors = width, turn, []
        self.stairs, self.tops, self.feet = [], [], []  # feet: (box, y of the insertion row)
        w = width
        if turn:
            assert floors == 2
            self.floors = [box(0, 30, 20, 50), box(20.1, 30, 40.1, 50)]
            self.stairs = [unary_union([box(19.9 - w, 24, 19.9, 30), box(20.2, 24, 20.2 + w, 30),
                                        box(19.9 - w, 24 - w, 20.2 + w, 24)])]
            self.tops, self.feet = [box(19.9 - w, 29.2, 19.9, 30)], [(box(20.2, 29.0, 20.2 + w, 30), 29.3)]
            self.length = 2 * 6 + w + 0.3
        else:
            self.length = 12.0
            for k in range(floors):
                self.floors.append(box(0, -32 * k, 20, -32 * k + 20))
                if k < floors - 1:  # stairs on alternating sides, so people cross each floor
                    x = 1 if k % 2 else 19 - w
                    y = -32 * k
                    self.stairs.append(box(x, y - 12, x + w, y))
                    self.tops.append(box(x, y - 0.8, x + w, y))
                    self.feet.append((box(x, y - 12, x + w, y - 11), y - 11.7))
        x0, y0, x1, y1 = self.floors[-1].bounds
        self.door = box(x1, y0 + 1, x1 + 1.4, y0 + 2.6)
        self.exit = box(x1 + 0.6, y0 + 1, x1 + 1.4, y0 + 2.6)


def crowd(sim, make, area, j, s, seed):
    rng = np.random.default_rng(seed)
    pos = jps.distribute_by_number(polygon=area, number_of_agents=N, distance_to_agents=0.45,
                                   distance_to_polygon=0.25, seed=seed)
    return {sim.add_agent(make(tuple(p), j, s, float(v))): float(v)
            for p, v in zip(pos, np.clip(rng.normal(1.25, 0.2, N), 0.6, 2.0))}


def within(b, x, y):
    x0, y0, x1, y1 = b.bounds
    return x0 <= x <= x1 and y0 <= y <= y1


class monitor:
    """A tight watch on the passage, and a wide one for stragglers pinned in the corner beside it."""

    def __init__(self, sim, b_, up=0.8, down=0.0):
        x0, y0, x1, y1 = b_.bounds
        zone = lambda m, e: [(x0 - m, y0 - down - e), (x1 + m, y0 - down - e), (x1 + m, y1 + up + e), (x0 - m, y1 + up + e)]
        self.parts = [PassageMonitor(sim, zone(0.3, 0), R), PassageMonitor(sim, zone(1.5, 0.7), R, wait=5.0)]

    def step(self):
        for p in self.parts:
            p.step()


def set_speeds(sim, v0, b):
    for a in sim.agents():
        x, y = a.position
        on = any(within(s, x, y) for s in b.stairs) and not any(within(f, x, y) for f in b.floors)
        a.model.desired_speed = v0[a.id] * (FACTOR if on else 1.0)


def stair_alone(width, turn, seed):
    b = Building(2, width, turn)
    model, make = model_and_params("collision_free_speed", R)
    sim = jps.Simulation(model=model, geometry=unary_union([b.floors[0], b.stairs[0]]), dt=DT)
    foot = b.feet[0][0]
    x0, y0, x1, y1 = foot.bounds
    ex = sim.add_exit_stage(box(x0, y1 - 0.6, x1, y1) if turn else box(x0, y0, x1, y0 + 0.6))
    v0 = crowd(sim, make, b.floors[0], sim.add_journey(jps.JourneyDescription([ex])), ex, seed)
    left, watch = [], monitor(sim, b.tops[0])
    while sim.agent_count() and sim.elapsed_time() < TMAX:
        sim.iterate(2)
        watch.step()
        set_speeds(sim, v0, b)
        left += [sim.elapsed_time()] * (N - sim.agent_count() - len(left))
    if sim.agent_count():
        return None
    return 90 / (left[119] - left[29])


def full(floors, width, turn, seed):
    b = Building(floors, width, turn)
    model, make = model_and_params("collision_free_speed", R)
    sim = jps.Simulation(model=model, geometry=unary_union([*b.floors, *b.stairs, b.door]), dt=DT)
    ex = sim.add_exit_stage(b.exit)
    j = sim.add_journey(jps.JourneyDescription([ex]))
    v0 = {}
    for k, f in enumerate(b.floors):
        v0.update(crowd(sim, make, f, j, ex, seed + 1000 * k))
    clear = None
    watch = [monitor(sim, z) for z in b.tops] + [monitor(sim, f[0], up=0.8 if turn else 0, down=0 if turn else 0.8)
                                                 for f in b.feet] + [monitor(sim, b.door, up=0.3, down=0.3)]
    while sim.agent_count() and sim.elapsed_time() < TMAX:
        sim.iterate(2)
        for w in watch:
            w.step()
        set_speeds(sim, v0, b)
        if clear is None and not any(within(b.floors[0], *a.position) for a in sim.agents()):
            clear = sim.elapsed_time()
    return {"top_clear": clear, "empty": sim.elapsed_time(), "stuck": sim.agent_count()}


def linked(floors, width, turn, seed, flow_per_m):
    b = Building(floors, width, turn)
    cap, places = flow_per_m * width, int(PLACES_PER_M2 * b.stairs[0].area)
    sims, makes, goals, speeds = [], [], [], []
    for k in range(floors):
        parts = [b.floors[k]]
        if k < floors - 1:
            parts.append(b.tops[k])
        else:
            parts.append(b.door)
        if k:
            parts.append(b.feet[k - 1][0])
        model, make = model_and_params("collision_free_speed", R)
        sim = jps.Simulation(model=model, geometry=unary_union(parts), dt=DT)
        if k < floors - 1:
            x0, y0, x1, y1 = b.tops[k].bounds
            s = sim.add_waypoint_stage(((x0 + x1) / 2, y0 + 0.15), 0.05)
        else:
            s = sim.add_exit_stage(b.exit)
        j = sim.add_journey(jps.JourneyDescription([s]))
        speeds.append(crowd(sim, make, b.floors[k], j, s, seed + 1000 * k))
        sims.append(sim)
        makes.append(make)
        goals.append((j, s))
    links = [deque() for _ in range(floors - 1)]
    watch = [monitor(sims[k], b.tops[k]) for k in range(floors - 1)] + [monitor(sims[-1], b.door, up=0.3, down=0.3)]
    next_out, clear = [0.0] * (floors - 1), None
    while (any(s.agent_count() for s in sims) or any(links)) and sims[0].elapsed_time() < TMAX:
        for s in sims:
            s.iterate(2)
        for w in watch:
            w.step()
        t = sims[0].elapsed_time()
        for k, link in enumerate(links):
            x0, y0, x1, y1 = b.tops[k].bounds
            zone = [(x0, y0), (x1, y0), (x1, y0 + 0.55), (x0, y0 + 0.55)]
            for a in list(sims[k].agents_in_polygon(zone)):
                i = a if isinstance(a, int) else a.id
                if len(link) < places:
                    link.append((t + b.length / (FACTOR * speeds[k][i]), speeds[k][i]))
                    sims[k].mark_agent_for_removal(i)
            (fx0, _, fx1, _), y = b.feet[k][0].bounds, b.feet[k][1]
            n = int((fx1 - fx0 - 2 * R) / (2 * R + 0.05)) + 1
            for x in np.linspace(fx0 + R + 0.03, fx1 - R - 0.03, n):
                if link and link[0][0] <= t and t >= next_out[k]:
                    if not list(sims[k + 1].agents_in_range((x, y), 2 * R + 0.04)):
                        v = link.popleft()[1]
                        speeds[k + 1][sims[k + 1].add_agent(makes[k + 1]((float(x), y), *goals[k + 1], v))] = v
                        next_out[k] = max(next_out[k], t - 0.1) + 1 / cap
        if clear is None and sims[0].agent_count() == 0:
            clear = t
    return {"top_clear": clear, "empty": sims[0].elapsed_time(),
            "stuck": sum(s.agent_count() for s in sims) + sum(map(len, links))}


def job(a):
    return globals()[a[0]](*a[1:])


if __name__ == "__main__":
    kinds = [(w, t) for t in (False, True) for w in (1.2, 1.6, 2.0)]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(job, [("stair_alone", w, t, s) for w, t in kinds for s in range(101, 107)]))
        alone = []
        for i, (w, t) in enumerate(kinds):
            q = [x for x in res[6 * i:6 * i + 6] if x]
            alone.append({"width_m": w, "turn": t, "runs": 6, "frozen": 6 - len(q),
                          "flow_per_m_s": round(float(np.mean(q)) / w, 3) if q else None})
            print(alone[-1], flush=True)
        q = {t: float(np.mean([a["flow_per_m_s"] for a in alone if a["flow_per_m_s"] and a["turn"] == t]))
             for t in (False, True)}
        print("straight", round(q[False], 3), "turning", round(q[True], 3), "people per metre per second", flush=True)
        cases = [(2, w, t) for w, t in kinds] + [(3, 1.2, False), (3, 2.0, False)]
        todo = [("full", *c, s) for c in cases for s in SEEDS] + [("linked", *c, s, q[c[2]]) for c in cases for s in SEEDS]
        res = list(ex.map(job, todo))
    n, rows = len(SEEDS), []
    for i, c in enumerate(cases):
        f, l = res[n * i:n * i + n], res[n * (i + len(cases)):n * (i + len(cases)) + n]
        row = {"floors": c[0], "width_m": c[1], "turn": c[2],
               "stuck_full": sum(r["stuck"] > 0 for r in f), "stuck_linked": sum(r["stuck"] > 0 for r in l)}
        if not row["stuck_full"] and not row["stuck_linked"]:
            for key in ("top_clear", "empty"):
                a, b_ = (float(np.mean([r[key] for r in x])) for x in (f, l))
                row |= {f"{key}_full_s": round(a), f"{key}_linked_s": round(b_),
                        f"{key}_error_pct": round(100 * (b_ / a - 1), 1)}
        rows.append(row)
        print(row, flush=True)
    save("p7_stairs", {"radius_m": R, "stair_speed_factor_placeholder": FACTOR, "stairs_alone": alone,
                       "flow_straight_per_m_s": round(q[False], 3),
                       "flow_turning_per_m_s": round(q[True], 3), "buildings": rows})
