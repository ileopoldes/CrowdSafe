"""P-1 to P-5, R2, R3, R5, R6 and Q-1 to Q-3."""
import copy
import json

import numpy as np
import pytest
from helpers import mall, project, rect, simulate

from clowdsafe import analysis, engine, geometry, occupancy, people
from clowdsafe.model import People, Project


def crowd(d, seed=1, version=0):
    p = Project.model_validate(d)
    b = geometry.check(p, p.versions[version])
    assert b.ok, b.issues
    return b, people.draw(b, p.people, seed)


def frames(result, raw):
    n = result["people"]
    a = np.frombuffer(raw, np.uint8).reshape(result["frames"], 5 * n)
    xy = a[:, n:].copy().view("<u2").reshape(result["frames"], 2, n) / 100 - result["origin"]
    return a[:, :n], xy


def test_p1_exactly_the_number_typed_and_the_shops_typed():
    d = mall(count=777)
    d["versions"][0]["floors"][0]["rooms"][0]["fixed"] = 123
    for seed in (1, 2, 3):
        _, c = crowd(d, seed)
        assert len(c) == 777
        assert sum(a == d["versions"][0]["floors"][0]["rooms"][0]["id"] for a in c.area) == 123


def test_p1_attraction_moves_people():
    d = mall(count=1000)
    count = lambda d: sum(a == "ur0_3" for a in crowd(d)[1].area)
    before = count(d)
    next(r for r in d["versions"][0]["floors"][1]["rooms"] if r["id"] == "ur0_3")["draw"] = 4
    assert count(d) > 2 * before


def test_p2_prediction_matches_the_formula_of_p10():
    p = People(mode="predicted", visitors=6000, spread=0.25, moment="hour", hour=18)
    hours, mean = occupancy.expected_inside(p)
    # Little's law: people-hours in the building = visitors x mean stay (those who stay past closing are cut off)
    stay = p.stay_min / 60 * np.exp(occupancy.STAY_SIGMA**2 / 2)
    assert 0.85 * p.visitors * stay < mean.sum() * 0.1 < p.visitors * stay
    rng = np.random.default_rng(1)
    n = np.array([occupancy.headcount(p, rng)[0] for _ in range(3000)])
    m = float(mean[np.abs(hours - 18).argmin()])
    assert n.mean() == pytest.approx(m, rel=0.03)
    assert n.std() == pytest.approx((m + (0.25 * m) ** 2) ** 0.5, rel=0.06)


def test_p3_any_moment_gives_a_spread_of_headcounts():
    at = lambda moment: [len(crowd(mall(mode="predicted", visitors=4000, spread=0, moment=moment), s)[1]) for s in range(12)]
    assert np.std(at("any")) > 3 * np.std(at("busiest"))
    assert max(at("any")) <= max(at("busiest")) * 1.1


def test_p4_regulars_use_more_doors():
    def emergency(share):
        b, c = crowd(mall(count=600, regulars=share))
        r = engine.Routes(b)
        goals = [b.exits[r.choose(int(f), (x, y), k)[0]].id for f, x, y, k in zip(c.floor, c.x, c.y, c.knows)]
        return sum(g in ("xn", "xs") for g in goals)
    assert emergency(1.0) > 3 * emergency(0.0)


def test_p5_reaction_times_follow_the_setting():
    _, c = crowd(mall(count=1500, react_s=60, react_spread="typical"))
    assert np.median(c.delay) == pytest.approx(60, rel=0.08)
    _, alike = crowd(mall(count=1500, react_s=60, react_spread="alike"))
    assert np.quantile(alike.delay, 0.95) < np.quantile(c.delay, 0.95)


@pytest.fixture(scope="module")
def finished():
    return simulate(Project.model_validate(mall(count=250)))


def test_r2_and_q1_nobody_is_missing_in_any_frame(finished):
    r, raw = finished
    floor, xy = frames(r, raw)
    out = (floor == 255).sum(1)
    on_screen = ((floor == 0) | (floor == 1)).sum(1)
    assert (on_screen + out == 250).all()
    assert [int(v) for v in out] == [c[1] for c in r["curve"]]
    assert (np.diff(out) >= 0).all() and out[0] == 0 and out[-1] == 250
    # nobody jumps: at most a brisk walk between two frames, apart from stepping on and off a stair
    step = np.hypot(*(xy[1:] - xy[:-1]).transpose(1, 0, 2))
    same = (floor[1:] == floor[:-1]) & (floor[1:] != 255)
    assert np.quantile(step[same], 0.99) < 1.1 and step[same].max() < 3


def test_r3_numbers_agree_with_each_other(finished):
    r, _ = finished
    assert sum(p["people"] for p in r["passages"] if p["kind"] == "exit") == 250
    assert r["half_out_s"] <= r["most_out_s"] <= r["all_out_s"] == r["end_s"]
    upstairs = r["floors"][1]["people"]
    assert sum(p["people"] for p in r["passages"] if p["kind"] == "link") == upstairs


def test_q3_same_seed_same_file_other_seed_other_file():
    p = Project.model_validate(mall(count=120))
    a, b, c = simulate(p, 5), simulate(p, 5), simulate(p, 6)
    assert json.dumps(a[0]) == json.dumps(b[0]) and a[1] == b[1]
    assert a[1] != c[1]


def test_r5_crowding_matches_a_count_by_hand():
    """People waiting in a small room for a long time: count heads per square metre from the recorded positions."""
    room = {"id": "r", "name": "Lobby", "points": rect(0, 0, 5, 5), "fixed": 45}
    p = project([{"outline": rect(0, 0, 20, 10), "rooms": [room], "doors": [{"id": "d", "host": "r", "edge": 1, "t": 0.5, "width": 1.2}],
                  "exits": [{"id": "e", "edge": 1, "t": 0.5, "width": 2}]}], people={"count": 45, "react_s": 20, "react_spread": "alike"})
    r, raw = simulate(p)
    floor, xy = frames(r, raw)
    xy = np.rint(xy * 100).astype(int)  # whole centimetres
    seen = {}
    for f, (x, y) in zip(floor, xy):
        cells = {}
        for i in range(45):
            if f[i] == 0:
                c = int(x[i]) // 100, int(y[i]) // 100
                cells[c] = cells.get(c, 0) + 1
        for c, n in cells.items():
            if n >= 3:
                seen[c] = seen.get(c, 0) + 0.5
    got = {(x, y): s3 for x, y, s2, s3, *_ in r["floors"][0]["crowded"] if s3}
    assert seen and seen == got


def test_versions_get_the_same_people():
    d = mall(count=400)
    d["versions"].append(copy.deepcopy(d["versions"][0]) | {"id": "v2", "name": "Wider exit"})
    for o in d["versions"][1]["floors"][0]["exits"]:
        if o["id"] == "xn":
            o["width"] = 3.0
    (_, a), (_, b) = crowd(d, 3, 0), crowd(d, 3, 1)
    same = np.isclose(a.x, b.x) & np.isclose(a.y, b.y)
    assert len(a) == len(b) and same.mean() > 0.7 and (a.speed == b.speed).all() and (a.delay == b.delay).all()


def test_r6_ranges_and_failed_runs():
    good = lambda t: {"failed": None, "people": 10, "half_out_s": t / 2, "most_out_s": t - 1, "all_out_s": t, "remedies": 0,
                      "floors": [{"id": "f", "name": "F", "people": 10, "clear_s": t, "clear_with_margin_s": t}], "passages": [],
                      "curve": [[0, 0], [0.5, 10]]}
    bad = good(5) | {"failed": "3 people got stuck", "all_out_s": None}
    s = analysis.summary([good(250), good(330), good(300), bad])
    assert s["all_out_s"] == {"low": 250, "middle": 300, "high": 330, "runs": 3}
    assert s["failed"] == 1 and s["runs"] == 4
    assert analysis.summary([bad])["failed"] == 1


def test_q2_a_stuck_crowd_is_a_failed_run(monkeypatch):
    monkeypatch.setattr(engine, "STUCK_AFTER", 5.0)
    monkeypatch.setattr(engine.Run, "_through_exit", lambda self, i, e: None)  # a door that never lets anybody out
    p = project([{"outline": rect(0, 0, 10, 10), "exits": [{"id": "e", "edge": 2, "t": 0.5, "width": 1}]}], people={"count": 5, "react_s": 0})
    r, _ = simulate(p)
    assert "got stuck" in r["failed"] and r["all_out_s"] is None and r["out"] == 0 and len(r["stuck_at"]) == 5


def test_r4_a_bottleneck_needs_proof():
    runs = lambda *t: [{"failed": None, "most_out_s": x} for x in t]
    assert analysis.verdict(runs(300, 310, 305, 320, 300), runs(250, 262, 251, 270, 249))["answer"] == "bottleneck"
    assert analysis.verdict(runs(300, 310, 305, 320, 300), runs(299, 312, 304, 321, 300))["answer"] == "not"
    assert analysis.verdict(runs(300), runs(200))["answer"] == "unknown"
