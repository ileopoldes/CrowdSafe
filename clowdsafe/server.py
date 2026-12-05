"""The local web server. It listens on this computer only; nothing is sent anywhere (requirement Q-9).

    python -m clowdsafe.server [--port 8760]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, geometry, occupancy, people, sample
from .assumptions import ASSUMPTIONS, TOP_FLOOR_MARGIN
from .jobs import ROOT, Jobs
from .model import Project

WEB = Path(__file__).resolve().parent / "web"
MAX_BODY = 5_000_000


class Store:
    """Projects as one readable JSON file each."""

    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        if not any(folder.glob("*.json")):
            self.write(Project.model_validate(sample.sample_project()), 1)

    def path(self, pid: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", pid):
            raise HTTPException(404, "No such building.")
        return self.folder / f"{pid}.json"

    def read(self, pid: str) -> dict:
        p = self.path(pid)
        if not p.exists():
            raise HTTPException(404, "No such building.")
        return json.loads(p.read_text())

    def write(self, project: Project, rev: int):
        p = self.path(project.id)
        tmp = p.with_suffix(".part")
        tmp.write_text(json.dumps({"clowdsafe": __version__, "rev": rev, "project": project.model_dump()}, indent=1, ensure_ascii=False))
        tmp.replace(p)

    def save(self, project: Project, rev: int) -> int:
        with self.lock:
            now = self.read(project.id)["rev"]
            if now != rev:
                raise HTTPException(409, "This building was changed in another window.")
            self.write(project, rev + 1)
            return rev + 1

    def all(self) -> list[dict]:
        out = []
        for p in self.folder.glob("*.json"):
            try:
                d = json.loads(p.read_text())["project"]
                out.append({"id": d["id"], "name": d["name"], "floors": len(d["versions"][0]["floors"]),
                            "versions": len(d["versions"]), "changed": p.stat().st_mtime})
            except (ValueError, KeyError, TypeError):
                continue
        return sorted(out, key=lambda d: -d["changed"])


class Save(BaseModel):
    rev: int
    project: Project


class Start(BaseModel):
    project: Project
    versions: list[str]
    runs: int


class Check(BaseModel):
    project: Project
    version: str


def explain(err: ValidationError) -> str:
    e = err.errors()[0]
    where = ".".join(str(x) for x in e["loc"] if x not in ("body", "project"))
    return f"{e['msg'].removeprefix('Value error, ')} ({where})" if where else e["msg"].removeprefix("Value error, ")


def create(data: Path | None = None, cores: int | None = None) -> FastAPI:
    data = data or Path(os.environ.get("CLOWDSAFE_DATA", ROOT / "data"))
    store, jobs = Store(data / "buildings"), Jobs(data / "calculations", cores)

    @asynccontextmanager
    async def life(_):
        yield
        jobs.close()

    app = FastAPI(title="ClowdSafe", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)
    app.state.jobs, app.state.store = jobs, store
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Not allowed from another site."}, 403)
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            return JSONResponse({"detail": "This file is too large."}, 413)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                                                       "frame-ancestors 'none'")
        response.headers["Cache-Control"] = "no-cache"
        return response

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def invalid(_, err):
        return JSONResponse({"detail": explain(err)}, 422)

    def job_or_404(jid):
        if jid not in jobs.jobs:
            raise HTTPException(404, "This calculation is no longer there.")
        return jobs.jobs[jid]

    @app.get("/api/about")
    def about():
        return {"version": __version__, "cores": os.cpu_count(), "floor_margin": TOP_FLOOR_MARGIN,
                "assumptions": [{"status": s, "title": t, "text": x} for s, t, x in ASSUMPTIONS]}

    @app.get("/api/projects")
    def projects():
        return store.all()

    @app.post("/api/projects")
    def new(kind: str = Body("empty", embed=True), project: dict | None = Body(None, embed=True)):
        pid = uuid.uuid4().hex[:12]
        if kind == "sample":
            p = Project.model_validate(sample.sample_project(pid))
        elif kind == "import":
            raw = project.get("project", project) if isinstance(project, dict) else None
            if not isinstance(raw, dict) or "versions" not in raw:
                raise HTTPException(422, "This is not a ClowdSafe building file.")
            try:
                p = Project.model_validate({**raw, "id": pid})
            except ValidationError as err:
                raise HTTPException(422, f"This building file cannot be read: {explain(err)}") from None
        else:
            p = Project.model_validate(sample.empty_project(pid))
        store.write(p, 1)
        return {"id": pid}

    @app.get("/api/projects/{pid}")
    def project(pid: str):
        return store.read(pid)

    @app.put("/api/projects/{pid}")
    def save(pid: str, body: Save):
        if body.project.id != pid:
            raise HTTPException(422, "Wrong building.")
        return {"rev": store.save(body.project, body.rev)}

    @app.delete("/api/projects/{pid}")
    def delete(pid: str):
        store.path(pid).unlink(missing_ok=True)
        return {}

    @app.get("/api/projects/{pid}/file")
    def download(pid: str):
        d = store.read(pid)
        name = re.sub(r"[^A-Za-z0-9]+", "-", d["project"]["name"]).strip("-") or "building"
        return Response(json.dumps(d, indent=1, ensure_ascii=False), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.clowdsafe.json"'})

    @app.post("/api/check")
    def check(body: Check):
        v = next((v for v in body.project.versions if v.id == body.version), None)
        if v is None:
            raise HTTPException(404, "No such version.")
        b = geometry.check(body.project, v)
        look = occupancy.outlook(body.project.people)
        rows = [{"id": a.id, "name": a.name, "floor": v.floors[a.floor].id, "people": n, "capacity": a.capacity, "corridor": a.corridor}
                for a, n in zip(b.areas, people.expected(b, body.project.people, look["mean"]))]
        return {"issues": b.issues, "ok": b.ok, "areas": rows, "outlook": look}

    @app.post("/api/jobs")
    def start(body: Start):
        known = {v.id: v for v in body.project.versions}
        if not 1 <= len(body.versions) <= 2 or len(set(body.versions)) != len(body.versions) or any(v not in known for v in body.versions):
            raise HTTPException(422, "Choose one version, or two to compare.")
        if not 1 <= body.runs <= 200:
            raise HTTPException(422, "Choose between 1 and 200 runs.")
        for v in body.versions:
            b = geometry.check(body.project, known[v])
            if not b.ok:
                text = next(i["text"] for i in b.issues if i["level"] == "error")
                raise HTTPException(422, f"{known[v].name} cannot run yet. {text}")
        return jobs.start(body.project, body.versions, body.runs).public()

    @app.post("/api/jobs/{jid}/bottlenecks")
    def bottlenecks(jid: str, version: str = Body(embed=True)):
        base = job_or_404(jid)
        if base.data["kind"] != "run" or version not in base.data["versions"]:
            raise HTTPException(422, "Run the building first.")
        if base.data["status"] != "done" or not analysis_ready(base, version):
            raise HTTPException(422, "The runs must finish first.")
        return jobs.start_bottleneck(base, version).public()

    def analysis_ready(job, version):
        return any(not r["failed"] for r in job.results(version))

    @app.get("/api/jobs")
    def job_list(project: str):
        out = [j.public() for j in jobs.jobs.values() if j.data["project_id"] == project]
        for d in out:
            d["tasks"] = len(d["tasks"])
        return sorted(out, key=lambda d: -d["created"])

    @app.get("/api/jobs/{jid}")
    def job(jid: str):
        return job_or_404(jid).public()

    @app.get("/api/jobs/{jid}/report")
    def report(jid: str):
        return jobs.report(job_or_404(jid))

    @app.get("/api/jobs/{jid}/project")
    def job_project(jid: str):
        return job_or_404(jid).data["project"]

    @app.delete("/api/jobs/{jid}")
    def cancel(jid: str):
        j = job_or_404(jid)
        jobs.cancel(j)
        return j.public()

    @app.get("/api/jobs/{jid}/{number}.{ext}")
    def raw(jid: str, number: int, ext: str):
        p = job_or_404(jid).folder / f"{number}.{ext}"
        if ext not in ("json", "bin") or not p.exists():
            raise HTTPException(404, "This run is not finished.")
        return FileResponse(p, media_type="application/json" if ext == "json" else "application/octet-stream")

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/report")
    def report_page():
        return FileResponse(WEB / "report.html")

    app.mount("/", StaticFiles(directory=WEB))
    return app


def main():
    import uvicorn

    ap = argparse.ArgumentParser(description="ClowdSafe, on this computer only.")
    ap.add_argument("--port", type=int, default=8760)
    a = ap.parse_args()
    print(f"ClowdSafe {__version__} is running at http://127.0.0.1:{a.port}  (stop with Ctrl+C)", flush=True)
    uvicorn.run(create(), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    sys.exit(main())
