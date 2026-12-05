# ClowdSafe

Evacuation and crowd simulation for malls, arenas and other busy buildings: change the layout, the
number of visitors, the exits or the procedure, and see how the chances change.

**Status: M1 works.** You can draw a building with several floors, describe the people in it, run the
evacuation, watch it, compare versions and print a report. There is no fire or smoke yet.

## Start it

```bash
./start.sh
```

It opens in the browser at http://127.0.0.1:8760 with an invented two-floor mall. The first start installs what it needs
(once, about 100 MB, needs the internet); after that it works offline. Stop it with Ctrl+C.

1. **Building:** choose a tool on the left and draw, or click something to change it. The checks on the right name anything that is wrong.
2. **People:** type how many there are, or let ClowdSafe predict it from opening hours and visitors.
3. **Run…:** choose how many runs. The first result appears after about half a minute for 900 people.
4. **Results:** play the evacuation, see the range of times, test which bottlenecks are real, show crowded places, open the report.
5. **Copy version:** change the copy and run both to compare them with the same people.

Buildings and the last 30 calculations are stored in `data/`, on this computer only.

**It is not a certificate.** The report lists what every result rests on; several numbers are still placeholders.

## Read in this order

1. [docs/requirements.md](docs/requirements.md): what ClowdSafe must do, and how we know it does. **Start here.**
2. [docs/challenges.md](docs/challenges.md): each hard problem, what we tried, how we will solve it.
3. [docs/decisions.md](docs/decisions.md): what is decided and what waits for you.
4. [docs/model-plan.md](docs/model-plan.md): the order of work and the model behind it.
5. [docs/gap-analysis.md](docs/gap-analysis.md): what other tools lack.
6. [docs/data-sources.md](docs/data-sources.md): data we have, data to fetch, personal data, licences.
7. [docs/vision.md](docs/vision.md): the goal and the words we use.

[CHANGELOG.md](CHANGELOG.md) records what changed and when.

## Keeping it up to date

| When | Write it in |
|---|---|
| We choose something | a row in `docs/decisions.md` |
| We learn something about a tool or a model | `docs/gap-analysis.md`, tagged [ran], [read] or [memory] |
| The product must do something new | `docs/requirements.md`, with a check |
| We solve or discover a hard problem | `docs/challenges.md` |
| We find data | `docs/data-sources.md` |
| A step is finished | `CHANGELOG.md` |

## The program

| Where | What |
|---|---|
| `clowdsafe/model.py` | What a building file contains; cleans files from outside |
| `clowdsafe/geometry.py` | From the drawing to walkable areas; the checks |
| `clowdsafe/people.py`, `occupancy.py` | Invents the people of a run; predicts how many there are |
| `clowdsafe/engine.py` | One simulated evacuation |
| `clowdsafe/assumptions.py` | Every number the simulation rests on, and where it comes from |
| `clowdsafe/analysis.py` | Ranges, comparisons, proof of bottlenecks |
| `clowdsafe/jobs.py`, `worker.py`, `server.py` | Runs in the background; the local web server |
| `clowdsafe/web/` | The screen (plain JavaScript, nothing to build) |

Tests: `uv pip install -p ~/.cache/clowdsafe/app -r requirements-dev.txt`, then
`~/.cache/clowdsafe/app/bin/python -m pytest tests` (about 6 minutes). `tests/random_buildings.py` tries random buildings.

## Run the experiments again

Needs Linux, Python 3.12, `uv` and access to PyPI.

```bash
research/setup.sh     # installs pinned versions into ~/.cache/clowdsafe
research/run_all.sh   # about 1 hour 50 minutes on 4 cores; writes research/results/
```

| Probe | Question |
|---|---|
| `p1_scale.py` | How fast is JuPedSim with thousands of people? |
| `p2_door.py` | Do crowds pass a door at a sensible rate, and do they ever freeze? |
| `p3_floors.py` | Can we simulate two floors and a stair, and does it matter? |
| `p4_scatter.py` | What do differences between people do to casualty counts? |
| `p5_pyfds_evac.py` | How does pyFDS-Evac do on a real fire field and on a real disaster? |
| `p6_body.py` | Which body size gives a realistic door flow? |
| `p7_stairs.py` | Do linked floors match a fully simulated stair? |
| `p8_unfreeze.py` | Can we remove artificial freezes? |
| `p9_search.py` | Can a quick model find the best exits? |
| `p10_occupancy.py` | Does the formula for the number of people work? |
| `p11_habit.py` | Do people go for the doors they know? |

`tools/clean_fds_decks.py` removes personal data from FDS input files; `tools/test_clean_fds_decks.py` checks it.
