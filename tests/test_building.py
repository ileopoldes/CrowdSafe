"""B1 to B5: the building file, stairs, escalators, exits and the checks before a run."""
from statistics import fmean

import pytest
from helpers import mall, project, rect, simulate, texts

from clowdsafe import sample
from clowdsafe.model import Project

STAIR = {"id": "s", "name": "Stair", "kind": "stair", "width": 1.6, "x": 10, "y": 10, "rot": 90, "lower": "f0"}
EXIT = {"id": "e", "name": "Main exit", "edge": 2, "t": 0.5, "width": 2.0}
SHOP = {"id": "r", "name": "Bookshop", "points": rect(0, 0, 8, 6)}
FLOOR = {"outline": rect(0, 0, 30, 20)}


def two_floors(link=None, people=None):
    return project([{**FLOOR, "exits": [EXIT]}, FLOOR], [link or STAIR], people=people or {"count": 120, "react_s": 0})


def test_b1_the_sample_mall_survives_saving_and_reopening():
    p = Project.model_validate(sample.sample_project())
    assert Project.model_validate_json(p.model_dump_json()) == p
    assert len(p.versions[0].floors) == 2 and sum(len(f.rooms) for f in p.versions[0].floors) >= 20
    assert texts(p) == []


def test_b2_a_stair_queue_stays_on_the_floor_above():
    slow, _ = simulate(two_floors({**STAIR, "width": 1.2}))
    fast, _ = simulate(two_floors({**STAIR, "width": 2.4}))
    q = lambda r: next(x for x in r["passages"] if x["kind"] == "link")
    assert q(slow)["longest_queue"] > 10
    assert slow["floors"][1]["clear_s"] > 1.4 * fast["floors"][1]["clear_s"]
    # no faster than this type of stair allows (P7)
    assert q(slow)["people"] / (q(slow)["last_s"] - q(slow)["first_s"]) < 1.01 * 1.2 * 1.25


@pytest.mark.parametrize("state,works", [("down", True), ("up", False), ("stopped", True), ("closed", False)])
def test_b3_an_escalator_carries_people_its_own_way_only(state, works):
    esc = {**STAIR, "name": "Escalator", "kind": "escalator", "state": state, "width": 1.0}
    p = two_floors(esc, {"count": 40, "react_s": 0})
    if works:
        r, _ = simulate(p)
        assert r["out"] == 40
    else:
        assert "Floor 1 has no way out: add an exit or a stair that people can use." in texts(p, "error")


def test_b3_a_stopped_escalator_behaves_as_a_stair():
    stair, _ = simulate(two_floors({**STAIR, "width": 1.2}))
    stopped, _ = simulate(two_floors({**STAIR, "kind": "escalator", "state": "stopped", "width": 1.2}))
    assert stopped["curve"] == stair["curve"]


def test_people_can_leave_upwards_from_a_basement():
    p = project([FLOOR, {**FLOOR, "exits": [EXIT]}], [STAIR], people={"count": 60, "react_s": 0})
    r, _ = simulate(p)
    assert r["out"] == 60 and r["floors"][0]["clear_s"] > 0


def test_b4_closing_an_exit_changes_where_people_go():
    d = mall(count=200)
    before, _ = simulate(Project.model_validate(d))
    west = next(e for e in d["versions"][0]["floors"][0]["exits"] if e["id"] == "xw")
    west["open"] = False
    after, _ = simulate(Project.model_validate(d))
    used = lambda r, ref: next(x["people"] for x in r["passages"] if x["ref"] == ref)
    assert used(before, "xw") > 50 and used(after, "xw") == 0
    assert used(after, "xe") > used(before, "xe")
    assert after["out"] == 200


def test_b5_each_mistake_is_named_and_placed():
    shop_with_door = {"rooms": [SHOP], "doors": [{"id": "d", "host": "r", "edge": 2, "t": 0.5, "width": 0.8}]}
    assert texts(project([{**FLOOR, "exits": [EXIT], "rooms": [SHOP]}])) == ["Bookshop on Floor 0 cannot be reached: it has no door."]
    assert texts(project([{**FLOOR, "exits": [EXIT], **shop_with_door}])) == ["Bookshop has a door of 0.8 m, under your limit of 0.9 m."]
    assert texts(project([{**FLOOR, "exits": [EXIT], **shop_with_door}], rules={"door_min": 0.7})) == []
    assert "There is no open exit in the whole building." in texts(project([FLOOR]))
    assert "Floor 1 has no way out: add an exit or a stair that people can use." in texts(project([{**FLOOR, "exits": [EXIT]}, FLOOR]))
    walled = [{"id": "w", "points": [[10, 0], [10, 20]]}]
    assert any("Main exit" not in t and "cannot be reached" in t for t in texts(project([{**FLOOR, "exits": [EXIT], "walls": walled, "rooms": [SHOP],
                                                                                       "doors": shop_with_door["doors"]}])))


def test_b5_more_mistakes():
    other = {"id": "q", "name": "Café", "points": rect(5, 2, 14, 9)}
    doors = [{"id": "d", "host": "r", "edge": 2, "t": 0.2, "width": 1.2}, {"id": "c", "host": "q", "edge": 1, "t": 0.5, "width": 1.2}]
    assert "Bookshop and Café overlap." in texts(project([{**FLOOR, "exits": [EXIT], "rooms": [SHOP, other], "doors": doors}]))
    assert any("sticks out" in t for t in texts(project([{**FLOOR, "exits": [EXIT], "rooms": [{**SHOP, "points": rect(-3, 0, 5, 6)}]}])))
    assert any("do not fit" in t for t in texts(project([{**FLOOR, "exits": [EXIT]}], people={"count": 5000})))
    bow = {**SHOP, "points": [[0, 0], [8, 6], [8, 0], [0, 6]]}
    assert any("cannot be built" in t for t in texts(project([{**FLOOR, "exits": [EXIT], "rooms": [bow]}])))
    assert any("wider" in t for t in texts(project([{**FLOOR, "exits": [EXIT], "rooms": [SHOP],
                                                     "doors": [{"id": "d", "host": "r", "edge": 1, "t": 0.5, "width": 9}]}])))
    assert any("does not fit inside" in t for t in texts(two_floors({**STAIR, "x": 1})))
    # a stair whose foot is right against a wall
    assert any("Stair cannot be reached on Floor 0" in t for t in texts(two_floors({**STAIR, "x": 30 - 4.5})))


def test_a_shop_door_passes_a_realistic_flow():
    """Doors inside the building have no limit of their own: the crowd itself produces the flow."""
    flows = []
    for seed in range(1, 5):
        room = {"id": "r", "name": "Hall", "points": rect(0, 0, 10, 10), "fixed": 150}
        p = project([{"outline": rect(0, 0, 30, 20), "rooms": [room], "doors": [{"id": "d", "host": "r", "edge": 2, "t": 0.5, "width": 1.2}],
                      "exits": [{"id": "e", "edge": 2, "t": 0.5, "width": 8}]}], people={"count": 150, "react_s": 0})
        r, _ = simulate(p, seed)
        door = next(x for x in r["passages"] if x["kind"] == "door")
        assert door["people"] >= 150
        flows.append(150 / (door["last_s"] - door["first_s"]) / 1.2)
    assert 1.1 <= fmean(flows) <= 1.45, flows


def test_people_use_one_narrow_stair_in_both_directions():
    """Exits on both floors and visitors who only know the one on the other floor: they must get past each other."""
    up = {**FLOOR, "exits": [{"id": "u", "name": "Upper exit", "edge": 0, "t": 0.5, "width": 2.0, "main": True}]}
    p = project([{**FLOOR, "exits": [{**EXIT, "main": True}]}, up], [{**STAIR, "width": 0.9}], people={"count": 160, "react_s": 5, "regulars": 0})
    for seed in (1, 2, 3):
        r, _ = simulate(p, seed)
        link = next(x for x in r["passages"] if x["kind"] == "link")
        assert r["failed"] is None and r["out"] == 160 and link["people"] > 40


def test_b5_a_stair_through_a_wall_is_a_mistake():
    p = project([{**FLOOR, "exits": [EXIT]}, {**FLOOR, "rooms": [{**SHOP, "points": rect(0, 0, 10, 10)}],
                                              "doors": [{"id": "d", "host": "r", "edge": 2, "t": 0.2, "width": 1.2}]}], [STAIR])
    assert any("Stair stands across a wall of Bookshop on Floor 1" in t for t in texts(p, "error"))
