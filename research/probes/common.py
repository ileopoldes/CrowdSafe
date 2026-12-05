"""Shared helpers for the ClowdSafe probes. Throwaway research code, not product code."""
from __future__ import annotations

import json
import pathlib
import platform

import jupedsim as jps

RESULTS = pathlib.Path(__file__).resolve().parent.parent / "results"
DT = 0.01  # s, JuPedSim's default time step


def save(name: str, payload: dict) -> None:
    RESULTS.mkdir(exist_ok=True)
    payload = {
        "probe": name,
        "versions": {"jupedsim": jps.__version__, "python": platform.python_version()},
        **payload,
    }
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"wrote {path}")


def model_and_params(name: str, radius: float):
    """Return (model, f(position, journey, stage, speed) -> agent parameters)."""
    if name == "collision_free_speed":
        return jps.CollisionFreeSpeedModel(), lambda p, j, s, v: (
            jps.CollisionFreeSpeedModelAgentParameters(
                position=p, journey_id=j, stage_id=s, desired_speed=v, radius=radius
            )
        )
    if name == "anticipation_velocity":
        return jps.AnticipationVelocityModel(), lambda p, j, s, v: (
            jps.AnticipationVelocityModelAgentParameters(
                position=p, journey_id=j, stage_id=s, desired_speed=v, radius=radius
            )
        )
    if name == "warp_driver":
        return jps.WarpDriverModel(), lambda p, j, s, v: (
            jps.WarpDriverModelAgentParameters(
                position=p, journey_id=j, stage_id=s, desired_speed=v, radius=radius
            )
        )
    raise ValueError(name)


def load(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text())


class PassageMonitor:
    """Dissolves artificial freezes at a door or stair head (see P8).

    Every `wait` seconds: if people stand in the zone and none of them moved more than 0.1 m
    since the last look, they turn sideways (radius x `squeeze`) for `hold` seconds.
    """

    def __init__(self, sim, zone, radius, wait=3.0, squeeze=0.8, hold=1.0):
        self.sim, self.zone, self.r = sim, zone, radius
        self.wait, self.squeeze, self.hold = wait, squeeze, hold
        self.seen, self.next_look, self.until, self.small, self.used = {}, wait, None, set(), 0

    def _inside(self):
        return {a if isinstance(a, int) else a.id for a in self.sim.agents_in_polygon(self.zone)}

    def step(self):
        t = self.sim.elapsed_time()
        if self.until is not None and t >= self.until:
            for a in self.sim.agents():
                if a.id in self.small:
                    a.model.radius = self.r
            self.small, self.until = set(), None
        if t < self.next_look:
            return
        self.next_look = t + self.wait
        ids = self._inside()
        now = {a.id: a.position for a in self.sim.agents() if a.id in ids}
        common = now.keys() & self.seen.keys()
        moved = [((now[i][0] - self.seen[i][0]) ** 2 + (now[i][1] - self.seen[i][1]) ** 2) ** 0.5 for i in common]
        if moved and len(common) == len(now) and max(moved) < 0.1:
            for a in self.sim.agents():
                if a.id in ids:
                    a.model.radius = self.r * self.squeeze
            self.small, self.until, self.used = ids, t + self.hold, self.used + 1
        self.seen = now
