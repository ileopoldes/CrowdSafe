"""P1: how long does JuPedSim take for mall-sized crowds on one core?

Why it matters: "X % of cases end with N casualties" needs hundreds of runs per
layout, and searching for the best exits multiplies that by the number of layouts.

Set-up: one 160 x 80 m mall floor, 40 shops opening on a ring corridor, 6 exits,
everybody walks to the nearest exit. We time the first 5 to 20 simulated seconds,
when the building is full, so this is the worst part of a run.
"""
import math
import sys
import time

import jupedsim as jps
import numpy as np
from shapely import Point, box, unary_union

from common import DT, model_and_params, save

W, H, RADIUS = 160.0, 80.0, 0.2


def mall_floor():
    """Ring corridor 8 m wide around a central void, shops on the outside wall."""
    ring = box(12, 12, W - 12, H - 12) - box(20, 20, W - 20, H - 20)
    shops, doors = [], []
    for i in range(14):  # shops along the two long sides
        x0 = 12 + i * (W - 24) / 14
        x1 = x0 + (W - 24) / 14 - 0.3
        mid = (x0 + x1) / 2
        shops += [box(x0, 0, x1, 11.7), box(x0, H - 11.7, x1, H)]
        doors += [box(mid - 1, 11.6, mid + 1, 12.1), box(mid - 1, H - 12.1, mid + 1, H - 11.6)]
    for i in range(6):  # shops along the two short sides
        y0 = 12 + i * (H - 24) / 6
        y1 = y0 + (H - 24) / 6 - 0.3
        mid = (y0 + y1) / 2
        shops += [box(0, y0, 11.7, y1), box(W - 11.7, y0, W, y1)]
        doors += [box(11.6, mid - 1, 12.1, mid + 1), box(W - 12.1, mid - 1, W - 11.6, mid + 1)]
    exits = [box(x - 1.5, y, x + 1.5, y + 0.8) for x in (30, 80, 130) for y in (20.0, H - 20.8)]
    floor = unary_union([ring, *shops, *doors, *exits])
    return floor, exits


def run(model_name: str, n: int, sim_s: float, dt: float = DT) -> dict:
    floor, exits = mall_floor()
    model, make = model_and_params(model_name, RADIUS)
    sim = jps.Simulation(model=model, geometry=floor, dt=dt)
    ids = [sim.add_exit_stage(e) for e in exits]
    journeys = [sim.add_journey(jps.JourneyDescription([i])) for i in ids]
    pos = jps.distribute_by_number(
        polygon=floor, number_of_agents=n, distance_to_agents=0.42,
        distance_to_polygon=0.25, seed=1,
    )
    rng = np.random.default_rng(1)
    speeds = np.clip(rng.normal(1.25, 0.2, n), 0.5, 2.0)
    for p, v in zip(pos, speeds):
        k = min(range(len(exits)), key=lambda i: math.dist(p, exits[i].centroid.coords[0]))
        sim.add_agent(make(tuple(p), journeys[k], ids[k], float(v)))
    t0 = time.perf_counter()
    sim.iterate(round(sim_s / dt))
    wall = time.perf_counter() - t0
    return {
        "model": model_name, "agents": n, "dt_s": dt, "simulated_s": sim_s,
        "wall_s": round(wall, 2), "wall_per_sim_s": round(wall / sim_s, 3),
        "us_per_agent_step": round(1e6 * wall / (n * sim_s / dt), 2),
        "agents_left": sim.agent_count(),
    }


if __name__ == "__main__":
    floor, _ = mall_floor()
    print("walkable area", round(floor.area), "m2")
    rows = []
    for model_name in ("collision_free_speed", "anticipation_velocity", "warp_driver"):
        for n in (500, 2000, 5000, 10000):
            if model_name == "warp_driver" and n > 2000:
                continue
            r = run(model_name, n, 20 if n <= 2000 else 5)
            rows.append(r)
            print(r)
            sys.stdout.flush()
    for n in (5000, 10000):  # P2 compares what the coarser step does to door flow
        r = run("collision_free_speed", n, 5, dt=0.05)
        rows.append(r)
        print(r)
    save("p1_scale", {"walkable_m2": round(floor.area), "rows": rows})
