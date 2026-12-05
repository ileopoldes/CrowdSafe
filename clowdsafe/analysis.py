"""From many runs to ranges, and the proof that a bottleneck is one (requirements R4 and R6)."""
from __future__ import annotations

import math
import statistics

from . import geometry
from .model import Project, Version

TIMES = ("half_out_s", "most_out_s", "all_out_s")
WIDEN = 1.5
TEST_RUNS = 5
CANDIDATES = 4
T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26}  # two-sided 95 %


def spread(values) -> dict | None:
    v = sorted(x for x in values if x is not None)
    return {"low": v[0], "middle": round(statistics.median(v), 1), "high": v[-1], "runs": len(v)} if v else None


def mean_margin(values) -> tuple[float, float | None]:
    n = len(values)
    m = statistics.fmean(values)
    return m, T95.get(n - 1, 2.0) * statistics.stdev(values) / math.sqrt(n) if n > 1 else None


def summary(results: list[dict]) -> dict:
    """Ranges over the finished runs. Failed runs are counted, never mixed in (decision D9)."""
    good = [r for r in results if not r["failed"]]
    out = {"runs": len(results), "failed": len(results) - len(good), "reasons": sorted({r["failed"] for r in results if r["failed"]})}
    if not good:
        return out
    out |= {k: spread(r[k] for r in good) for k in TIMES}
    out["people"] = spread(r["people"] for r in good)
    out["remedies"] = spread(r["remedies"] for r in good)
    out["floors"] = [{"id": f["id"], "name": f["name"], "people": spread(r["floors"][i]["people"] for r in good),
                      "clear_s": spread(r["floors"][i]["clear_s"] for r in good),
                      "clear_with_margin_s": spread(r["floors"][i]["clear_with_margin_s"] for r in good)}
                     for i, f in enumerate(good[0]["floors"])]
    total = sum(p["time_lost_s"] for r in good for p in r["passages"]) or 1
    out["passages"] = []
    for i, p in enumerate(good[0]["passages"]):
        rows = [r["passages"][i] for r in good]
        lost = sum(x["time_lost_s"] for x in rows)
        out["passages"].append({k: p[k] for k in ("kind", "ref", "name", "width", "floor")} | {
            "people": spread(x["people"] for x in rows), "longest_queue": spread(x["longest_queue"] for x in rows),
            "time_lost_s": round(lost / len(rows), 1), "share_of_time_lost": round(lost / total, 3)})
    last = max(r["curve"][-1][0] for r in good)
    step = max(1, round(last / 150 * 2))  # about 150 points, frames are 0.5 s apart
    out["curve"] = []
    for i in range(0, round(last * 2) + step, step):
        shares = sorted(r["curve"][min(i, len(r["curve"]) - 1)][1] / r["people"] for r in good)
        out["curve"].append([i / 2, round(shares[0], 4), round(statistics.median(shares), 4), round(shares[-1], 4)])
    return out


def widen(version: Version, kind: str, ref: str, factor: float = WIDEN) -> Version:
    """The same building with one door, exit or stair made wider."""
    data = version.model_dump()
    items = data["links"] if kind == "link" else [o for f in data["floors"] for o in f["doors" if kind == "door" else "exits"]]
    for o in items:
        if o["id"] == ref:
            o["width"] = round(o["width"] * factor, 2)
            return Version.model_validate(data)
    raise KeyError(ref)


def suspects(project: Project, version: Version, stats: dict) -> tuple[list[dict], list[dict]]:
    """(passages worth testing, passages that cannot be widened). Most time lost first."""
    before = {i["text"] for i in geometry.build(version).issues if i["level"] == "error"}
    test, blocked = [], []
    for p in sorted(stats.get("passages", []), key=lambda p: -p["time_lost_s"]):
        if p["share_of_time_lost"] < 0.05 or len(test) + len(blocked) == CANDIDATES:
            break
        item = {k: p[k] for k in ("kind", "ref", "name", "width", "floor", "share_of_time_lost")}
        item["new_width"] = round(p["width"] * WIDEN, 2)
        try:
            wide = geometry.build(widen(version, p["kind"], p["ref"]))
            fits = not [i for i in wide.issues if i["level"] == "error" and i["text"] not in before]
        except ValueError:
            fits = False
        (test if fits else blocked).append(item)
    return test, blocked


def verdict(base: list[dict], wide: list[dict]) -> dict:
    """Compare runs with the same people, before and after widening."""
    pairs = [(a["most_out_s"], b["most_out_s"]) for a, b in zip(base, wide) if not a["failed"] and not b["failed"]]
    if len(pairs) < 3:
        return {"answer": "unknown", "runs": len(pairs)}
    gain, margin = mean_margin([a - b for a, b in pairs])
    before = statistics.fmean(a for a, _ in pairs)
    real = gain - margin >= 1 and gain >= 0.02 * before  # at least a second better, even with bad luck
    return {"answer": "bottleneck" if real else "not", "runs": len(pairs), "saves_s": round(gain, 1), "margin_s": round(margin, 1),
            "before_s": round(before, 1)}


def compare(a: list[dict], b: list[dict]) -> dict:
    """Two versions with the same random people: B minus A, run by run."""
    pairs = [(x, y) for x, y in zip(a, b) if not x["failed"] and not y["failed"]]
    out = {"runs": len(pairs)}
    for k in TIMES:
        if pairs:
            diff, margin = mean_margin([y[k] - x[k] for x, y in pairs])
            out[k] = {"difference_s": round(diff, 1), "margin_s": round(margin, 1) if margin is not None else None,
                      "b_faster_in": sum(y[k] < x[k] for x, y in pairs)}
    return out
