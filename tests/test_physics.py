"""Q-4 and Q-5: the product engine must behave as the studies say. These take a few minutes."""
import json
from concurrent.futures import ProcessPoolExecutor
from statistics import fmean

import pytest
from helpers import ROOT, project, rect, simulate

# In the study the exit let people vanish right behind the door and passed about 1.7 people per metre
# and second instead of 1.3 (see docs/challenges.md, C2). A 2.1 m exit lets as many out here as 1.6 m did there.
STUDY_EXIT = 2.1
STUDY = json.loads((ROOT / "research/results/p7_stairs.json").read_text())["buildings"]


def door_flow(args):
    width, seed = args
    p = project([{"outline": rect(0, 0, 10, 10), "exits": [{"id": "e", "edge": 2, "t": 0.5, "width": width}]}],
                people={"count": 150, "react_s": 0})
    r, _ = simulate(p, seed)
    assert not r["failed"]
    first, last = (next(s for s, out in r["curve"] if out >= k) for k in (20, 120))
    return 100 / (last - first) / width


@pytest.mark.parametrize("width", [1.0, 1.2, 1.6, 2.4])
def test_doors_pass_a_realistic_flow(width):
    with ProcessPoolExecutor(4) as ex:
        flows = list(ex.map(door_flow, [(width, s) for s in range(1, 9)]))
    print(width, round(fmean(flows), 3))
    assert 1.2 <= fmean(flows) <= 1.4, flows


def p7_building(floors, width, turn):
    """The buildings of experiment P7, drawn with the product's own parts."""
    length = 12.0
    height = length / 1.8
    people = {"count": 150 * floors, "react_s": 0, "corridor": 1}
    if turn:
        shaft = rect(20 - 0.1 - 2 * width - 0.3, 20, 19.9, 20 + 6 + width)
        up = {"outline": [[0, 0], [20, 0], [20, 20], [shaft[1][0], 20], shaft[2], shaft[3], [shaft[0][0], 20], [0, 20]]}
        down = {"outline": up["outline"], "exits": [{"id": "e", "edge": 7, "t": 0.09, "width": STUDY_EXIT}]}
        link = {"id": "s", "kind": "stair", "shape": "turning", "width": width, "x": (shaft[0][0] + shaft[1][0]) / 2,
                "y": 20 + (6 + width) / 2, "rot": 0, "lower": "f0"}
        return project([{**down, "height": height}, up], [link], people=people)
    # straight stairs on alternating sides, every floor shifted by 32 m as in P7 (top floor first there)
    levels, links = [], []
    for k in range(floors):  # k = 0 is the top floor
        y = 200 - 32 * k
        a = 1 if k % 2 else 19 - width  # stair leaving this floor
        c = 1 if (k - 1) % 2 else 19 - width  # stair arriving on it
        pts = [[0, y]]
        if k < floors - 1:
            pts += [[a, y], [a, y - 12], [a + width, y - 12], [a + width, y]]
            links.append({"id": f"s{k}", "kind": "stair", "shape": "straight", "width": width, "x": a + width / 2, "y": y - 6,
                          "rot": 0, "lower": f"f{floors - 2 - k}"})
        pts += [[20, y], [20, y + 20]]
        if k:
            pts += [[c + width, y + 20], [c + width, y + 32], [c, y + 32], [c, y + 20]]
        pts += [[0, y + 20]]
        f = {"outline": pts, "height": height}
        if k == floors - 1:
            f["exits"] = [{"id": "e", "edge": pts.index([20, y]), "t": 1.8 / 20, "width": STUDY_EXIT}]
        levels.append(f)
    return project(levels[::-1], links, people=people)


def run_p7(args):
    *case, seed = args
    r, _ = simulate(p7_building(*case), seed)
    assert not r["failed"], r["failed"]
    return r["floors"][-1]["clear_s"], r["all_out_s"]


@pytest.mark.parametrize("case", [(2, 1.6, False), (2, 1.2, True), (2, 1.6, True), (3, 2.0, False)])
def test_linked_floors_agree_with_a_fully_simulated_stair(case):
    ref = next(x for x in STUDY if (x["floors"], x["width_m"], x["turn"]) == case)
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(run_p7, [(*case, s) for s in range(1, 9)]))
    clear, empty = fmean(r[0] for r in res), fmean(r[1] for r in res)
    print(case, "top floor", round(clear), "study", ref["top_clear_full_s"], "| building", round(empty), "study", ref["empty_full_s"])
    assert empty == pytest.approx(ref["empty_full_s"], rel=0.05)
    assert clear == pytest.approx(ref["top_clear_full_s"], rel=0.10)
