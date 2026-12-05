"""P6: which body radius gives a realistic door flow without freezing the crowd?

Challenge: P2 showed this one number moves door flow by half. Until we have measured crowds,
we pin it to the flow FDS+Evac itself assumes for doors: 1.3 people per metre per second.
That is one textbook value, not a measurement of a mall.

Set-up: the room of P2 (150 people, one door), time step 0.05 s, 20 seeds per case.
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from common import save
from p2_door import one

TARGET, SEEDS, DT = 1.3, 20, 0.05
RADII = (0.15, 0.16, 0.17, 0.18, 0.19, 0.20)
DOORS = (0.8, 1.0, 1.2, 1.6)

if __name__ == "__main__":
    cases = [(r, w) for r in RADII for w in DOORS]
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(one, [("collision_free_speed", r, w, DT, s) for r, w in cases for s in range(1, SEEDS + 1)]))
    rows = []
    for i, (r, w) in enumerate(cases):
        rs = res[i * SEEDS:(i + 1) * SEEDS]
        flows = [x["flow"] for x in rs if x["flow"] and not x["jam"]]
        rows.append({"radius_m": r, "door_m": w, "frozen_runs": sum(x["jam"] for x in rs), "runs": SEEDS,
                     "flow_per_m_s": round(float(np.mean(flows)), 2) if flows else None,
                     "max_5s_density_per_m2": round(max(x["dens"] for x in rs), 1)})
        print(rows[-1], flush=True)
    mean = {r: float(np.mean([x["flow_per_m_s"] for x in rows if x["radius_m"] == r])) for r in RADII}
    best = min(RADII, key=lambda r: abs(mean[r] - TARGET))
    print({k: round(v, 2) for k, v in mean.items()}, "-> provisional radius", best)
    save("p6_body", {"target_flow_per_m_s": TARGET, "dt_s": DT, "rows": rows,
                     "mean_flow_by_radius": {str(k): round(v, 2) for k, v in mean.items()},
                     "provisional_radius_m": best})
