"""P8: can we get rid of artificial freezes without changing the flow of healthy runs?

Remedy: PassageMonitor in common.py. People who are stuck in a door for 3 s turn sideways for 1 s.
Real people do this; the movement model cannot. Same room and seeds with and without it.
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from common import load, save
from p2_door import one

SEEDS, DT = 20, 0.05
R = load("p6_body")["provisional_radius_m"]

if __name__ == "__main__":
    cases = [(r, w) for r in (R, 0.20) for w in (0.8, 0.9, 1.0, 1.2)]
    jobs = [("collision_free_speed", r, w, DT, s, on) for r, w in cases for on in (False, True)
            for s in range(1, SEEDS + 1)]
    with ProcessPoolExecutor(4) as ex:
        res = iter(list(ex.map(one, jobs)))
    rows = []
    for r, w in cases:
        off, on = [next(res) for _ in range(SEEDS)], [next(res) for _ in range(SEEDS)]
        flow = lambda rs: round(float(np.mean([x["flow"] for x in rs])), 3) if rs else None
        ok = [i for i in range(SEEDS) if not off[i]["jam"] and not on[i]["jam"]]
        rows.append({"radius_m": r, "door_m": w, "runs": SEEDS,
                     "frozen_without": sum(x["jam"] for x in off), "frozen_with": sum(x["jam"] for x in on),
                     "flow_without": flow([off[i] for i in ok]), "flow_with": flow([on[i] for i in ok]),
                     "runs_compared_for_flow": len(ok),
                     "mean_times_used_per_run": round(float(np.mean([x["remedy_used"] for x in on])), 2)})
        print(rows[-1], flush=True)
    save("p8_unfreeze", {"rows": rows})
