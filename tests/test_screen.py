"""The screen, driven like a person does it: B1, B5, B6, P-2, R1 to R6, Q-7 and Q-9. Needs Playwright with Chromium."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
from helpers import ROOT

sync = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def address(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    python = os.environ.get("CLOWDSAFE_PYTHON", sys.executable)
    p = subprocess.Popen([python, "-m", "clowdsafe.server", "--port", str(port)], cwd=ROOT, env=os.environ | {"CLOWDSAFE_DATA": str(tmp_path_factory.mktemp("data"))})
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "/api/about")
            break
        except OSError:
            time.sleep(0.1)
    yield url
    p.terminate()
    p.wait(5)


@pytest.fixture(scope="module")
def browser():
    with sync.sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, address):
    pg = browser.new_page(viewport={"width": 1440, "height": 860})
    pg.problems, pg.outside = [], []
    pg.on("pageerror", lambda e: pg.problems.append(str(e)))
    pg.on("console", lambda m: pg.problems.append(m.text) if m.type == "error" else None)
    pg.on("request", lambda r: None if r.url.startswith((address, "blob:", "data:")) else pg.outside.append(r.url))
    pg.goto(address + "/#example-mall")
    pg.wait_for_selector("body.ready")
    yield pg
    assert not pg.problems and not pg.outside, (pg.problems, pg.outside)
    pg.close()


class Hand:
    """Moves the mouse in metres on the plan."""

    def __init__(self, page):
        self.p = page

    def at(self, x, y):
        sx, sy, left, top = self.p.evaluate("([x, y]) => { const v = clowdsafe.views[0], s = v.toScreen([x, y]), r = v.canvas.getBoundingClientRect(); return [...s, r.left, r.top]; }", [x, y])
        return sx + left, sy + top

    def drag(self, a, b):
        self.p.mouse.move(*self.at(*a))
        self.p.mouse.down()
        self.p.mouse.move(*self.at((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        self.p.mouse.move(*self.at(*b))
        self.p.mouse.up()

    def click(self, *a):
        self.p.mouse.move(*self.at(*a))
        self.p.mouse.click(*self.at(*a))

    def tool(self, key):
        self.p.keyboard.press(key)


def state(page, what):
    return page.evaluate(f"clowdsafe.state.{what}")


def until(page, test, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        if page.evaluate(test):
            return
        time.sleep(0.1)
    raise AssertionError(f"never happened: {test}")


CHECKED = "clowdsafe.state.check && clowdsafe.state.saving === 'saved'"


def new_building(page):
    page.click("#open")
    page.click("text=New empty building")
    until(page, "clowdsafe.state.project.name === 'New building'")
    page.wait_for_timeout(400)


def run(page, times, seconds=200):
    page.click("#run")
    page.check(f"[data-key=runs{times}]", force=True)
    page.click("[data-key=go]")
    until(page, "clowdsafe.state.mode === 'results' && clowdsafe.state.job?.status === 'done' && clowdsafe.state.report?.status === 'done'", seconds)
    page.wait_for_timeout(500)


def test_b1_draw_a_two_floor_mall_from_nothing(page):
    new_building(page)
    hand = Hand(page)
    # 60 x 30 m: five shops on each side of the corridor, on both floors
    for floor in range(2):
        if floor:
            page.click("text=+ Floor above")
        hand.tool("s")
        for i in range(5):
            hand.drag((12 * i, 0), (12 * i + 12, 9))
            hand.drag((12 * i, 21), (12 * i + 12, 30))
    v = state(page, "project.versions[0]")
    assert [len(f["rooms"]) for f in v["floors"]] == [10, 10]
    assert [len(f["doors"]) for f in v["floors"]] == [10, 10]  # every shop got a door to the corridor
    assert v["floors"][0]["rooms"][0]["points"] == [[0, 0], [12, 0], [12, 9], [0, 9]]
    # no way out yet: the checks say so
    until(page, "clowdsafe.state.check?.issues.some(i => i.text.includes('no open exit'))")
    hand.tool("t")
    hand.tool("r")
    hand.click(20, 15)
    until(page, "clowdsafe.state.project.versions[0].links.length === 1")
    page.keyboard.press("Escape")
    page.click("[data-key=floor0]")
    hand.tool("e")
    hand.click(0, 15)
    hand.click(60, 15)
    until(page, "clowdsafe.state.check?.ok && " + CHECKED)
    v = state(page, "project.versions[0]")
    assert len(v["floors"][0]["exits"]) == 2 and v["links"][0]["rot"] == 90
    # change: move a shop door, resize, rename, undo, redo
    hand.tool("v")
    hand.click(6, 4)
    page.fill("[data-key=name]", "Bakery")
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    hand.click(6, 4)
    hand.drag((12, 9), (11, 8))
    v = state(page, "project.versions[0]")
    assert v["floors"][0]["rooms"][0]["name"] == "Bakery" and v["floors"][0]["rooms"][0]["points"] == [[0, 0], [11, 0], [11, 8], [0, 8]]
    page.keyboard.press("Control+z")
    assert state(page, "project.versions[0].floors[0].rooms[0].points[2]") == [12, 9]
    page.keyboard.press("Control+y")
    until(page, CHECKED)
    before = state(page, "project")
    page.reload()
    page.wait_for_selector("body.ready")
    assert state(page, "project") == before


def test_other_tools_and_mistakes(page):
    new_building(page)
    hand = Hand(page)
    hand.tool("s")
    hand.drag((10, 5), (20, 15))
    hand.tool("w")
    hand.drag((30, 0), (30, 30))
    until(page, "clowdsafe.state.check?.issues.length > 0 && " + CHECKED)
    hand.tool("d")
    hand.click(30, 20)  # a door in the inner wall
    hand.click(10, 10)  # a second door for the shop
    hand.tool("b")
    hand.drag((40, 5), (50, 10))
    hand.tool("e")
    hand.click(45, 30)
    f = lambda: state(page, "project.versions[0].floors[0]")
    assert len(f()["walls"]) == 1 and len(f()["doors"]) == 3 and len(f()["voids"]) == 1 and len(f()["exits"]) == 1
    until(page, "clowdsafe.state.check?.ok && " + CHECKED)
    # B5: a mistake made on purpose is named, and clicking it selects the part
    hand.tool("v")
    for d in f()["doors"]:
        if d["host"] == f()["rooms"][0]["id"]:
            x, y = page.evaluate("id => { const f = clowdsafe.state.project.versions[0].floors[0], d = f.doors.find(d => d.id === id), r = f.rooms[0].points, a = r[d.edge], b = r[(d.edge + 1) % 4]; return [a[0] + d.t * (b[0] - a[0]), a[1] + d.t * (b[1] - a[1])]; }", d["id"])
            hand.click(x, y)
            assert state(page, "selected")["kind"] == "door"
            page.keyboard.press("Delete")
    until(page, "clowdsafe.state.check?.issues.some(i => i.text === 'Shop 1 on Ground floor cannot be reached: it has no door.')")
    page.click("text=Shop 1 on Ground floor cannot be reached")
    assert state(page, "selected")["kind"] == "room"
    page.click("#run")
    assert "cannot run yet" in page.inner_text("#note")
    # wrong numbers do not get in
    page.keyboard.press("Escape")
    hand.click(45, 31)
    page.fill("[data-key=width]", "0")
    page.keyboard.press("Enter")
    assert f()["exits"][0]["width"] == 2 and page.input_value("[data-key=width]") == "2"


def test_p2_predicting_people(page):
    page.click("#modes [data-mode=people]")
    page.check("[data-key=mode-predicted]", force=True)
    until(page, "clowdsafe.state.check?.outlook?.low !== clowdsafe.state.check?.outlook?.high")
    assert page.locator("svg.day").count() == 1
    page.check("[data-key=moment-any]", force=True)
    until(page, CHECKED)
    o = state(page, "check.outlook")
    assert o["high"] > 4 * o["low"]
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    until(page, CHECKED)
    assert state(page, "project.people.mode") == "typed"


def test_run_watch_compare_and_report(page, address):
    page.click("#modes [data-mode=people]")
    page.fill("[data-key=count]", "300")
    page.keyboard.press("Enter")
    until(page, CHECKED)
    # R1: cancel
    page.click("#run")
    page.click("[data-key=go]")
    until(page, "clowdsafe.state.job?.status === 'running'")
    page.click("text=Cancel")
    until(page, "clowdsafe.state.job?.status === 'cancelled'", 2)
    # R2, R3, R6
    run(page, 5)
    assert " to " in page.inner_text(".huge") and "In 5 runs" in page.inner_text("#panel")
    job = state(page, "job")
    raw = json.load(urllib.request.urlopen(f"{address}/api/jobs/{job['id']}/0.json"))
    shown = state(page, f"report.versions.v1.most_out_s")
    assert shown["low"] <= raw["most_out_s"] <= shown["high"]
    for t in (0, 40, 90.5, 150, 9999):
        page.evaluate("t => clowdsafe.player.seek(t)", t)
        page.wait_for_timeout(80)
        numbers = [int(x.replace(",", "")) for x in page.locator("#floors b").all_inner_texts()]
        assert sum(numbers) == 300, (t, numbers)
    page.evaluate("clowdsafe.player.seek(10)")
    page.click(".play")
    page.wait_for_timeout(700)
    page.click(".play")
    t = page.evaluate("clowdsafe.player.t")
    assert 13 < t < 20
    page.wait_for_timeout(200)
    assert page.evaluate("clowdsafe.player.t") == t
    # B6: a second version, side by side with the same people
    page.click("text=Copy version")
    page.evaluate("() => { const v = clowdsafe.state.project.versions[1]; for (const k of v.links) if (k.id === 's2' || k.id === 'm1') k.state = 'closed'; }")
    page.fill("[data-key=vname]", "One stair only")
    page.keyboard.press("Enter")
    until(page, "clowdsafe.state.check?.version === 'v2' && " + CHECKED)
    page.click("#run")
    page.check("[data-key=two]", force=True)
    page.check("[data-key=runs5]", force=True)
    page.click("[data-key=go]")
    until(page, "clowdsafe.state.job?.versions.length === 2 && clowdsafe.state.job.status === 'done' && clowdsafe.state.report?.status === 'done'", 200)
    page.wait_for_timeout(500)
    assert page.locator("#plan2").is_visible()
    assert page.inner_text("#caption") == "As built" and page.inner_text("#caption2") == "One stair only"
    assert "One stair only gets 95 % of the people out" in page.inner_text(".verdict") and "later" in page.inner_text(".verdict")
    same = page.evaluate("async () => { const { watch } = await import('/js/results.js'); const [a, b] = Object.values(watch.runs); let n = 0; for (let i = 0; i < a.n; i++) n += Math.hypot(a.x[0][i] - b.x[0][i], a.y[0][i] - b.y[0][i]) < 0.02; return n / a.n; }")
    assert same > 0.95
    # Q-7
    with page.expect_popup() as pop:
        page.click("text=Open the report")
    r = pop.value
    r.wait_for_selector("body.ready")
    text = r.inner_text("body")
    for must in ("This is not a certificate", "placeholder", "Speed on stairs", "Not included: fire", "same random people", "got stuck"):
        assert must in text, must
    r.close()
    # the building changed since: the old result says so and still shows its own plan
    page.click("#modes [data-mode=people]")
    page.fill("[data-key=count]", "310")
    page.keyboard.press("Enter")
    page.click("#modes [data-mode=results]")
    assert "have changed since this calculation" in page.inner_text("#panel")


def test_a_file_goes_out_and_comes_back(page, tmp_path):
    page.click("#open")
    with page.expect_download() as d:
        page.click("text=Save a copy of this building")
    d.value.save_as(tmp_path / "b.json")
    data = json.loads((tmp_path / "b.json").read_text())
    data["project"]["name"] = "Came back jane@example.org"
    (tmp_path / "c.json").write_text(json.dumps(data))
    page.set_input_files("input[type=file]", tmp_path / "c.json")
    until(page, "clowdsafe.state.project.name === 'Came back'")
    (tmp_path / "bad.json").write_text("{oops")
    page.click("#open")
    page.set_input_files("input[type=file]", tmp_path / "bad.json")
    page.wait_for_selector(".note.error.on")
    page.click("#buildings-dialog >> text=Close")
