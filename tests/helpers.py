import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clowdsafe import engine, geometry, people, sample  # noqa: E402
from clowdsafe.model import Project  # noqa: E402


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def project(floors, links=(), **extra):
    """A small building; floors are dicts with at least an outline."""
    floors = [{"id": f"f{i}", "name": f"Floor {i}", **f} for i, f in enumerate(floors)]
    extra.setdefault("people", {"count": 50, "react_s": 0, "regulars": 1})
    return Project.model_validate({"id": "t", "name": "Test", "versions": [{"id": "v", "name": "V", "floors": floors,
                                                                           "links": list(links)}], **extra})


def mall(**people_settings):
    d = sample.sample_project()
    d["people"].update(people_settings)
    return d


def texts(p, level=None):
    b = geometry.check(p, p.versions[0])
    return [i["text"] for i in b.issues if level in (None, i["level"])]


def simulate(p, seed=1, version=0):
    b = geometry.check(p, p.versions[version])
    assert b.ok, b.issues
    return engine.Run(b, people.draw(b, p.people, seed)).run()
