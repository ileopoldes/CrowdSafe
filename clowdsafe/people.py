"""Draws the invented people of one run.

Every random draw belongs to one area (a shop, or the corridors of a floor) and one purpose, so two
versions of a building that share a shop get the same people in it. That is what makes comparing
versions fair, and worth about 15 times as many runs (P9).
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass

import numpy as np
import shapely

from .assumptions import (KNOWS_REGULAR, KNOWS_VISITOR, REACT_SIGMA, WALK_MAX, WALK_MEAN, WALK_MIN, WALK_SD)
from .geometry import Building
from .model import People
from .occupancy import headcount

GAP = 0.42  # metres between two people at the start


@dataclass
class Crowd:
    x: np.ndarray
    y: np.ndarray
    floor: np.ndarray
    area: list[str]
    speed: np.ndarray
    delay: np.ndarray
    knows: np.ndarray  # [person, exit]
    regular: np.ndarray
    hour: float | None

    def __len__(self):
        return len(self.x)


def stream(seed: int, *tags: str):
    return np.random.default_rng([seed, *(zlib.crc32(t.encode()) for t in tags)])


def weights(b: Building, p: People):
    """(share of the freely spread people per area, area times attraction)"""
    areas = b.areas
    size = np.array([a.shape.area * a.draw if a.fixed is None else 0.0 for a in areas])
    hall = np.array([a.corridor for a in areas])
    weight = np.zeros(len(areas))
    for mask, share in ((hall, p.corridor), (~hall, 1 - p.corridor)):
        if size[mask].sum() > 0:
            weight[mask] = share * size[mask] / size[mask].sum()
    return weight / (weight.sum() or 1), size


def expected(b: Building, p: People, total: int) -> list[int]:
    """People per area on average, for the screen."""
    w, _ = weights(b, p)
    fixed = [a.fixed or 0 for a in b.areas]
    left = max(0, total - sum(fixed))
    exact = [f + left * float(v) for f, v in zip(fixed, w)]
    out = [int(x) for x in exact]
    for i in sorted(range(len(out)), key=lambda i: out[i] - exact[i])[: max(0, round(sum(exact)) - sum(out))]:
        out[i] += 1  # so that the table adds up
    return out


def allocate(b: Building, p: People, total: int, rng) -> list[int]:
    """How many people are in each area. Adds up to exactly `total`."""
    areas = b.areas
    counts = np.array([a.fixed or 0 for a in areas])
    left = total - int(counts.sum())
    if left < 0:
        raise ValueError("The numbers typed for single shops are more than the people in the building.")
    weight, size = weights(b, p)
    room = np.array([a.capacity for a in areas]) - counts
    while left > 0:
        w = np.where(room > 0, weight, 0.0)
        if w.sum() <= 0:
            w = np.where((room > 0) & (size > 0), size, 0.0)  # the wanted areas are full: use what is left
        if w.sum() <= 0:
            raise ValueError(f"{left} people do not fit into the building.")
        add = np.minimum(rng.multinomial(left, w / w.sum()), room)
        counts, room, left = counts + add, room - add, left - int(add.sum())
    return [int(c) for c in counts]


def scatter(shape, n: int, rng) -> np.ndarray:
    """n random standing places in `shape`, at least GAP apart (closer if it is very full)."""
    shapely.prepare(shape)
    x0, y0, x1, y1 = shape.bounds
    gap, got, cells, tries = GAP, [], {}, 0
    while len(got) < n:
        batch = rng.random((max(64, 2 * n), 2)) * (x1 - x0, y1 - y0) + (x0, y0)
        for x, y in batch[shapely.contains_xy(shape, batch[:, 0], batch[:, 1])]:
            c = (int(x / GAP), int(y / GAP))
            near = (q for i in (-1, 0, 1) for j in (-1, 0, 1) for q in cells.get((c[0] + i, c[1] + j), ()))
            if all((x - q[0]) ** 2 + (y - q[1]) ** 2 >= gap * gap for q in near):
                got.append((float(x), float(y)))
                cells.setdefault(c, []).append((x, y))
                if len(got) == n:
                    break
        tries += 1
        if tries % 60 == 0:
            gap -= 0.02
            if gap < 0.355:
                raise ValueError("too many people for this space")
    return np.array(got)


def draw(b: Building, p: People, seed: int) -> Crowd:
    total, hour = headcount(p, stream(seed, "headcount"))
    if p.mode == "predicted":
        fixed = sum(a.fixed or 0 for a in b.areas)
        total = min(max(total, fixed, 1), sum(a.capacity for a in b.areas))
    counts = allocate(b, p, total, stream(seed, "allocate"))
    mains = [i for i, e in enumerate(b.exits) if e.main] or list(range(len(b.exits)))
    gate = np.cumsum([b.exits[i].width for i in mains])
    cols: dict[str, list] = {k: [] for k in ("x", "y", "floor", "speed", "delay", "knows", "regular")}
    names: list[str] = []
    for a, n in zip(b.areas, counts):
        if not n:
            continue
        try:
            xy = scatter(a.shape, n, stream(seed, a.id, "place"))
        except ValueError:
            raise ValueError(f"{n} people do not fit into {a.name}.") from None
        z = stream(seed, a.id, "speed").standard_normal(n)
        r = stream(seed, a.id, "react").standard_normal(n)
        regular = stream(seed, a.id, "regular").random(n) < p.regulars
        came = np.searchsorted(gate / gate[-1], stream(seed, a.id, "entrance").random(n), side="right").clip(0, len(mains) - 1)
        knows = np.empty((n, len(b.exits)), bool)
        for j, e in enumerate(b.exits):
            knows[:, j] = stream(seed, a.id, "knows", e.id).random(n) < np.where(regular, KNOWS_REGULAR, KNOWS_VISITOR)
        knows[np.arange(n), np.array(mains)[came]] = True
        cols["x"].append(xy[:, 0])
        cols["y"].append(xy[:, 1])
        cols["floor"].append(np.full(n, a.floor))
        cols["speed"].append(np.clip(WALK_MEAN + WALK_SD * z, WALK_MIN, WALK_MAX))
        cols["delay"].append(np.minimum(p.react_s * np.exp(REACT_SIGMA[p.react_spread] * r), 900.0))
        cols["knows"].append(knows)
        cols["regular"].append(regular)
        names += [a.id] * n
    return Crowd(**{k: np.concatenate(v) for k, v in cols.items()}, area=names, hour=hour)
