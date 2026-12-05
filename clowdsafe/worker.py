"""One run in a process of its own, so that it can be cancelled at once and never blocks the screen.

    python -m clowdsafe.worker JOB_FOLDER TASK_NUMBER

Reads job.json, writes <task>.json and <task>.bin, and prints progress as "time out people".
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

from . import analysis, engine, geometry, people
from .model import Project


def _die_with_parent(parent: int):
    while os.getppid() == parent:
        time.sleep(0.5)
    os._exit(1)


def simulate(project: Project, version_id: str, seed: int, variant=None, progress=None) -> tuple[dict, bytes]:
    version = next(v for v in project.versions if v.id == version_id)
    if variant:
        version = analysis.widen(version, variant["kind"], variant["ref"])
    b = geometry.check(project, version)
    if not b.ok:
        raise ValueError(next(i["text"] for i in b.issues if i["level"] == "error"))
    return engine.Run(b, people.draw(b, project.people, seed), progress).run()


def write(path: Path, data: bytes):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def main():
    threading.Thread(target=_die_with_parent, args=(os.getppid(),), daemon=True).start()
    folder, number = Path(sys.argv[1]), int(sys.argv[2])
    job = json.loads((folder / "job.json").read_text())
    task = job["tasks"][number]
    try:
        result, frames = simulate(Project.model_validate(job["project"]), task["version"], task["seed"], task.get("variant"),
                                  lambda t, out, n: print(t, out, n, flush=True))
    except (ValueError, engine.SimulationError) as err:
        print(f"ERROR {err}", flush=True)
        sys.exit(2)
    if not task.get("variant"):
        write(folder / f"{number}.bin", frames)
    write(folder / f"{number}.json", json.dumps(result, separators=(",", ":")).encode())


if __name__ == "__main__":
    main()
