"""R1, R4, B6, Q-6, Q-8, Q-9: the program behind the screen."""
import json
import os
import time

import psutil
import pytest
from fastapi.testclient import TestClient
from helpers import mall

from clowdsafe.server import create


@pytest.fixture
def client(tmp_path):
    with TestClient(create(tmp_path)) as c:
        yield c


def wait(client, jid, seconds=300):
    end = time.time() + seconds
    while time.time() < end:
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.2)
    raise TimeoutError


def workers():
    return [p for p in psutil.Process(os.getpid()).children(recursive=True) if "clowdsafe.worker" in " ".join(p.cmdline())]


def test_save_reopen_and_two_windows(client):
    d = client.get("/api/projects/example-mall").json()
    d["project"]["name"] = "My mall"
    r = client.put("/api/projects/example-mall", json=d)
    assert r.status_code == 200 and r.json()["rev"] == d["rev"] + 1
    assert client.get("/api/projects/example-mall").json()["project"] == d["project"]
    assert client.put("/api/projects/example-mall", json=d).status_code == 409


def test_q8_an_imported_file_is_cleaned(client):
    d = mall()
    d["name"] = "Mall of jane.roe@example.org"
    d["comment"] = "call Jane Roe, +358 40 123 4567"
    d["versions"][0]["floors"][0]["rooms"][0] |= {"name": "Shop /home/jane/x", "owner": "Jane Roe"}
    pid = client.post("/api/projects", json={"kind": "import", "project": {"project": d}}).json()["id"]
    stored = json.dumps(client.get(f"/api/projects/{pid}").json())
    for word in ("jane", "Jane", "Roe", "@", "4567"):
        assert word not in stored
    assert client.post("/api/projects", json={"kind": "import", "project": {"a": 1}}).status_code == 422


def test_q9_only_this_computer_may_ask(client):
    assert client.get("/api/projects", headers={"host": "evil.example"}).status_code == 400
    assert client.post("/api/projects", json={}, headers={"origin": "http://evil.example"}).status_code == 403
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]
    assert client.get("/api/projects/..%2F..%2Fetc").status_code == 404


def test_a_building_with_mistakes_does_not_run(client):
    d = mall()
    for e in d["versions"][0]["floors"][0]["exits"]:
        e["open"] = False
    r = client.post("/api/jobs", json={"project": d, "versions": ["v1"], "runs": 1})
    assert r.status_code == 422 and "no open exit" in r.json()["detail"]


def test_r1_cancel_stops_within_two_seconds(client):
    j = client.post("/api/jobs", json={"project": mall(count=1500), "versions": ["v1"], "runs": 6}).json()
    end = time.time() + 30
    while not any(t.get("progress") for t in client.get(f"/api/jobs/{j['id']}").json()["tasks"]) and time.time() < end:
        time.sleep(0.1)
    assert workers()
    t = time.time()
    assert client.delete(f"/api/jobs/{j['id']}").json()["status"] == "cancelled"
    while workers() and time.time() - t < 5:
        time.sleep(0.05)
    assert time.time() - t < 2 and not workers()


def test_r4_b6_run_compare_and_prove_the_bottleneck(client):
    d = mall(count=700, react_s=15, react_spread="alike")
    wide = json.loads(json.dumps(d["versions"][0])) | {"id": "v2", "name": "Wider stairs"}
    for k in wide["links"]:
        if k["kind"] == "stair":
            k["width"] = 3.2
    d["versions"].append(wide)
    j = client.post("/api/jobs", json={"project": d, "versions": ["v1", "v2"], "runs": 3}).json()
    assert wait(client, j["id"])["status"] == "done"
    rep = client.get(f"/api/jobs/{j['id']}/report").json()
    for v in ("v1", "v2"):
        assert rep["versions"][v]["failed"] == 0 and rep["versions"][v]["all_out_s"]["runs"] == 3
    assert rep["compare"]["runs"] == 3 and rep["compare"]["most_out_s"]["difference_s"] < -5
    raw = client.get(f"/api/jobs/{j['id']}/0.json").json()
    assert raw["people"] == 700
    assert len(client.get(f"/api/jobs/{j['id']}/0.bin").content) == raw["frames"] * 700 * 5
    b = client.post(f"/api/jobs/{j['id']}/bottlenecks", json={"version": "v1"}).json()
    assert wait(client, b["id"], 600)["status"] == "done"
    found = client.get(f"/api/jobs/{b['id']}/report").json()["bottlenecks"]
    assert any(x["answer"] == "bottleneck" and x["kind"] == "link" for x in found), found


def test_q6_first_result_for_1000_people_within_two_minutes(client):
    t = time.time()
    j = client.post("/api/jobs", json={"project": mall(count=1000), "versions": ["v1"], "runs": 1}).json()
    slowest = 0.0
    while client.get(f"/api/jobs/{j['id']}").json()["status"] == "running":
        a = time.time()
        client.get("/api/projects")
        slowest = max(slowest, time.time() - a)
        time.sleep(0.2)
    assert client.get(f"/api/jobs/{j['id']}").json()["status"] == "done"
    print("first result after", round(time.time() - t), "s; slowest answer meanwhile", round(slowest, 3), "s")
    assert time.time() - t < 120 and slowest < 0.5
