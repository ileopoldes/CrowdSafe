"""The invented two-floor mall that ClowdSafe starts with (decision Q6), and an empty building."""
from __future__ import annotations

from .model import Project


def _rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _row(floor, names, y0, y1, door_edge, x0=0.0, widths=None, door=2.0):
    """A row of shops side by side; door_edge 0 is the upper side of a shop on the plan, 2 the lower one."""
    rooms, doors, x = [], [], x0
    for i, (name, w) in enumerate(zip(names, widths)):
        if name is None:  # a passage between two shops
            x += w
            continue
        rid = f"{floor}r{int(y0)}_{i}"
        food = name in ("Food hall", "Café", "Pizzeria", "Noodle bar", "Bakery")
        closed = name in ("Storage", "Plant room")
        big = w >= 18
        rooms.append({"id": rid, "name": name, "kind": "closed" if closed else "food" if food else "shop",
                      "points": _rect(x, y0, x + w, y1), "draw": 2.5 if food else 1.0})
        if not closed:
            for n, t in enumerate((0.25, 0.75) if big else (0.5,)):
                doors.append({"id": f"{rid}d{n}", "host": rid, "edge": door_edge, "t": t, "width": 2.4 if big else door})
        x += w
    return rooms, doors


def sample_project(pid: str = "example-mall") -> dict:
    w, h = 96, 48
    g1, d1 = _row("g", ["Supermarket", "Pharmacy", None, "Books", "Shoes", "Phones", "Toys"], 0, 14, 2, 0, [28, 12, 4, 12, 14, 12, 14])
    g2, d2 = _row("g", ["Fashion House", "Optician", "Bakery", None, "Gifts", "Café", "Storage"], 34, 48, 0, 0, [26, 10, 10, 4, 12, 16, 18])
    u1, e1 = _row("u", ["Sportswear", "Kids' clothes", "Jeweller", "Home & Living", "Hairdresser"], 0, 14, 2, 0, [26, 14, 10, 26, 20])
    u2, e2 = _row("u", ["Food hall", "Pizzeria", "Noodle bar", "Electronics", "Plant room"], 34, 48, 0, 0, [30, 12, 12, 26, 16])
    version = {
        "id": "v1", "name": "As built",
        "floors": [
            {"id": "ground", "name": "Ground floor", "height": 5, "outline": _rect(0, 0, w, h), "rooms": g1 + g2, "doors": d1 + d2,
             "voids": [], "walls": [],
             "exits": [
                 {"id": "xw", "name": "West entrance", "edge": 3, "t": 0.5, "width": 4.0, "main": True},
                 {"id": "xe", "name": "East entrance", "edge": 1, "t": 0.5, "width": 3.0, "main": True},
                 {"id": "xn", "name": "North emergency exit", "edge": 0, "t": 0.4375, "width": 1.6},
                 {"id": "xs", "name": "South emergency exit", "edge": 2, "t": 0.5, "width": 1.6}]},
            {"id": "upper", "name": "Upper floor", "height": 5, "outline": _rect(0, 0, w, h), "rooms": u1 + u2, "doors": e1 + e2,
             "voids": [{"id": "atrium", "points": _rect(44, 20.5, 68, 27.5)}], "walls": [], "exits": []}],
        "links": [
            {"id": "s1", "name": "East stair", "kind": "stair", "shape": "turning", "state": "open", "width": 1.8,
             "x": 84, "y": 24, "rot": 90, "lower": "ground"},
            {"id": "s2", "name": "West stair", "kind": "stair", "shape": "straight", "state": "open", "width": 2.0,
             "x": 14, "y": 24, "rot": 90, "lower": "ground"},
            {"id": "m1", "name": "Escalator down", "kind": "escalator", "state": "down", "width": 1.0,
             "x": 34, "y": 22.6, "rot": 90, "lower": "ground"},
            {"id": "m2", "name": "Escalator up", "kind": "escalator", "state": "up", "width": 1.0,
             "x": 34, "y": 25.4, "rot": 270, "lower": "ground"}]}
    project = {"id": pid, "name": "Example mall", "versions": [version], "people": {"count": 900}, "runs": 10, "seed": 1}
    return Project.model_validate(project).model_dump()


def empty_project(pid: str) -> dict:
    version = {"id": "v1", "name": "Version A", "links": [],
               "floors": [{"id": "f1", "name": "Ground floor", "outline": _rect(0, 0, 60, 30)}]}
    return Project.model_validate({"id": pid, "name": "New building", "versions": [version], "people": {"count": 200}}).model_dump()
