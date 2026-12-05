"""How many people are inside, and when (challenge C3, experiment P10)."""
from __future__ import annotations

import math

import numpy as np

from .model import People

STAY_SIGMA = 0.7
STEP = 0.02  # hours


def _arrivals(p: People, t):
    """Arrivals per hour over the day, scaled to the number of visitors per day."""
    shape = lambda x: 250 + 900 * np.exp(-(((x - 13) / 1.2) ** 2)) + 1300 * np.exp(-(((x - 17.5) / 1.5) ** 2))
    grid = np.arange(p.opens + STEP / 2, p.closes, STEP)
    t = np.asarray(t, float)
    return np.where((t >= p.opens) & (t < p.closes), shape(t), 0.0) * p.visitors / (shape(grid).sum() * STEP)


def expected_inside(p: People):
    """(hours, expected number of people inside) over the opening hours, on an ordinary day."""
    hours = np.arange(p.opens + 0.1, p.closes + 1e-9, 0.1)
    u = np.arange(STEP / 2, p.closes - p.opens + STEP, STEP)
    z = (np.log(u) - math.log(p.stay_min / 60)) / STAY_SIGMA
    still = np.array([0.5 * math.erfc(v / math.sqrt(2)) for v in z])
    return hours, np.array([float(np.sum(_arrivals(p, h - u) * still) * STEP) for h in hours])


def headcount(p: People, rng) -> tuple[int, float | None]:
    """Draw the number of people for one run; also the hour it stands for."""
    if p.mode == "typed":
        return p.count, None
    hours, mean = expected_inside(p)
    if p.moment == "busiest":
        i = int(mean.argmax())
    elif p.moment == "hour":
        i = int(np.abs(hours - p.hour).argmin())
    else:
        i = int(rng.integers(len(hours)))
    level = rng.gamma(1 / p.spread**2, p.spread**2) if p.spread > 0 else 1.0
    return max(1, int(rng.poisson(level * mean[i]))), round(float(hours[i]), 1)


def outlook(p: People) -> dict:
    """What the screen shows before a run."""
    hours, mean = expected_inside(p)
    rng = np.random.default_rng(12345)
    if p.mode == "typed":
        low = high = mid = p.count
    else:
        level = rng.gamma(1 / p.spread**2, p.spread**2, 20000) if p.spread > 0 else np.ones(20000)
        if p.moment == "any":
            m = rng.choice(mean, 20000)
        else:
            m = mean[int(mean.argmax() if p.moment == "busiest" else np.abs(hours - p.hour).argmin())]
        n = rng.poisson(level * m)
        low, high = (int(x) for x in np.quantile(n, (0.05, 0.95)))
        mid = int(round(float(n.mean())))
    return {"hours": [round(float(h), 2) for h in hours], "inside": [round(float(m), 1) for m in mean],
            "busiest": round(float(hours[mean.argmax()]), 1), "mean": mid, "low": low, "high": high}
