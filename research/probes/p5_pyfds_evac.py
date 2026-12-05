"""P5: run the unmodified pyFDS-Evac 0.7.0 on data that comes with it.

  t_junction  100 people in a T-shaped corridor, clear air against the smoke of a real FDS
              run (2 MW PVC cable fire, extinction slices only, so smoke but no gas dose)
  station     The Station nightclub (Rhode Island, 2003): 333 people placed where survivors
              said they were; the share leaving by each door is compared with the witness
              statements tabulated by Fahy, Proulx & Flynn (2011). CLEAR AIR, no fire.
              This is the first real-disaster number ClowdSafe has to beat.
"""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from common import save

ENV = pathlib.Path(os.environ.get("CLOWDSAFE_ENV", pathlib.Path.home() / ".cache/clowdsafe"))
SRC = ENV / "pyfds_evac-0.7.0"
CLI = ENV / "venv/bin/pyfds-evac"
FIRE = SRC / "scripts/figures/data/t_junction_fire_2MW_PVC_extinction"


def evac(scenario, seed, out, *extra):
    p = subprocess.run(
        [CLI, "--scenario", SRC / "assets" / scenario, "--seed", str(seed),
         "--output-sqlite", out, *extra], capture_output=True, text=True)
    text = p.stdout + p.stderr
    done = re.findall(r"\((\d+)/(\d+) evacuated", text)
    t = re.findall(r"(?:finished in|reached after) ([\d.]+) s", text)
    if not done or not t:
        sys.exit(f"pyfds-evac failed on {scenario}, seed {seed}:\n{text[-2000:]}")
    return {"seed": seed, "evacuated": int(done[-1][0]), "of": int(done[-1][1]), "end_s": float(t[-1])}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
        tj = "t_junction/config_initial_pre0.json"
        smoke = ("--fds-dir", FIRE, "--smoke-slice-height", "2.0")
        seeds = range(1, 6)
        clear = list(pool.map(lambda s: evac(tj, s, f"{tmp}/c{s}.sqlite"), seeds))
        fire = list(pool.map(lambda s: evac(tj, s, f"{tmp}/f{s}.sqlite", *smoke), seeds))
        mean = lambda rs: round(sum(r["end_s"] for r in rs) / len(rs), 1)
        print("t_junction mean egress time: clear", mean(clear), "s, smoke", mean(fire), "s")

        files = [f"{tmp}/st{s}.sqlite" for s in range(1, 5)]
        st = list(pool.map(lambda a: evac("station_fahy/config.json", *a), enumerate(files, 1)))
        report = subprocess.run(
            [ENV / "venv/bin/python", SRC / "assets/station_fahy/validate.py", *files,
             "--config", SRC / "assets/station_fahy/config.json"],
            capture_output=True, text=True, check=True).stdout
        print(report)
        t1 = float(re.search(r"T1  front share.*?: ([\d.]+)%", report)[1])
        w = float(re.search(r"TVD over .*?: ([\d.]+)", report)[1])
        floor = float(re.search(r"median ([\d.]+), p95", report)[1])
    save("p5_pyfds_evac", {
        "t_junction": {"clear_mean_s": mean(clear), "smoke_mean_s": mean(fire), "clear": clear, "smoke": fire},
        "station_clear_air": {
            "front_door_share_pct": t1, "witness_front_door_share_pct": 51.1,
            "row_mismatch_0_to_1": w, "row_mismatch_if_perfect": floor,
            "runs": st, "report": report.splitlines()},
    })
