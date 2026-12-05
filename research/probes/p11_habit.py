"""P11: do people go for the doors they know? Exit choice at the Station nightclub, 2003.

P5 ran pyFDS-Evac and got 34 % of door users at the front door against 51 % in the witness
record. Here we leave out walking and crowding and look only at the CHOICE: 333 people stand where
survivors said they stood, and each picks the door with the shortest walk among those considered.

  nearest          everybody considers all four doors
  known            everybody knows the front door (they came in through it); each other door is
                   known with a chance that depends on how often the person had visited
  known_or_near    as "known", plus any door within SEE metres of walking distance
  front_only       everybody goes back the way they came

The chances (0, 10, 33, 85 % for first, second, occasional visit and regular) are those
pyFDS-Evac wrote down for this building before scoring. Nothing is fitted: every variant we tried
is reported, and none of them is chosen because it scores best (decision D8).
"""
import json
import math
import os
import pathlib
import sys
from collections import Counter, defaultdict

import jupedsim as jps
import numpy as np
import shapely

from common import save

ENV = pathlib.Path(os.environ.get("CLOWDSAFE_ENV", pathlib.Path.home() / ".cache/clowdsafe"))
CASE = ENV / "pyfds_evac-0.7.0/assets/station_fahy"
sys.path.insert(0, str(CASE))
import validate  # noqa: E402  (scoring code of pyFDS-Evac, unchanged)

DOOR = {"jps-exits_0": "front", "jps-exits_1": "bar_door", "jps-exits_2": "kitchen", "jps-exits_3": "stage"}
DRAWS = 200

if __name__ == "__main__":
    cfg = json.loads((CASE / "config.json").read_text())
    walk = shapely.from_wkt((CASE / "geometry.wkt").read_text())
    walk = walk if walk.geom_type == "Polygon" else max(walk.geoms, key=lambda g: g.area)
    engine, rng = jps.RoutingEngine(walk), np.random.default_rng(1)
    goals = {DOOR[k]: shapely.Polygon(v["coordinates"]).centroid.coords[0] for k, v in cfg["exits"].items()}
    names = list(goals)
    people = []  # (row, chance to know another door, distances from 40 possible standing places)
    for d in cfg["distributions"].values():
        area, p = shapely.Polygon(d["coordinates"]).intersection(walk).buffer(-0.1), d["parameters"]
        spots = []
        while len(spots) < 40:
            x0, y0, x1, y1 = area.bounds
            pt = (rng.uniform(x0, x1), rng.uniform(y0, y1))
            if area.contains(shapely.Point(pt)):
                length = lambda w: sum(math.dist(a, b) for a, b in zip(w, w[1:]))
                spots.append([length(engine.compute_waypoints(pt, goals[n])) for n in names])
        people += [(p["fahy_row"], p["familiarity"], np.array(spots))] * int(p["number"])
    print(len(people), "people")
    targets, front = validate.fahy_targets(), names.index("front")

    def score(rule, see=0.0):
        ws, ts, rows = [], [], defaultdict(Counter)
        for _ in range(DRAWS):
            m = defaultdict(Counter)
            for row, fam, spots in people:
                dist = spots[rng.integers(len(spots))]
                if rule == "nearest":
                    ok = np.ones(4, bool)
                elif rule == "front_only":
                    ok = np.zeros(4, bool)
                else:
                    ok = rng.random(4) < fam
                    if rule == "known_or_near":
                        ok |= dist < see
                ok[front] = True
                pick = names[int(np.where(ok, dist, np.inf).argmin())]
                m[row][pick] += 1
                rows[row][pick] += 1
            ws.append(validate.w_statistic(m, targets))
            ts.append(validate.t1(m))
        return {"rule": rule, "see_m": see or None, "front_door_pct": round(100 * float(np.mean(ts)), 1),
                "row_mismatch": round(float(np.mean(ws)), 3),
                "between_bars_to_front_pct": round(100 * rows["Between bars"]["front"] / sum(rows["Between bars"].values()))}

    out = [score("nearest"), score("known"), *(score("known_or_near", s) for s in (5, 10, 15)), score("front_only")]
    print("witness record: front 51.1 %, mismatch about 0.08 if perfect, between bars to front 62 %")
    for r in out:
        print(r)
    save("p11_habit", {"witness_front_door_pct": 51.1, "witness_between_bars_to_front_pct": 62.5,
                       "mismatch_if_perfect": 0.079, "draws": DRAWS, "rows": out})
