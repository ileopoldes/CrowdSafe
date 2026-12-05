"""Random buildings, to find what breaks.  python tests/random_buildings.py [how many] [first number]"""
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from helpers import geometry, people, rect

from clowdsafe import engine
from clowdsafe.model import Project


def make(seed):
    r = random.Random(seed)
    w, hall, depth = r.randint(30, 90), r.choice([4, 6, 8, 12, 16]), r.randint(6, 14)
    h, levels, floors, links = 2 * depth + hall, r.randint(1, 4), [], []
    for k in range(levels):
        rooms, doors = [], []
        for side, (y0, y1, edge) in enumerate(((0, depth, 2), (depth + hall, h, 0))):
            x = 0
            while x < w - 3:
                rw = min(r.randint(4, 22), w - x)
                if r.random() < 0.92:
                    rid = f"r{k}_{side}_{x}"
                    rooms.append({"id": rid, "name": rid, "points": rect(x, y0, x + rw, y1), "kind": r.choice(["shop", "shop", "food"]), "draw": r.choice([0.5, 1, 3])})
                    doors += [{"id": f"{rid}d{j}", "host": rid, "edge": edge, "t": r.random(), "width": min(r.choice([0.9, 1.0, 1.2, 1.6, 2.4]), rw - 0.5)} for j in range(r.choice([1, 1, 2]))]
                x += rw
        f = {"id": f"f{k}", "name": f"Floor {k}", "height": r.choice([3, 4, 5, 6]), "outline": rect(0, 0, w, h), "rooms": rooms, "doors": doors, "exits": []}
        if k == 0 or r.random() < 0.15:
            f["exits"] = [{"id": f"e{k}_{e}", "name": f"Exit {k}.{e}", "edge": e, "t": 0.5, "width": r.choice([0.9, 1.2, 2, 3]), "main": r.random() < 0.6} for e in r.sample([1, 3], r.randint(1, 2))]
        floors.append(f)
    for k in range(levels - 1):
        for n in range(r.randint(1, 3)):
            esc = r.random() < 0.3
            links.append({"id": f"s{k}_{n}", "name": f"S{k}.{n}", "kind": "escalator" if esc else "stair", "shape": "straight" if esc else r.choice(["straight", "turning"]),
                          "state": r.choice(["down", "up", "stopped"]) if esc else "open", "width": r.choice([0.9, 1.2, 1.8, 2.4]) if not esc else 1.0,
                          "x": r.randint(8, w - 8), "y": depth + hall / 2 + r.choice([-1, 0, 1]), "rot": r.choice([90, 270]), "lower": f"f{k}"})
    return Project.model_validate({"id": "t", "name": "Random", "versions": [{"id": "v", "name": "V", "floors": floors, "links": links}],
                                   "people": {"count": r.choice([50, 200, 500, 900]), "react_s": r.choice([0, 10, 45]), "corridor": r.random() * 0.5, "regulars": r.random()}})


def one(seed):
    p = make(seed)
    t = time.time()
    b = geometry.check(p, p.versions[0])
    if not b.ok:
        return seed, "not runnable", b.issues[0]["text"], 0
    try:
        r, _ = engine.Run(b, people.draw(b, p.people, seed)).run()
    except Exception as err:  # noqa: BLE001
        return seed, "ERROR", repr(err)[:200], time.time() - t
    return seed, "stuck" if r["failed"] else "ok", f"{r['people']} people, {r['failed'] or r['all_out_s']}, remedies {r['remedies']}", time.time() - t


if __name__ == "__main__":
    n, first = int(sys.argv[1]) if len(sys.argv) > 1 else 60, int(sys.argv[2]) if len(sys.argv) > 2 else 1
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(one, range(first, first + n)))
    for x in res:
        if x[1] in ("ERROR", "stuck"):
            print(*x)
    print({k: sum(x[1] == k for x in res) for k in ("ok", "not runnable", "stuck", "ERROR")})
