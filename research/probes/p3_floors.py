"""P3: can we get a second floor and a turning stair out of JuPedSim, and does it matter?

JuPedSim and pyFDS-Evac are single-floor. Three treatments of the same building:

  door_is_exit  upper floor simulated alone; reaching the stair door counts as safe
                (what `pyfds-evac init` does with a door to another floor)
  unfolded      both floors drawn side by side in one plane, joined by a dog-leg stair
                polygon (two flights and a half-landing) in which people walk slower
  linked        one simulation per floor, joined by a stair "link" with a travel time and
                a limited number of places; people re-appear at the foot when there is room
  linked_capped the same, but the link also has a maximum flow, measured beforehand on the
                stair alone (free outflow at the foot, different seeds)

Building: two 20 x 20 m floors, 200 people on each, one 1.2 m stair, one 1.2 m final exit
on the ground floor, 5 seeds. Stair speed factor is an illustrative value, not calibrated.
"""
from collections import deque
from concurrent.futures import ProcessPoolExecutor

import jupedsim as jps
import numpy as np
from shapely import box, unary_union

from common import DT, model_and_params, save

R = 0.15
STAIR_FACTOR = 0.55
STAIR_DENSITY = 2.5  # people per m2 the link can hold
UPPER, GROUND = box(0, 30, 20, 50), box(20.1, 30, 40.1, 50)
FLIGHT1, FLIGHT2 = box(18.7, 24, 19.9, 30), box(20.2, 24, 21.4, 30)
LANDING = box(18.7, 22.8, 21.4, 24)
STAIR = unary_union([FLIGHT1, LANDING, FLIGHT2])
STUB = box(18.7, 29.2, 19.9, 30)      # top of the stair
FOOT = box(20.2, 29.0, 21.4, 30)      # bottom of the stair
EXIT_DOOR, EXIT = box(40.1, 39.4, 41.5, 40.6), box(40.7, 39.4, 41.5, 40.6)
N = 200
TMAX = 900


def people(sim, make, area, journey, stage, seed):
    rng = np.random.default_rng(seed)
    pos = jps.distribute_by_number(
        polygon=area, number_of_agents=N, distance_to_agents=0.4,
        distance_to_polygon=0.25, seed=seed,
    )
    return {
        sim.add_agent(make(tuple(p), journey, stage, float(v))): float(v)
        for p, v in zip(pos, np.clip(rng.normal(1.25, 0.2, N), 0.6, 2.0))
    }


def door_is_exit(seed):
    model, make = model_and_params("collision_free_speed", R)
    sim = jps.Simulation(model=model, geometry=unary_union([UPPER, STUB]), dt=DT)
    ex = sim.add_exit_stage(box(18.7, 29.2, 19.9, 29.8))
    people(sim, make, UPPER, sim.add_journey(jps.JourneyDescription([ex])), ex, seed)
    while sim.agent_count() and sim.elapsed_time() < TMAX:
        sim.iterate(50)
    return {"upper_clear_s": sim.elapsed_time(), "all_out_s": None, "stuck": sim.agent_count()}


def unfolded(seed):
    model, make = model_and_params("collision_free_speed", R)
    geo = unary_union([UPPER, STAIR, GROUND, EXIT_DOOR])
    sim = jps.Simulation(model=model, geometry=geo, dt=DT)
    ex = sim.add_exit_stage(EXIT)
    j = sim.add_journey(jps.JourneyDescription([ex]))
    up = people(sim, make, UPPER, j, ex, seed)
    v0 = {**up, **people(sim, make, GROUND, j, ex, seed + 1000)}
    upper_clear = None
    while sim.agent_count() and sim.elapsed_time() < TMAX:
        sim.iterate(10)
        still_up = 0
        for a in sim.agents():
            x, y = a.position
            a.model.desired_speed = v0[a.id] * (STAIR_FACTOR if y < 30 else 1.0)
            still_up += a.id in up and x < 20.05 and y >= 30
        if upper_clear is None and still_up == 0:
            upper_clear = sim.elapsed_time()
    return {"upper_clear_s": upper_clear, "all_out_s": sim.elapsed_time(), "stuck": sim.agent_count()}


def stair_capacity(seed):
    """People per second through the stair alone, upper floor feeding it, foot kept clear."""
    model, make = model_and_params("collision_free_speed", R)
    sim = jps.Simulation(model=model, geometry=unary_union([UPPER, STAIR]), dt=DT)
    ex = sim.add_exit_stage(box(20.2, 29.4, 21.4, 30))
    v0 = people(sim, make, UPPER, sim.add_journey(jps.JourneyDescription([ex])), ex, seed)
    left = []
    while sim.agent_count() and sim.elapsed_time() < TMAX:
        sim.iterate(10)
        for a in sim.agents():
            a.model.desired_speed = v0[a.id] * (STAIR_FACTOR if a.position[1] < 30 else 1.0)
        left += [sim.elapsed_time()] * (N - sim.agent_count() - len(left))
    return 120 / (left[159] - left[39])  # steady part: 40th to 160th person


def linked(seed, cap=None):
    model, make = model_and_params("collision_free_speed", R)
    top = jps.Simulation(model=model, geometry=unary_union([UPPER, STUB]), dt=DT)
    door = top.add_waypoint_stage((19.3, 29.3), 0.05)
    v_up = people(top, make, UPPER, top.add_journey(jps.JourneyDescription([door])), door, seed)
    model2, make2 = model_and_params("collision_free_speed", R)
    bot = jps.Simulation(model=model2, geometry=unary_union([GROUND, FOOT, EXIT_DOOR]), dt=DT)
    ex = bot.add_exit_stage(EXIT)
    j = bot.add_journey(jps.JourneyDescription([ex]))
    people(bot, make2, GROUND, j, ex, seed + 1000)
    length = 2 * (6 - 0.9) + 1.5          # walking line through both flights and the landing
    places = int(STAIR_DENSITY * STAIR.area)
    link, upper_clear = deque(), None     # (earliest arrival, speed), first in first out
    next_out, arrived = 0.0, 0
    while (top.agent_count() or link or bot.agent_count()) and bot.elapsed_time() < TMAX:
        top.iterate(10)
        bot.iterate(10)
        t = bot.elapsed_time()
        for a in list(top.agents_in_polygon([(18.7, 29.2), (19.9, 29.2), (19.9, 29.75), (18.7, 29.75)])):
            if len(link) < places:
                v = v_up[a if isinstance(a, int) else a.id]
                link.append((t + length / (STAIR_FACTOR * v), v))
                top.mark_agent_for_removal(a if isinstance(a, int) else a.id)
        if top.agent_count() == 0 and upper_clear is None:
            upper_clear = t
        for x in (20.5, 20.8, 21.1):
            if link and link[0][0] <= t and t >= next_out:
                if not list(bot.agents_in_range((x, 29.3), 2 * R + 0.05)):
                    bot.add_agent(make2((x, 29.3), j, ex, link.popleft()[1]))
                    arrived += 1
                    if cap:
                        next_out = max(next_out, t - 0.1) + 1 / cap
    assert arrived == N or bot.elapsed_time() >= TMAX, "somebody was lost on the stair"
    return {"upper_clear_s": upper_clear, "all_out_s": bot.elapsed_time(),
            "stuck": top.agent_count() + len(link) + bot.agent_count()}


def job(a):
    return globals()[a[0]](*a[1:])


if __name__ == "__main__":
    names, seeds = ("door_is_exit", "unfolded", "linked", "linked_capped"), range(1, 6)
    with ProcessPoolExecutor(4) as ex:
        cap = float(np.mean(list(ex.map(stair_capacity, range(101, 105)))))
        print("stair capacity, measured alone:", round(cap, 2), "people/s")
        todo = [(n, s) for n in names[:3] for s in seeds] + [("linked", s, cap) for s in seeds]
        res = list(ex.map(job, todo))
    rows = []
    for i, n in enumerate(names):
        rs = res[i * 5:(i + 1) * 5]
        mean = lambda k: round(float(np.mean([r[k] for r in rs])), 1) if all(r[k] for r in rs) else None
        row = {"treatment": n, "runs": 5, "runs_with_people_stuck": sum(r["stuck"] > 0 for r in rs),
               "upper_floor_clear_s": mean("upper_clear_s"), "building_empty_s": mean("all_out_s"),
               "per_seed": rs}
        rows.append(row)
        print({k: v for k, v in row.items() if k != "per_seed"})
    save("p3_floors", {"stair_capacity_per_s": round(cap, 2), "stair_speed_factor": STAIR_FACTOR, "people_per_floor": N, "rows": rows})
