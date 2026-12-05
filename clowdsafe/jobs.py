"""Runs simulations in the background, as many at once as the computer has cores."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from . import analysis
from .model import Project

KEEP = 30  # finished calculations kept on disk
ROOT = Path(__file__).resolve().parent.parent


class Job:
    def __init__(self, folder: Path, data: dict):
        self.folder, self.data = folder, data
        self.lock = threading.Lock()
        self.processes: dict[int, subprocess.Popen] = {}
        self.cancelled = False

    @property
    def id(self):
        return self.data["id"]

    def save(self):
        tmp = self.folder / "job.json.part"
        tmp.write_text(json.dumps(self.data))
        tmp.replace(self.folder / "job.json")

    def results(self, version: str, variant_ref: str | None = None) -> list[dict]:
        """Finished results in order of their run number."""
        out = []
        for i, t in enumerate(self.data["tasks"]):
            if t["version"] == version and (t.get("variant") or {}).get("ref") == variant_ref and t["status"] == "done":
                out.append((t["run"], json.loads((self.folder / f"{i}.json").read_text())))
        return [r for _, r in sorted(out, key=lambda x: x[0])]

    def public(self) -> dict:
        with self.lock:
            d = {k: v for k, v in self.data.items() if k != "project"}
            return json.loads(json.dumps(d))


class Jobs:
    def __init__(self, folder: Path, cores: int | None = None):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.slots = threading.Semaphore(cores or os.cpu_count() or 2)
        self.jobs: dict[str, Job] = {}
        for p in sorted(folder.glob("*/job.json")):
            try:
                job = Job(p.parent, json.loads(p.read_text()))
            except ValueError:
                continue
            if job.data["status"] == "running":  # the program was closed in the middle
                job.data["status"] = "cancelled"
                job.save()
            self.jobs[job.id] = job

    def start(self, project: Project, versions: list[str], runs: int) -> Job:
        tasks = [{"version": v, "seed": project.seed + i, "run": i, "status": "waiting"} for i in range(runs) for v in versions]
        return self._launch({"kind": "run", "versions": versions, "runs": runs}, project, tasks)

    def start_bottleneck(self, base: Job, version: str) -> Job:
        """Widen each suspect in turn and see whether the evacuation really gets shorter."""
        project = Project.model_validate(base.data["project"])
        v = next(v for v in project.versions if v.id == version)
        have = base.results(version)
        test, blocked = analysis.suspects(project, v, analysis.summary(have))
        tasks = []
        for i in range(analysis.TEST_RUNS):
            if i >= base.data["runs"]:
                tasks.append({"version": version, "seed": project.seed + i, "run": i, "status": "waiting"})
            tasks += [{"version": version, "seed": project.seed + i, "run": i, "status": "waiting",
                       "variant": {"kind": s["kind"], "ref": s["ref"]}} for s in test]
        return self._launch({"kind": "bottleneck", "of": base.id, "versions": [version], "runs": analysis.TEST_RUNS,
                             "test": test, "blocked": blocked}, project, tasks)

    def _launch(self, extra, project, tasks) -> Job:
        self._prune()
        jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        folder = self.folder / jid
        folder.mkdir()
        job = Job(folder, {"id": jid, "project_id": project.id, "created": time.time(), "status": "running" if tasks else "done", "tasks": tasks,
                           "project": project.model_dump(), **extra})
        job.save()
        self.jobs[jid] = job
        if tasks:
            threading.Thread(target=self._work, args=(job,), daemon=True).start()
        return job

    def _work(self, job: Job):
        threads = []
        for i in range(len(job.data["tasks"])):
            self.slots.acquire()
            if job.cancelled:
                self.slots.release()
                break
            t = threading.Thread(target=self._task, args=(job, i), daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        with job.lock:
            if job.cancelled:
                job.data["status"] = "cancelled"
            else:
                job.data["status"] = "done" if any(t["status"] == "done" for t in job.data["tasks"]) else "failed"
            job.data["seconds"] = round(time.time() - job.data["created"], 1)
            if job.folder.exists():
                job.save()

    def _task(self, job: Job, i: int):
        task = job.data["tasks"][i]
        try:
            with job.lock:
                if job.cancelled:
                    return
                p = subprocess.Popen([sys.executable, "-m", "clowdsafe.worker", str(job.folder), str(i)], cwd=ROOT,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                job.processes[i] = p
                task["status"] = "running"
            errors = []
            reader = threading.Thread(target=lambda: errors.append(p.stderr.read()), daemon=True)
            reader.start()
            message = None
            for line in p.stdout:
                if line.startswith("ERROR "):
                    message = line[6:].strip()
                else:
                    t, out, n = line.split()
                    with job.lock:
                        task["progress"] = [float(t), int(out), int(n)]
            code = p.wait()
            reader.join(2)
            with job.lock:
                job.processes.pop(i, None)
                if job.cancelled:
                    task["status"] = "cancelled"
                elif code == 0:
                    task["status"] = "done"
                else:
                    task["status"] = "error"
                    task["error"] = message or "The simulation stopped unexpectedly."
                    (job.folder / f"{i}.log").write_text("".join(errors))
        finally:
            self.slots.release()

    def cancel(self, job: Job):
        with job.lock:
            if job.data["status"] != "running":
                return
            job.cancelled = True
            running = list(job.processes.values())
        for p in running:
            p.kill()
        for p in running:
            p.wait(2)
        job.data["status"] = "cancelled"

    def close(self):
        for job in list(self.jobs.values()):
            self.cancel(job)

    def _prune(self):
        done = sorted((j for j in self.jobs.values() if j.data["status"] != "running"), key=lambda j: j.data["created"])
        for job in done[: max(0, len(done) - KEEP + 1)]:
            shutil.rmtree(job.folder, ignore_errors=True)
            del self.jobs[job.id]

    def report(self, job: Job) -> dict:
        """Everything the results screen shows, worked out from the raw result files."""
        d = job.public()
        out = {"job": d, "versions": {}}
        if job.data["kind"] == "run":
            for v in d["versions"]:
                out["versions"][v] = analysis.summary(job.results(v))
            if len(d["versions"]) == 2:
                a, b = (self._by_run(job, v) for v in d["versions"])
                both = sorted(a.keys() & b.keys())
                out["compare"] = analysis.compare([a[i] for i in both], [b[i] for i in both])
        else:
            v = d["versions"][0]
            base = self._by_run(job, v)
            if d["of"] in self.jobs:
                base = self._by_run(self.jobs[d["of"]], v) | base
            out["bottlenecks"] = []
            for s in d["test"]:
                wide = self._by_run(job, v, s["ref"])
                both = sorted(base.keys() & wide.keys())
                out["bottlenecks"].append(s | analysis.verdict([base[i] for i in both], [wide[i] for i in both]))
        return out

    @staticmethod
    def _by_run(job: Job, version: str, ref: str | None = None) -> dict[int, dict]:
        return {t["run"]: json.loads((job.folder / f"{i}.json").read_text()) for i, t in enumerate(job.data["tasks"])
                if t["version"] == version and (t.get("variant") or {}).get("ref") == ref and t["status"] == "done"}
