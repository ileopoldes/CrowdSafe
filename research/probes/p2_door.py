"""P2: door flow, jams and crowd density in front of a door.

Why it matters: bottlenecks are the core of ClowdSafe. We need to know whether the
locomotion engine (a) gives a sane flow through doors, (b) ever freezes a crowd that
in reality would get through, and (c) reaches the densities at which people get hurt.

Set-up: 150 people in a 10 x 10 m room, one door, 10 seeds per case. A run counts as
jammed when nobody has passed the door for 60 s with people still inside.
"""
from concurrent.futures import ProcessPoolExecutor

import jupedsim as jps
import numpy as np
from shapely import box, unary_union

from common import PassageMonitor, model_and_params, save

N, ROOM, SEEDS = 150, 10.0, 10


def one(args):
    model_name, radius, width, dt, seed, *rest = args  # rest: True switches on the remedy of P8
    cx = ROOM / 2
    room = box(0, 0, ROOM, ROOM)
    door = box(cx - width / 2, -0.3, cx + width / 2, 0)
    out = box(cx - 3, -4, cx + 3, -0.3)
    model, make = model_and_params(model_name, radius)
    sim = jps.Simulation(model=model, geometry=unary_union([room, door, out]), dt=dt)
    ex = sim.add_exit_stage(box(cx - 2.9, -3.9, cx + 2.9, -3.0))
    j = sim.add_journey(jps.JourneyDescription([ex]))
    pos = jps.distribute_by_number(
        polygon=box(0, 1, ROOM, ROOM), number_of_agents=N,
        distance_to_agents=2 * radius + 0.05, distance_to_polygon=radius + 0.05, seed=seed,
    )
    rng = np.random.default_rng(seed)
    for p, v in zip(pos, np.clip(rng.normal(1.25, 0.2, N), 0.5, 2.0)):
        sim.add_agent(make(tuple(p), j, ex, float(v)))
    # 2 m2 measurement area directly upstream of the door
    probe = [(cx - 1, 0.0), (cx + 1, 0.0), (cx + 1, 1.0), (cx - 1, 1.0)]
    passed_t, dens, inside_prev, last_pass = [], [], N, 0.0
    step = round(0.1 / dt)
    w = width / 2
    monitor = rest and rest[0] and PassageMonitor(
        sim, [(cx - w - 0.3, -0.3), (cx + w + 0.3, -0.3), (cx + w + 0.3, 0.8), (cx - w - 0.3, 0.8)], radius)
    while True:
        sim.iterate(step)
        if monitor:
            monitor.step()
        t = sim.elapsed_time()
        inside = sum(1 for a in sim.agents() if a.position[1] > -0.15)
        dens.append(len(list(sim.agents_in_polygon(probe))) / 2.0)
        if inside < inside_prev:
            passed_t += [t] * (inside_prev - inside)
            last_pass, inside_prev = t, inside
        if inside == 0:
            jam = False
            break
        if t - last_pass > 60:
            jam = True
            break
    flow = None
    if len(passed_t) > 120:  # steady part: 20th to 120th person
        flow = 100 / (passed_t[119] - passed_t[19]) / width
    # highest density sustained for 5 s
    d = np.convolve(dens, np.ones(50) / 50, "valid").max() if len(dens) >= 50 else max(dens)
    return {"jam": jam, "left_inside": inside, "flow": flow, "dens": float(d),
            "remedy_used": monitor.used if monitor else 0}


if __name__ == "__main__":
    cases = [
        (m, r, w, dt)
        for m, r, dt in (
            ("collision_free_speed", 0.20, 0.01),
            ("collision_free_speed", 0.15, 0.01),
            ("collision_free_speed", 0.20, 0.05),
            ("anticipation_velocity", 0.20, 0.01),
        )
        for w in (0.8, 1.0, 1.2, 1.6, 2.4)
    ]
    rows = []
    with ProcessPoolExecutor(4) as ex:
        jobs = [(*c, s) for c in cases for s in range(1, SEEDS + 1)]
        res = list(ex.map(one, jobs))
    for i, (m, r, w, dt) in enumerate(cases):
        rs = res[i * SEEDS:(i + 1) * SEEDS]
        flows = [x["flow"] for x in rs if x["flow"]]
        row = {
            "model": m, "radius_m": r, "dt_s": dt, "door_m": w,
            "jammed_runs": sum(x["jam"] for x in rs), "runs": SEEDS,
            "specific_flow_per_m_s": round(float(np.mean(flows)), 2) if flows else None,
            "max_5s_density_per_m2": round(max(x["dens"] for x in rs), 2),
        }
        rows.append(row)
        print(row, flush=True)
    save("p2_door", {"agents": N, "rows": rows})
