"""Checks the cleaner: python test_clean_fds_decks.py  (uses the research environment)."""
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).parent
SRC = pathlib.Path(os.environ.get("CLOWDSAFE_ENV", pathlib.Path.home() / ".cache/clowdsafe")) / "pyfds_evac-0.7.0"
sys.path[:0] = [str(HERE), str(SRC)]
from clean_fds_decks import clean  # noqa: E402
from pyfds_evac.core.fds_deck import parse_fds_text  # noqa: E402

NASTY = """\
Written by Jane Roe, Example Street 1, +358 40 123 4567, jane.roe@example.org
! File: /Users/jane/work/stairs.fds
&HEAD CHID='stairs', TITLE="Jane's test" / mail jane.roe@example.org
&MISC NOTE='see C:\\Users\\jane\\x and jane@example.org a/b' /
&STRS ID='Stair', XB=0,4, 0,8, 0.0,6.0, ! ask Jane Roe
   FAC_V0_DOWN=0.7, Jane='a!b' / Jane Roe
"""


def same(a, b):
    """Same groups and values, titles aside."""
    ra, rb = parse_fds_text(a).records, parse_fds_text(b).records
    strip = lambda r: (r.group, {k: v for k, v in r.params.items() if k.upper() != "TITLE"})
    return [strip(r) for r in ra] == [strip(r) for r in rb]


text, groups, hits = clean(NASTY.replace("Jane='a!b'", "TAG='a!b'"))
for word in ("Jane", "jane", "Roe", "@", "Street", "358"):
    assert word not in text, word
assert "a!b" in text and "a/b" in text and "FAC_V0_DOWN=0.7" in text and "STRS" in groups and hits == 2
assert "/Users" not in clean("&OBST ID='/Users/jane/x' /")[0]
try:
    clean("&OBST XB=1,2\n&MESH /")
    raise AssertionError("an unclosed record must be refused")
except ValueError:
    pass

n = 0
for p in sorted((SRC / "assets").rglob("*.fds")):
    raw = p.read_text(errors="replace")
    assert same(raw, clean(raw)[0]), f"technical content changed: {p}"
    n += 1
assert "kristian" in (SRC / "assets/Haspel/haspel.fds").read_text()
with tempfile.TemporaryDirectory() as t:
    r = subprocess.run([sys.executable, HERE / "clean_fds_decks.py", SRC / "assets", f"{t}/out"],
                       capture_output=True, text=True, check=True)
    left = "".join(q.read_text() for q in pathlib.Path(t, "out").rglob("*") if q.is_file())
    assert "kristian" not in left and "@" not in left
with tempfile.TemporaryDirectory() as t:
    src = pathlib.Path(t, "in")
    src.mkdir()
    (src / "stairs.fds").write_text(NASTY)
    (src / "flat.fds").write_text("&MESH IJK=1,1,1 /\n")
    (src / "letter.pdf").write_text("Jane Roe")
    subprocess.run([sys.executable, HERE / "clean_fds_decks.py", src, f"{t}/out", "--stairs-only"],
                   capture_output=True, check=True)
    assert sorted(q.name for q in pathlib.Path(t, "out").iterdir()) == ["report.txt", "stairs.fds"]
print(f"ok: {n} real decks keep the same technical content; names, e-mails and folders are gone")
