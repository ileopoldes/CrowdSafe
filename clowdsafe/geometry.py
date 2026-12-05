"""From the drawn building to walkable areas, and the checks shown before a run (requirement B5).

A floor is its outline minus wall strips, blocked areas and stair footprints, plus the gaps of
doors, exits and stair openings. JuPedSim needs one connected area per floor, so rooms that cannot
be reached are found here and reported by name.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import shapely
from shapely import LineString, Point, Polygon, box
from shapely.affinity import rotate, translate
from shapely.ops import unary_union

from .assumptions import RADIUS, STAIR_PLACES, STAIR_RUN
from .model import Link, Project, Version

HALF_WALL = 0.1
CLEAR = RADIUS + 0.03  # a body needs this much on each side of its centre
PER_M2 = 3.0  # more people than this cannot be placed at the start
flat = dict(cap_style="flat", join_style="mitre")


@dataclass
class Opening:
    """Where a stair or escalator meets a floor."""

    link: str
    floor: int
    stub: Polygon
    zone: Polygon  # people who reach this part step onto the stair
    target: tuple[float, float]
    places: list[tuple[float, float]]  # where arriving people appear
    front: tuple[float, float]


@dataclass
class LinkGeo:
    link: Link
    lower: int
    upper: int
    footprint: Polygon
    length: float  # walking line, measured flat
    places: int
    path: list[tuple[float, float]]  # from the lower to the upper opening
    openings: dict[int, Opening] = field(default_factory=dict)  # by floor index


@dataclass
class ExitGeo:
    id: str
    name: str
    floor: int
    width: float
    open: bool
    main: bool
    passage: Polygon
    zone: Polygon  # people who reach this part are out
    centre: tuple[float, float]
    target: tuple[float, float]


@dataclass
class DoorGeo:
    id: str
    host: str
    floor: int
    width: float
    gap: Polygon
    centre: tuple[float, float]


@dataclass
class Area:
    """Somewhere people can be at the start: a room, or the corridors of a floor."""

    id: str
    name: str
    floor: int
    shape: shapely.Geometry
    draw: float
    fixed: int | None
    corridor: bool
    capacity: int


@dataclass
class Building:
    version: Version
    walk: list[Polygon | None] = field(default_factory=list)
    doors: list[DoorGeo] = field(default_factory=list)
    exits: list[ExitGeo] = field(default_factory=list)
    links: list[LinkGeo] = field(default_factory=list)
    areas: list[Area] = field(default_factory=list)
    rooms: list[dict[str, Polygon]] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i["level"] == "error" for i in self.issues)

    def issue(self, level, text, floor=None, ref=None, at=None):
        self.issues.append({"level": level, "text": text, "ref": ref,
                            "floor": self.version.floors[floor].id if floor is not None else None,
                            "at": [round(c, 2) for c in at] if at else None})


def edge_of(points, i, closed=True):
    n = len(points)
    return points[i % n], points[(i + 1) % n]


def on_edge(a, b, t, width):
    """Centre of an opening on a wall, pushed in from the corners so that it fits, and the wall direction."""
    length = math.dist(a, b) or 1e-9
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    s = min(max(t * length, width / 2), length - width / 2) if width <= length else length / 2
    return (a[0] + ux * s, a[1] + uy * s), (ux, uy), length


def strip(centre, u, width, back, front):
    """Rectangle centred on a wall point: `width` along the wall, from -back to +front across it."""
    (cx, cy), (ux, uy) = centre, u
    nx, ny = -uy, ux
    h = width / 2
    return Polygon([(cx + ux * a + nx * b, cy + uy * a + ny * b) for a, b in ((-h, -back), (h, -back), (h, front), (-h, front))])


def place(geom, link: Link):
    return translate(rotate(geom, link.rot, origin=(0, 0)), link.x, link.y)


def link_geometry(link: Link, lower: int, height: float) -> LinkGeo:
    w, run = link.width, height * STAIR_RUN
    if link.shape == "turning":
        flight = run / 2
        total_w, total_l, length = 2 * w + 0.3, flight + w, 2 * flight + w + 0.3
        y0 = -total_l / 2
        xa, xb = -(w + 0.3) / 2, (w + 0.3) / 2
        ends = ((xa, y0, 1), (xb, y0, 1))
        path = [(xa, y0), (xa, y0 + flight + w / 2), (xb, y0 + flight + w / 2), (xb, y0)]
    else:
        total_w, total_l, length = w, run, run
        ends = ((0, -run / 2, 1), (0, run / 2, -1))
        path = [(0, -run / 2), (0, run / 2)]
    pt = lambda x, y: (lambda g: (g.x, g.y))(place(Point(x, y), link))
    geo = LinkGeo(link, lower, lower + 1, place(box(-total_w / 2, -total_l / 2, total_w / 2, total_l / 2), link),
                  length, max(1, int(STAIR_PLACES * length * w)), [pt(*p) for p in path])
    n = max(1, int((w - 2 * RADIUS - 0.06) / (2 * RADIUS + 0.05)) + 1)
    for floor, (x, y, s) in zip((lower, lower + 1), ends):  # s: direction into the stair
        rect = lambda a, b: place(box(x - w / 2, min(y + s * a, y + s * b), x + w / 2, max(y + s * a, y + s * b)), link)
        span = w / 2 - RADIUS - 0.03
        xs = [x] if n == 1 else [x - span + 2 * span * i / (n - 1) for i in range(n)]
        geo.openings[floor] = Opening(link.id, floor, rect(-0.25, 1.0), rect(0.45, 1.0), pt(x, y + s * 0.85),
                                      [pt(v, y + s * 0.7) for v in xs], pt(x, y - s * 0.6))
    return geo


def _usable(link: Link) -> bool:
    return link.state != "closed"


def directions(link: Link) -> tuple[bool, bool]:
    """(can be used downwards, can be used upwards)"""
    return link.state in ("open", "stopped", "down"), link.state in ("open", "stopped", "up")


def _poly(points, b, what, floor, ref):
    p = Polygon(points)
    if not p.is_valid or p.area < 0.5:
        b.issue("error", f"{what} has a shape that cannot be built: its sides cross, or it is too small.", floor, ref,
                points[0])
        return None
    return p


def build(version: Version, rules=None) -> Building:
    b = Building(version)
    index = {f.id: i for i, f in enumerate(version.floors)}
    for link in version.links:
        b.links.append(link_geometry(link, index[link.lower], version.floors[index[link.lower]].height))
    for i, f in enumerate(version.floors):
        _floor(b, i, f)
    _escape(b)
    if rules:
        _limits(b, rules)
    for i in range(len(version.floors)):
        _overlaps(b, i)
    return b


def _floor(b: Building, i: int, f):
    outline = _poly(f.outline, b, f"The outline of {f.name}", i, f.id)
    b.rooms.append({})
    if outline is None:
        b.walk.append(None)
        return
    solid, gaps = [], []
    hosts = {}
    for r in f.rooms:
        p = _poly(r.points, b, r.name, i, r.id)
        if p is None:
            continue
        b.rooms[i][r.id] = p
        hosts[r.id] = (r.points, True, r.name)
        if p.difference(outline.buffer(0.05)).area > 0.05:
            b.issue("error", f"{r.name} sticks out of {f.name}.", i, r.id, p.representative_point().coords[0])
        solid.append(p.exterior.buffer(HALF_WALL, **flat))
    for v in f.voids:
        p = _poly(v.points, b, "A blocked area", i, v.id)
        if p is not None:
            solid.append(p)
    for w in f.walls:
        hosts[w.id] = (w.points, False, "a wall")
        if math.dist(*w.points) > 0.05:
            solid.append(LineString(w.points).buffer(HALF_WALL, cap_style="square"))
    voids = unary_union([Polygon(v.points) for v in f.voids if Polygon(v.points).is_valid] or [Polygon()])
    for d in f.doors:
        if d.host not in hosts:
            b.issue("error", "A door is not on any wall. Delete it or put it on a wall.", i, d.id)
            continue
        pts, closed, host_name = hosts[d.host]
        if not closed and d.edge != 0 or d.edge >= len(pts):
            b.issue("error", f"A door of {host_name} is not on any wall. Delete it.", i, d.id)
            continue
        a, c = edge_of(pts, d.edge)
        centre, u, length = on_edge(a, c, d.t, d.width)
        if d.width > length + 1e-6:
            b.issue("error", f"A door of {host_name} is wider ({d.width:g} m) than its wall ({length:.1f} m).", i, d.id, centre)
        gap = strip(centre, u, min(d.width, length), 0.25, 0.25)
        gaps.append(gap.intersection(outline))
        b.doors.append(DoorGeo(d.id, d.host, i, d.width, gap, centre))
    blocked = []
    for k in b.links:
        if i in k.openings:
            blocked.append(k.footprint.buffer(HALF_WALL, **flat))
            if k.footprint.difference(outline.buffer(0.05)).area > 0.05:
                b.issue("error", f"{k.link.name} does not fit inside {f.name}.", i, k.link.id, (k.link.x, k.link.y))
    inside = outline.difference(unary_union(solid + blocked)) if solid or blocked else outline
    if gaps:
        inside = inside.union(unary_union(gaps).difference(unary_union([voids, *blocked])))
    for k in b.links:
        if i in k.openings and _usable(k.link):
            inside = inside.union(k.openings[i].stub.intersection(outline))
    exits = []
    ccw = outline.exterior.is_ccw
    for e in f.exits:
        if e.edge >= len(f.outline):
            b.issue("error", f"{e.name} is not on an outside wall. Delete it.", i, e.id)
            continue
        a, c = edge_of(f.outline, e.edge)
        centre, u, length = on_edge(a, c, e.t, e.width)
        if e.width > length + 1e-6:
            b.issue("error", f"{e.name} is wider ({e.width:g} m) than its wall ({length:.1f} m).", i, e.id, centre)
            continue
        out = (lambda near, far: strip(centre, u, e.width, far, -near)) if ccw else (lambda near, far: strip(centre, u, e.width, -near, far))
        passage, zone = out(-0.35, 1.4), out(0.3, 1.4)
        if zone.intersection(outline).area > 0.05:
            b.issue("error", f"{e.name} opens back into the building.", i, e.id, centre)
            continue
        g = ExitGeo(e.id, e.name, i, e.width, e.open, e.main, passage, zone, centre, out(0.7, 1.0).centroid.coords[0])
        exits.append(g)
        if e.open:
            inside = inside.union(passage)
    inside = shapely.set_precision(inside, 0.001)
    # connected part a body can really walk through
    slim = inside.buffer(-CLEAR, join_style="mitre")  # square corners: round ones make the engine slow
    parts = [p for p in getattr(slim, "geoms", [slim]) if p.area > 0.05]
    if not parts:
        b.issue("error", f"There is nowhere to walk on {f.name}.", i, f.id, outline.representative_point().coords[0])
        b.walk.append(None)
        return
    marks = [Point(e.target) for e in exits if e.open] + [Point(k.openings[i].target) for k in b.links if i in k.openings and _usable(k.link)]
    main = max(parts, key=lambda p: (sum(p.distance(m) < 0.3 for m in marks), p.area))
    bodies = [p for p in getattr(inside, "geoms", [inside]) if p.intersects(main)]
    walk = max(bodies, key=lambda p: p.intersection(main).area)
    # fill slots narrower than a body, for example between a stair and a wall: people would get wedged in
    walk = shapely.set_precision(main.buffer(CLEAR, join_style="mitre", mitre_limit=2).intersection(walk).simplify(0.003), 0.001)
    walk = max(getattr(walk, "geoms", [walk]), key=lambda p: p.area)
    b.walk.append(walk)
    reach = main.buffer(0.05)
    for e in exits:
        if e.open and not reach.intersects(Point(e.target).buffer(0.3)):
            b.issue("error", f"{e.name} cannot be reached from the rest of {f.name}.", i, e.id, e.centre)
        b.exits.append(e)
    for k in b.links:
        if i in k.openings and _usable(k.link) and not reach.intersects(Point(k.openings[i].target).buffer(0.15)):
            b.issue("error", f"{k.link.name} cannot be reached on {f.name}. Leave free space in front of it, and check that nothing cuts the corridor in two.", i, k.link.id,
                    k.openings[i].front)
    keep_out = [Point(d.centre).buffer(d.width / 2 + 0.5) for d in b.doors if d.floor == i]
    keep_out += [Point(e.centre).buffer(e.width / 2 + 0.8) for e in exits]
    keep_out += [Point(k.openings[i].front).buffer(k.link.width / 2 + 0.6) for k in b.links if i in k.openings]
    keep_out = unary_union(keep_out) if keep_out else Polygon()
    stand = main.buffer(-0.03).intersection(outline)
    for r in f.rooms:
        p = b.rooms[i].get(r.id)
        if p is None or r.kind == "closed":
            continue
        free = p.buffer(-HALF_WALL - CLEAR)
        got = free.intersection(main)
        if free.is_empty or got.area < 0.5 * free.area:
            has_door = any(d.host == r.id for d in b.doors if d.floor == i)
            why = "its door leads nowhere, or the way is too narrow" if has_door else "it has no door"
            b.issue("error", f"{r.name} on {f.name} cannot be reached: {why}.", i, r.id, p.representative_point().coords[0])
            continue
        spot = stand.intersection(free).difference(keep_out)
        if spot.area < 0.3:
            spot = stand.intersection(free)
        b.areas.append(Area(r.id, r.name, i, spot, r.draw * f.draw, r.fixed, False, int(PER_M2 * spot.area)))
    taken = unary_union([*b.rooms[i].values()]) if b.rooms[i] else Polygon()
    corridor = stand.difference(taken.buffer(CLEAR)).difference(keep_out)
    if corridor.area > 1:
        b.areas.append(Area(f"corridor_{f.id}", f"Corridors of {f.name}", i, corridor, f.draw, None, True, int(PER_M2 * corridor.area)))


def _escape(b: Building):
    """Every floor needs a way to an open exit, on this floor or over stairs."""
    n = len(b.version.floors)
    good = {e.floor for e in b.exits if e.open}
    if not good:
        b.issue("error", "There is no open exit in the whole building.")
        return
    changed = True
    while changed:
        changed = False
        for k in b.links:
            down, up = directions(k.link)
            for a, c, allowed in ((k.upper, k.lower, down), (k.lower, k.upper, up)):
                if allowed and c in good and a not in good:
                    good.add(a)
                    changed = True
    for i in range(n):
        if i not in good:
            f = b.version.floors[i]
            b.issue("error", f"{f.name} has no way out: add an exit or a stair that people can use.", i, f.id)


def _limits(b: Building, rules):
    for d in b.doors:
        if d.width < rules.door_min - 1e-9:
            room = next((r.name for r in b.version.floors[d.floor].rooms if r.id == d.host), "A wall")
            b.issue("warning", f"{room} has a door of {d.width:g} m, under your limit of {rules.door_min:g} m.", d.floor, d.id, d.centre)
    for e in b.exits:
        if e.width < rules.exit_min - 1e-9:
            b.issue("warning", f"{e.name} is {e.width:g} m wide, under your limit of {rules.exit_min:g} m.", e.floor, e.id, e.centre)
    for k in b.links:
        if k.link.kind == "stair" and k.link.width < rules.stair_min - 1e-9:
            b.issue("warning", f"{k.link.name} is {k.link.width:g} m wide, under your limit of {rules.stair_min:g} m.", k.upper,
                    k.link.id, (k.link.x, k.link.y))


def _overlaps(b: Building, i: int):
    f = b.version.floors[i]
    names = {r.id: r.name for r in f.rooms}
    rooms = list(b.rooms[i].items())
    for n, (a, p) in enumerate(rooms):
        for c, q in rooms[n + 1:]:
            if p.intersects(q) and p.intersection(q).area > 0.5:
                b.issue("warning", f"{names[a]} and {names[c]} overlap.", i, a, p.intersection(q).representative_point().coords[0])
        for k in b.links:
            if i in k.openings and 0.02 < k.footprint.intersection(p).area / k.footprint.area < 0.98:
                b.issue("error", f"{k.link.name} stands across a wall of {names[a]} on {f.name}. Move it.", i, k.link.id, (k.link.x, k.link.y))
    here = [k for k in b.links if i in k.openings]
    for n, k in enumerate(here):
        for m in here[n + 1:]:
            if k.footprint.intersection(m.footprint).area > 0.1:
                b.issue("error", f"{k.link.name} and {m.link.name} overlap on {f.name}.", i, k.link.id, (k.link.x, k.link.y))


def check(project: Project, version: Version) -> Building:
    """Everything the user should know before pressing Run."""
    from .occupancy import outlook

    b = build(version, project.rules)
    if not b.areas:
        if b.ok:
            b.issue("error", "There is nowhere for people to be.")
        return b
    p = project.people
    total = outlook(p)
    fixed = sum(a.fixed or 0 for a in b.areas)
    for a in b.areas:
        if a.fixed and a.fixed > a.capacity:
            b.issue("error", f"{a.name} has {a.fixed} people typed in, but there is room for about {a.capacity}.", a.floor, a.id)
    if p.mode == "typed" and fixed > p.count:
        b.issue("error", f"The numbers typed for single shops add up to {fixed}, more than the {p.count} people in the building.")
    room = sum(a.capacity for a in b.areas)
    if total["high"] > room:
        b.issue("error" if p.mode == "typed" else "warning", f"{total['high']} people do not fit: there is room for about {room}.")
    if p.mode == "typed" and fixed < p.count and all(a.fixed is not None or a.draw == 0 for a in b.areas):
        b.issue("error", f"{p.count - fixed} people have nowhere to go: every shop has a typed number or attracts nobody.")
    return b
