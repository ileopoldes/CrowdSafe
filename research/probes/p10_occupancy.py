"""P10: how many people are inside when it happens? Checks the occupancy formula of the model plan.

Visitors arrive at a rate that changes over the day and stay a random time. Compared with a
simulation of individual visitors, for two cases: every day the same, and days that differ.
The opening hours, arrival curve, stay times and day-to-day spread are INVENTED. The finding is
whether the formula works and how much the choice of moment matters, not the headcounts.
"""
import numpy as np

from common import save

OPEN, CLOSE = 10.0, 21.0                     # hours
STAY_MEDIAN, STAY_SIGMA = 0.9, 0.7           # hours, log-normal
SPREAD = 0.25                                # day-to-day spread of the arrival level
DAYS = 4000


def rate(t):
    """Arrivals per hour: a lunch peak and a larger early-evening peak."""
    t = np.asarray(t, float)
    r = 250 + 900 * np.exp(-(((t - 13) / 1.2) ** 2)) + 1300 * np.exp(-(((t - 17.5) / 1.5) ** 2))
    return np.where((t >= OPEN) & (t < CLOSE), r, 0.0)


def still_here(u):
    """Share of visitors still inside u hours after arriving."""
    u = np.maximum(u, 1e-9)
    z = (np.log(u) - np.log(STAY_MEDIAN)) / STAY_SIGMA
    # normal survival function without scipy
    from math import erfc
    return np.array([0.5 * erfc(x / 2**0.5) for x in np.ravel(z)]).reshape(np.shape(z))


def formula(t, dx=0.01):
    u = np.arange(dx / 2, 12, dx)
    return float(np.sum(rate(t - u) * still_here(u)) * dx)


def simulate(hours, vary, rng):
    """Headcount at each hour for many days, counting individual visitors."""
    peak, out = 2000.0, np.empty((DAYS, len(hours)), int)
    for d in range(DAYS):
        level = rng.gamma(1 / SPREAD**2, SPREAD**2) if vary else 1.0
        n = rng.poisson(peak * level * (CLOSE - OPEN))
        a = rng.uniform(OPEN, CLOSE, n)
        a = a[rng.uniform(0, peak, n) < rate(a)]
        leave = a + STAY_MEDIAN * np.exp(STAY_SIGMA * rng.standard_normal(a.size))
        out[d] = [np.sum((a <= h) & (leave > h)) for h in hours]
    return out


if __name__ == "__main__":
    rng = np.random.default_rng(1)
    hours = [11, 13, 15, 17, 18.5, 20]
    assert rate(np.linspace(OPEN, CLOSE, 2000)).max() < 2000
    same, vary = simulate(hours, False, rng), simulate(hours, True, rng)
    rows = []
    for i, h in enumerate(hours):
        m = formula(h)
        rows.append({
            "hour": h, "formula_mean": round(m), "simulated_mean": round(float(same[:, i].mean())),
            "formula_sd_same_days": round(m**0.5, 1), "simulated_sd_same_days": round(float(same[:, i].std()), 1),
            "formula_sd_varying_days": round((m + (SPREAD * m) ** 2) ** 0.5),
            "simulated_sd_varying_days": round(float(vary[:, i].std())),
            "one_day_in_twenty_above": round(float(np.quantile(vary[:, i], 0.95)))})
        print(rows[-1])
    grid = np.arange(OPEN + 0.05, CLOSE, 0.1)
    m = np.array([formula(h) for h in grid])
    level = rng.gamma(1 / SPREAD**2, SPREAD**2, 200_000)
    anytime = rng.poisson(level * rng.choice(m, 200_000))
    moments = {"peak_hour": round(float(grid[m.argmax()]), 1), "mean_at_peak": round(float(m.max())),
               "mean_at_random_moment": round(float(anytime.mean())),
               "random_moment_5_to_95_pct": [round(float(x)) for x in np.quantile(anytime, (0.05, 0.95))],
               "peak_hour_95_pct": round(float(np.quantile(rng.poisson(level * m.max()), 0.95)))}
    print(moments)
    save("p10_occupancy", {"inputs_are_invented": True, "days": DAYS, "rows": rows, "which_moment": moments})
