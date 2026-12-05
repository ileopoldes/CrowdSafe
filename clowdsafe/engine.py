"""One simulated evacuation: one JuPedSim simulation per floor, joined by stairs and escalators.

The approach and its limits are in docs/challenges.md (C1, C2). Three promises are kept here:
nobody is lost or invented (checked every step), a frozen crowd is a failed run and never counted
as casualties, and the same input always gives the same output.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import jupedsim as jps
import numpy as np
import shapely
import shapely.ops

from .assumptions import (DOOR_FLOW, DT, ESCALATOR_FLOW, ESCALATOR_SPEED, RADIUS, STAIR_FLOW, STAIR_SPEED, TOP_FLOOR_MARGIN,
                          WALK_MEAN)
from .geometry import Building, directions
from .people import Crowd

CYCLE = 0.1  # seconds between two looks at the whole building
FRAME = 0.5  # seconds between two recorded frames
STUCK_AFTER = 180.0
T_MAX = 3600.0
OUT = 255
ORIGIN = 60.0  # added to coordinates so that they fit into unsigned centimetres
LEVELS = (2, 3, 4, 5, 6)  # people per square metre for the crowding map
WAITING, WALKING, ON_LINK, GONE = range(4)


class SimulationError(RuntimeError):
    """The simulation broke one of its own promises."""


def link_flow(link) -> float:
    """Most people per second over a stair or escalator."""
    if link.kind == "escalator" and link.state in ("down", "up"):
        return ESCALATOR_FLOW * link.width
    return STAIR_FLOW[link.shape] * link.width


def crossing_time(geo, speed: float) -> float:
    if geo.link.kind == "escalator" and geo.link.state in ("down", "up"):
        return geo.length / ESCALATOR_SPEED
    return geo.length / (STAIR_SPEED * speed)


class Routes:
    """Walking distances, and the quickest way from any stair to any exit."""

    def __init__(self, b: Building):
        self.b = b
        self.engines = [jps.RoutingEngine(w) if w is not None else None for w in b.walk]
        self.usable = [[] for _ in b.walk]  # per floor: (link index, floor on the other side)
        for i, k in enumerate(b.links):
            down, up = directions(k.link)
            if down:
                self.usable[k.upper].append((i, k.lower))
            if up:
                self.usable[k.lower].append((i, k.upper))
        self.cost, self.next = {}, {}  # (link, floor) -> per exit: seconds, and None (walk to the exit) or a link
        nodes = [(i, f) for i, k in enumerate(b.links) if k.link.state != "closed" for f in k.openings]
        n = len(b.exits)
        walk = {}
        for i, f in nodes:
            a = b.links[i].openings[f].target
            walk[i, f] = ([self.metres(f, a, e.target) / WALK_MEAN if e.floor == f and e.open else math.inf for e in b.exits],
                          {m: self.metres(f, a, b.links[m].openings[f].target) / WALK_MEAN for m, _ in self.usable[f]})
            self.cost[i, f] = list(walk[i, f][0])
            self.next[i, f] = [None] * n
        for _ in range(len(nodes) + 1):
            changed = False
            for i, f in nodes:
                for m, other in self.usable[f]:
                    if m == i:
                        continue
                    step = walk[i, f][1][m] + crossing_time(b.links[m], WALK_MEAN)
                    for e in range(n):
                        c = step + self.cost[m, other][e]
                        if c < self.cost[i, f][e] - 1e-6:
                            self.cost[i, f][e], self.next[i, f][e], changed = c, m, True
            if not changed:
                break

    def metres(self, floor, a, c) -> float:
        pts = self.engines[floor].compute_waypoints(a, c)
        return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))

    def choose(self, floor: int, at, knows) -> tuple[int, int | None]:
        """(exit, first stair or None) with the shortest way among the open exits this person knows."""
        b = self.b
        cost = [self.metres(floor, at, e.target) / WALK_MEAN if e.floor == floor and e.open else math.inf for e in b.exits]
        via: list[int | None] = [None] * len(cost)
        for m, other in self.usable[floor]:
            step = self.metres(floor, at, b.links[m].openings[floor].target) / WALK_MEAN + crossing_time(b.links[m], WALK_MEAN)
            for e, rest in enumerate(self.cost[m, other]):
                if step + rest < cost[e]:
                    cost[e], via[e] = step + rest, m
        known = [e for e in range(len(cost)) if knows[e] and cost[e] < math.inf]
        # nobody they know is open: they are shown to the nearest exit that is
        e = min(known or range(len(cost)), key=cost.__getitem__)
        if cost[e] == math.inf:
            raise SimulationError("A person has no way out although the checks passed.")
        return e, via[e]


@dataclass
class Watch:
    """Remedy for artificial freezes (P8): people stuck in a passage briefly turn sideways."""

    floor: int
    zone: shapely.Geometry
    wait: float
    seen: dict
    next_look: float


class Run:
    def __init__(self, b: Building, crowd: Crowd, progress=None):
        self.b, self.c, self.progress = b, crowd, progress
        self.n = len(crowd)
        self.routes = Routes(b)
        self.t = 0.0
        self.state = np.zeros(self.n, np.uint8)
        self.floor = crowd.floor.astype(int).copy()
        self.pos = np.column_stack([crowd.x, crowd.y]).astype(float)
        self.goal = np.zeros(self.n, int)
        self.via: list[int | None] = [None] * self.n
        self.came_by: list[int | None] = [None] * self.n
        self.left_at = np.full(self.n, np.nan)
        self.agent = [0] * self.n
        self.sims, self.who, self.journeys, self.steer = [], [], [], []
        for f, walk in enumerate(b.walk):
            sim = jps.Simulation(model=jps.CollisionFreeSpeedModel(), geometry=walk, dt=DT)
            j = {}
            for i, e in enumerate(b.exits):
                if e.floor == f and e.open:
                    s = sim.add_waypoint_stage(e.target, 0.05)
                    j["exit", i] = (sim.add_journey(jps.JourneyDescription([s])), s)
            for i, _ in self.routes.usable[f]:
                s = sim.add_waypoint_stage(b.links[i].openings[f].target, 0.05)
                j["link", i] = (sim.add_journey(jps.JourneyDescription([s])), s)
            s = sim.add_direct_steering_stage()
            self.steer.append((sim.add_journey(jps.JourneyDescription([s])), s))
            self.sims.append(sim)
            self.who.append({})
            self.journeys.append(j)
        for p in range(self.n):
            f = int(self.floor[p])
            self.goal[p], self.via[p] = self.routes.choose(f, tuple(self.pos[p]), crowd.knows[p])
            self._add(p, f, tuple(self.pos[p]), 0.0)
        self.todo = deque(sorted(range(self.n), key=lambda p: (crowd.delay[p], p)))
        self.queues = {(i, f): deque() for f, u in enumerate(self.routes.usable) for i, f in ((i, f) for i, _ in u)}
        self.next_out = [0.0] * len(b.links)
        self.exit_free = [0.0] * len(b.exits)
        self.inside_link = [0] * len(b.links)
        self.walking = [0] * len(b.walk)
        self.last_event = 0.0
        self._watches()
        self._passages()
        self.still_since, self.trail, self.patience, self.aside = {}, {}, {}, {}
        self.small: list[tuple[float, int, int]] = []
        self.remedies = self.rescued = 0
        self.let_out: dict[int, tuple] = {}
        self.two_way = any(all(directions(k.link)) for k in b.links)
        self.inner = [w.buffer(-RADIUS - 0.02) for w in b.walk]
        self.frames: list[bytes] = []
        self.crowded = [{} for _ in b.walk]
        self.floor_last = [None] * len(b.walk)  # last moment somebody stood on the floor itself
        self.last_frame = self.last_door = None

    # -- set-up ----------------------------------------------------------------------------------

    def _add(self, p, f, at, speed):
        key = ("link", self.via[p]) if self.via[p] is not None else ("exit", int(self.goal[p]))
        journey, stage = self.journeys[f][key]
        a = self.sims[f].add_agent(jps.CollisionFreeSpeedModelAgentParameters(
            position=(float(at[0]), float(at[1])), journey_id=journey, stage_id=stage, desired_speed=float(speed), radius=RADIUS))
        self.agent[p] = a
        self.who[f][a] = p

    def _watches(self):
        self.watches = []

        def both(f, shape):
            for grow, wait in ((0.45, 3.0), (1.5, 5.0)):
                z = shape.buffer(grow)
                shapely.prepare(z)
                self.watches.append(Watch(f, z, wait, {}, wait))

        for d in self.b.doors:
            if d.gap.intersects(self.b.walk[d.floor]):
                both(d.floor, d.gap)
        for e in self.b.exits:
            if e.open:
                both(e.floor, e.passage)
        for k in self.b.links:
            if k.link.state != "closed":
                for f, o in k.openings.items():
                    both(f, o.stub)

    def _passages(self):
        """Where time is lost: shop doors, exits, stairs. Also a coarse map telling which shop a place is in."""
        b = self.b
        self.passages = [("door", i) for i in range(len(b.doors))] + [("exit", i) for i in range(len(b.exits))]
        self.passages += [("link", i) for i in range(len(b.links))]
        self.index = {p: i for i, p in enumerate(self.passages)}
        self.lost = np.zeros(len(self.passages))
        self.queue_max = np.zeros(len(self.passages), int)
        self.used = np.zeros(len(self.passages), int)
        self.first = np.full(len(self.passages), np.nan)
        self.last = np.full(len(self.passages), np.nan)
        self.door_map = []
        for f, walk in enumerate(b.walk):
            x0, y0, x1, y1 = walk.bounds
            xs, ys = np.arange(x0, x1, 0.5) + 0.25, np.arange(y0, y1, 0.5) + 0.25
            gx, gy = np.meshgrid(xs, ys, indexing="ij")
            grid = np.full(gx.shape, -1)
            for rid, shape in b.rooms[f].items():
                doors = [(i, d) for i, d in enumerate(b.doors) if d.floor == f and d.host == rid]
                if not doors:
                    continue
                inside = shapely.contains_xy(shape, gx, gy)
                dist = np.stack([np.hypot(gx - d.centre[0], gy - d.centre[1]) for _, d in doors])
                near = np.array([i for i, _ in doors])[dist.argmin(0)]
                grid[inside] = near[inside]
            self.door_map.append((x0, y0, grid))

    # -- one cycle -------------------------------------------------------------------------------

    def _cycle(self):
        t = self.t = round(self.t + CYCLE, 1)
        while self.todo and self.c.delay[self.todo[0]] <= t:
            p = self.todo.popleft()
            f = int(self.floor[p])
            self.state[p] = WALKING
            self.walking[f] += 1
            self.sims[f].agent(self.agent[p]).model.desired_speed = float(self.c.speed[p])
            self.last_event = t
        for f, sim in enumerate(self.sims):
            if not self.walking[f]:
                continue
            self._step(f, sim)
        for i, e in enumerate(self.b.exits):
            if e.open and self.walking[e.floor]:
                self._through_exit(i, e)
        for (i, f), queue in self.queues.items():
            self._enter_link(i, f, queue)
        for (i, f), queue in self.queues.items():
            self._leave_link(i, f, queue)
        self._unfreeze()
        on_links = sum(map(len, self.queues.values()))
        gone = int((self.state == GONE).sum())
        if sum(map(len, self.who)) + on_links + gone != self.n:
            raise SimulationError(f"People were lost or invented at {t} s.")

    def _step(self, f, sim):
        left = round(CYCLE / DT)
        while left:
            try:
                sim.iterate()
                left -= 1
            except RuntimeError as err:  # the movement model pushed somebody a few millimetres into a wall
                if "outside of accessible area" not in str(err) or self.rescued >= 200:
                    raise SimulationError(f"The movement model failed at {self.t} s: {err}") from None
                self._back_inside(f, sim)

    def _back_inside(self, f, sim):
        walk = self.inner[f]
        for a, p in list(self.who[f].items()):
            x, y = sim.agent(a).position
            if self.b.walk[f].buffer(-0.001).covers(shapely.Point(x, y)):
                continue
            near = shapely.ops.nearest_points(walk, shapely.Point(x, y))[0]
            if near.distance(shapely.Point(x, y)) > 0.6:
                raise SimulationError(f"A person ended up outside the building at {self.t} s.")
            sim.mark_agent_for_removal(a)
            del self.who[f][a]
            self._add(p, f, (near.x, near.y), self.c.speed[p] if self.state[p] == WALKING else 0.0)
            self.rescued += 1
            self.remedies += 1
            return
        raise SimulationError(f"The movement model failed at {self.t} s.")

    def _touch(self, passage):
        k = self.index[passage]
        self.used[k] += 1
        if math.isnan(self.first[k]):
            self.first[k] = self.t
        self.last[k] = self.t
        self.last_event = self.t

    def _through_exit(self, i, e):
        """Let people out, at most as fast as a real door does.

        Without the limit an exit passes 1.7 people per metre and second instead of 1.3: nobody is in
        the way outside, because whoever is out is gone.
        """
        f = e.floor
        for a in sorted(self.sims[f].agents_in_polygon(list(e.zone.exterior.coords)[:-1])):
            if self.t < self.exit_free[i]:
                return
            p = self.who[f].get(a)
            if p is None or self.state[p] != WALKING:
                continue
            self.goal[p] = i  # somebody swept out by the crowd is out as well
            self.via[p] = None
            self.sims[f].mark_agent_for_removal(a)
            del self.who[f][a]
            self.state[p], self.floor[p], self.left_at[p] = GONE, OUT, self.t
            self.walking[f] -= 1
            self.exit_free[i] = max(self.exit_free[i], self.t - CYCLE) + 1 / (DOOR_FLOW * e.width)
            self._touch(("exit", i))

    def _enter_link(self, i, f, queue):
        k = self.b.links[i]
        if not self.walking[f]:
            return
        zone = list(k.openings[f].zone.exterior.coords)[:-1]
        for a in sorted(self.sims[f].agents_in_polygon(zone)):
            p = self.who[f].get(a)
            if p is None or self.state[p] != WALKING or self.inside_link[i] >= k.places:
                continue
            if self.via[p] != i:  # swept in by the crowd: take this stair, unless just coming out of it
                cost = self.routes.cost[i, k.lower if f == k.upper else k.upper]
                if self.came_by[p] == i or min(cost) == math.inf:
                    continue
                self.via[p] = i
                if cost[int(self.goal[p])] == math.inf:
                    self.goal[p] = min(range(len(cost)), key=cost.__getitem__)
            self.sims[f].mark_agent_for_removal(a)
            del self.who[f][a]
            self.state[p] = ON_LINK
            self.walking[f] -= 1
            self.inside_link[i] += 1
            queue.append((p, self.t, self.t + crossing_time(k, float(self.c.speed[p]))))
            self._touch(("link", i))

    def _leave_link(self, i, f, queue):
        if not queue:
            return
        k = self.b.links[i]
        g = k.lower if f == k.upper else k.upper
        sim = self.sims[g]
        for at in k.openings[g].places:
            if not queue or queue[0][2] > self.t or self.t < self.next_out[i]:
                return
            if any(True for _ in sim.agents_in_range(at, 2 * RADIUS + 0.04)):
                continue
            p = queue.popleft()[0]
            e = int(self.goal[p])
            self.via[p] = self.routes.next[i, g][e]
            self.floor[p], self.state[p], self.came_by[p] = g, WALKING, i
            self.inside_link[i] -= 1
            self.walking[g] += 1
            self._add(p, g, at, self.c.speed[p])
            self.next_out[i] = max(self.next_out[i], self.t - CYCLE) + 1 / link_flow(k.link)
            self.last_event = self.t
        if queue and queue[0][2] + 2 <= self.t and self.t >= self.next_out[i] and (i, g) in self.queues:
            self._pass_on_the_stair(i, f, g, queue)

    def _pass_on_the_stair(self, i, f, g, queue):
        """Both directions are blocked: somebody coming out and somebody waiting to go in pass each other."""
        k, sim = self.b.links[i], self.sims[g]
        for a in sorted(sim.agents_in_polygon(list(k.openings[g].stub.exterior.coords)[:-1])):
            other = self.who[g].get(a)
            if other is None or self.via[other] != i or self.state[other] != WALKING:
                continue
            self.state[other] = ON_LINK
            self.queues[i, g].append((other, self.t, self.t + crossing_time(k, float(self.c.speed[other]))))
            self._touch(("link", i))
            p = queue.popleft()[0]
            self.via[p] = self.routes.next[i, g][int(self.goal[p])]
            self.floor[p], self.state[p], self.came_by[p] = g, WALKING, i
            self._become(g, a, p)  # the body stays, another person has it now
            self.next_out[i] = max(self.next_out[i], self.t - CYCLE) + 1 / link_flow(k.link)
            self.remedies += 1
            return

    def _become(self, f, a, p):
        """Body `a` on floor f now belongs to person p."""
        self.who[f][a], self.agent[p] = p, a
        key = ("link", self.via[p]) if self.via[p] is not None else ("exit", int(self.goal[p]))
        self.sims[f].switch_agent_journey(a, *self.journeys[f][key])
        self.sims[f].agent(a).model.desired_speed = float(self.c.speed[p])
        for d in (self.trail, self.patience, self.aside, self.still_since):
            d.pop(a, None)

    def _let_out(self):
        """Whoever has come off a stair gets through the people waiting in front of it, one place at a time."""
        for f, who in enumerate(self.who):
            sim = self.sims[f]
            leaving = [a for a, p in who.items() if self.came_by[p] is not None and self.state[p] == WALKING]
            for a in leaving:
                p = who[a]
                if self.came_by[p] is None:  # swapped a moment ago
                    continue
                i, q = self.came_by[p], sim.agent(a).position
                door = self.b.links[i].openings[f].target
                old, self.let_out[p] = self.let_out.get(p), q
                if math.dist(q, door) > 4 or old is None or math.dist(old, q) > 0.25:
                    continue
                best = None
                for b in sim.agents_in_range(q, 0.75):
                    o = who.get(b)
                    if o is not None and o != p and self.via[o] == i and self.state[o] == WALKING:
                        at = sim.agent(b).position
                        gain = math.dist(at, door) - math.dist(q, door)
                        if gain > 0.1 and (best is None or gain > best[0]):
                            best = (gain, b, o, at)
                if best:
                    _, b, o, at = best
                    self._become(f, a, o)
                    self._become(f, b, p)
                    self.let_out[p] = at
                    self.remedies += 1

    def _squeeze(self, f, agents, factor):
        self.remedies += 1
        for a in agents:
            self.sims[f].agent(a).model.radius = RADIUS * factor
            self.small.append((self.t + 1.0, f, a))

    def _unfreeze(self):
        if self.small:
            keep = []
            for until, f, a in self.small:
                if a not in self.who[f]:
                    continue
                if self.t >= until:
                    self.sims[f].agent(a).model.radius = RADIUS
                else:
                    keep.append((until, f, a))
            self.small = keep
        due = [w for w in self.watches if self.t >= w.next_look]
        snap = {}
        for w in due:
            w.next_look = self.t + w.wait
            if w.floor not in snap:
                ids = [a for a, p in self.who[w.floor].items() if self.state[p] == WALKING]
                xy = np.array([self.sims[w.floor].agent(a).position for a in ids]).reshape(-1, 2)
                snap[w.floor] = (ids, xy)
            ids, xy = snap[w.floor]
            now = {ids[i]: xy[i] for i in np.flatnonzero(shapely.contains_xy(w.zone, xy[:, 0], xy[:, 1]))} if ids else {}
            if now and all(a in w.seen and math.dist(now[a], w.seen[a]) < 0.1 for a in now):
                self._squeeze(w.floor, now, 0.8)
            w.seen = now
        if self.aside:
            self._walk_on()
        if self.two_way and abs(self.t - round(self.t)) < 1e-6:
            self._let_out()
        if abs(self.t / 3 - round(self.t / 3)) < 1e-6:
            self._sidestep()
        if abs(self.t / 5 - round(self.t / 5)) < 1e-6:
            self._free_pinned()

    def _sidestep(self):
        """Two people who meet head-on can block each other for ever: the model pushes both straight back.

        Real people step to their own right and walk on. So does whoever makes no way for 6 s, if there is
        hardly anybody around (otherwise it is a queue, and queues are left alone).
        """
        for f, who in enumerate(self.who):
            ids = [a for a, p in who.items() if self.state[p] == WALKING]
            if not ids:
                continue
            everybody = np.array([self.sims[f].agent(a).position for a in who])
            for a in ids:
                q = self.sims[f].agent(a).position
                old = self.trail.get(a, [])
                self.trail[a] = [*old[-1:], q]
                if a in self.aside or len(old) < 2 or math.dist(old[0], q) > 0.3 or (np.hypot(*(everybody - q).T) < 1.2).sum() > 6:
                    continue
                goal = self._target(who[a], f)
                if math.dist(q, goal) < 3.0:  # waiting their turn at a stair or exit, which has its own watch
                    continue
                way = self.routes.engines[f].compute_waypoints(q, goal)
                to = next((w for w in way if math.dist(w, q) > 0.15), None)
                if to is None:
                    continue
                d = math.dist(to, q)
                ux, uy = (to[0] - q[0]) / d, (to[1] - q[1]) / d
                tries = self.patience.get(a, 0)
                self.patience[a] = tries + 1
                for side in (1, -1) if tries % 3 < 2 else (-1, 1):  # the plan's y axis points down, so this is the right-hand side
                    for reach in (0.8, 0.5):
                        spot = (q[0] - uy * side * reach - ux * 0.2 * (tries % 2), q[1] + ux * side * reach - uy * 0.2 * (tries % 2))
                        if self.inner[f].covers(shapely.Point(spot)):
                            break
                    else:
                        continue
                    break
                else:
                    continue
                self.sims[f].switch_agent_journey(a, *self.steer[f])
                self.sims[f].agent(a).target = spot
                self.aside[a] = (self.t + 1.5, f)
                self.remedies += 1
                self.trail[a] = []

    def _target(self, p, f):
        return self.b.links[self.via[p]].openings[f].target if self.via[p] is not None else self.b.exits[int(self.goal[p])].target

    def _walk_on(self):
        for a, (until, f) in list(self.aside.items()):
            if a not in self.who[f]:
                del self.aside[a]
            elif self.t >= until:
                p = self.who[f][a]
                key = ("link", self.via[p]) if self.via[p] is not None else ("exit", int(self.goal[p]))
                self.sims[f].switch_agent_journey(a, *self.journeys[f][key])
                del self.aside[a]

    def _free_pinned(self):
        """Anywhere else: a group that has not moved for 20 s although it wants to."""
        for f, who in enumerate(self.who):
            ids = [a for a, p in who.items() if self.state[p] == WALKING]
            if not ids:
                continue
            xy = np.array([self.sims[f].agent(a).position for a in ids])
            rest = []
            for a, q in zip(ids, xy):
                old = self.still_since.get(a)
                if old is None or math.dist(old[1], q) > 0.1:
                    self.still_since[a] = old = (self.t, q, 0)
                rest.append(self.t - old[0] >= 20)
            rest = np.array(rest)
            if not rest.any():
                continue
            for i in np.flatnonzero(rest):
                near = np.hypot(*(xy - xy[i]).T) < 1.0
                if rest[near].all():
                    since, q, tries = self.still_since[ids[i]]
                    self._squeeze(f, [ids[j] for j in np.flatnonzero(near)], max(0.5, 0.8 - 0.1 * tries))
                    self.still_since[ids[i]] = (self.t - 10, q, tries + 1)
                    break

    # -- recording -------------------------------------------------------------------------------

    def _on_link_position(self, k, share, lane, lanes):
        path = k.path
        legs = [math.dist(a, c) for a, c in zip(path, path[1:])]
        s = min(max(share, 0.0), 1.0) * sum(legs)
        for (a, c), leg in zip(zip(path, path[1:]), legs):
            if s <= leg or (a, c) == (path[-2], path[-1]):
                u = ((c[0] - a[0]) / leg, (c[1] - a[1]) / leg)
                off = (lane - (lanes - 1) / 2) * (k.link.width - 0.4) / max(lanes - 1, 1) if lanes > 1 else 0.0
                s = min(s, leg)
                return a[0] + u[0] * s - u[1] * off, a[1] + u[1] * s + u[0] * off
            s -= leg

    def _record(self):
        for f, who in enumerate(self.who):
            sim = self.sims[f]
            for a, p in who.items():
                self.pos[p] = sim.agent(a).position
        show = self.floor.copy()
        for (i, f), queue in self.queues.items():
            k = self.b.links[i]
            lanes = max(1, int(k.link.width / 0.6))
            for place, (p, since, ready) in enumerate(queue):
                share = (self.t - since) / max(ready - since, 0.1)
                share = min(share, 1 - (place // lanes) * 0.55 / k.length)
                up = share if f == k.lower else 1 - share
                self.pos[p] = self._on_link_position(k, up, p % lanes, lanes)
                show[p] = k.upper if up > 0.5 else k.lower
        xy = np.clip(np.rint((self.pos + ORIGIN) * 100), 0, 65535).astype("<u2")
        self.frames.append(show.astype(np.uint8).tobytes() + xy[:, 0].tobytes() + xy[:, 1].tobytes())
        for f in range(len(self.b.walk)):
            here = (self.floor == f) & (self.state != ON_LINK)
            if here.any():
                self.floor_last[f] = self.t
                # counted from the stored centimetres, so that the map can be checked against the raw file
                cells, count = np.unique(xy[here].astype(int) // 100 - int(ORIGIN), axis=0, return_counts=True)
                for (x, y), c in zip(cells[count >= LEVELS[0]].tolist(), count[count >= LEVELS[0]].tolist()):
                    row = self.crowded[f].setdefault((x, y), [0] * len(LEVELS))
                    for j, level in enumerate(LEVELS):
                        row[j] += c >= level
        self._doors()
        self._time_lost()

    def _door_at(self, p) -> int:
        """The nearest door of the shop this person stands in, or -1 in a corridor."""
        x0, y0, grid = self.door_map[self.floor[p]]
        i, j = int((self.pos[p, 0] - x0) / 0.5), int((self.pos[p, 1] - y0) / 0.5)
        return int(grid[i, j]) if 0 <= i < grid.shape[0] and 0 <= j < grid.shape[1] else -1

    def _doors(self):
        now = np.array([self._door_at(p) if s in (WAITING, WALKING) else -1 for p, s in enumerate(self.state)])
        if self.last_door is not None:
            for p in np.flatnonzero((self.last_door >= 0) & (now < 0)):
                k = self.last_door[p]
                self.used[k] += 1
                self.first[k] = np.fmin(self.first[k], self.t)
                self.last[k] = self.t
        self.last_door = now

    def _time_lost(self):
        if self.last_frame is not None:
            pos, floor, state = self.last_frame
            slow = (state == WALKING) & (self.state == WALKING) & (floor == self.floor)
            slow &= np.hypot(*(self.pos - pos).T) / FRAME < self.c.speed / 3
            waiting = np.zeros(len(self.passages), int)
            for p in np.flatnonzero(slow):
                if self.last_door[p] >= 0:
                    k = self.last_door[p]
                else:
                    k = self.index["link", self.via[p]] if self.via[p] is not None else self.index["exit", int(self.goal[p])]
                waiting[k] += 1
            self.lost += waiting * FRAME
            self.queue_max = np.maximum(self.queue_max, waiting)
        self.last_frame = (self.pos.copy(), self.floor.copy(), self.state.copy())

    # -- the whole run ---------------------------------------------------------------------------

    def run(self) -> tuple[dict, bytes]:
        failed = None
        every = round(FRAME / CYCLE)
        self._record()
        step = 0
        while (self.state != GONE).any():
            self._cycle()
            step += 1
            if step % every == 0:
                self._record()
                if self.progress and step % (every * 4) == 0:
                    self.progress(self.t, int((self.state == GONE).sum()), self.n)
            if self.t - self.last_event > STUCK_AFTER and not self.todo:
                failed = f"{int((self.state != GONE).sum())} people got stuck and nobody moved on for {STUCK_AFTER:.0f} s."
                break
            if self.t >= T_MAX:
                failed = f"Not finished after {T_MAX / 60:.0f} minutes."
                break
        if step % every:
            self._record()
        return self._result(failed), b"".join(self.frames)

    def _result(self, failed) -> dict:
        b = self.b
        out = np.sort(self.left_at[~np.isnan(self.left_at)])
        time_for = lambda share: round(float(out[math.ceil(share * self.n) - 1]), 1) if len(out) >= math.ceil(share * self.n) else None
        num = lambda v: None if math.isnan(v) else round(float(v), 1)
        passages = []
        for k, (kind, i) in enumerate(self.passages):
            o = b.doors[i] if kind == "door" else b.exits[i] if kind == "exit" else b.links[i]
            if kind == "door":
                room = next((r.name for r in b.version.floors[o.floor].rooms if r.id == o.host), "wall")
                ref, name, width, floor = o.id, f"Door of {room}", o.width, o.floor
            elif kind == "exit":
                ref, name, width, floor = o.id, o.name, o.width, o.floor
            else:
                ref, name, width, floor = o.link.id, o.link.name, o.link.width, o.upper
            passages.append({"kind": kind, "ref": ref, "name": name, "width": width, "floor": b.version.floors[floor].id,
                             "people": int(self.used[k]), "first_s": num(self.first[k]), "last_s": num(self.last[k]),
                             "time_lost_s": round(float(self.lost[k]), 1), "longest_queue": int(self.queue_max[k])})
        floors = []
        record = np.frombuffer(b"".join(self.frames), np.uint8).reshape(len(self.frames), -1)[:, : self.n]
        for f, fl in enumerate(b.version.floors):
            start = int((self.c.floor == f).sum())
            last = self.floor_last[f]
            clear = 0.0 if last is None else None if failed else round(last + FRAME, 1)
            by_stairs = any(k.upper == f or k.lower == f for k in b.links if k.link.state != "closed") and not any(
                e.floor == f and e.open for e in b.exits)
            floors.append({"id": fl.id, "name": fl.name, "people": start, "clear_s": clear,
                           "clear_with_margin_s": round(clear * (1 + TOP_FLOOR_MARGIN), 1) if clear is not None and by_stairs else clear,
                           "crowded": [[x, y, *(round(v * FRAME, 1) for v in row)] for (x, y), row in sorted(self.crowded[f].items())]})
        curve = [[round(i * FRAME, 1), int((fr == OUT).sum())] for i, fr in enumerate(record)]
        return {"failed": failed, "people": self.n, "hour": self.c.hour, "out": len(out),
                "half_out_s": time_for(0.5), "most_out_s": time_for(0.95), "all_out_s": time_for(1.0),
                "end_s": round(self.t, 1), "frames": len(self.frames), "frame_s": FRAME, "origin": ORIGIN,
                "levels": list(LEVELS), "remedies": self.remedies, "regulars": int(self.c.regular.sum()),
                "reaction_median_s": round(float(np.median(self.c.delay)), 1),
                "floors": floors, "passages": passages, "curve": curve,
                "stuck_at": [[int(self.floor[p]), *(round(float(v), 1) for v in self.pos[p])]
                             for p in np.flatnonzero(self.state != GONE)[:50]] if failed else [],
                "start": [int(round(float(d) * 10)) for d in self.c.delay], "speed": [round(float(v), 2) for v in self.c.speed]}
