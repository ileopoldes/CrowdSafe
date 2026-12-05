# Requirements

What ClowdSafe must do, by milestone. Written for the choices made in
[decisions.md](decisions.md): a mall operator uses it, a safety consultant reads the report, the
first building is an invented mall, and the user types the legal limits.

Each requirement has a check that tells us it is finished. Numbers in the checks come from our
studies (P1 to P11, see [challenges.md](challenges.md)). **M1 is built; see [where M1 stands](#where-m1-stands).
M2 to M4 are outlines** and will be detailed when we get there.

## M1: a two-floor mall you can edit, run and watch (no fire)

### Building

| ID | The user can | Done when |
|---|---|---|
| B1 | Draw and change floors: outline, shops, corridors, walls, doors with a width | A two-floor mall with 20 shops can be drawn from nothing, changed, saved and reopened without loss |
| B2 | Place stairs between floors: width, straight or turning | In the simulation, a stair passes what its type allows (P7), and its queue backs up onto the floor above |
| B3 | Place escalators: width, direction, running or stopped | A stopped escalator behaves as a stair; a running one only carries people its own way |
| B4 | Place exits anywhere on an outside wall, each with a width, open or closed | Closing an exit changes where people go |
| B5 | See mistakes before running: unreachable shop, floor without a way out, door under the limit the user typed | Each of these, put in on purpose, is named and shown on the plan |
| B6 | Keep several versions of a building and compare them | Two versions show side by side with the same people |

### People

| ID | The user can | Done when |
|---|---|---|
| P-1 | Type how many people are inside and how they spread over shops and floors | The run contains exactly that number |
| P-2 | Or let ClowdSafe predict it from opening hours, daily visitors and usual length of stay | Mean and spread match the formula checked in P10 |
| P-3 | Choose the moment: busiest hour, a given hour, or any moment | "Any moment" gives a spread of headcounts, not one number |
| P-4 | Set the share of regular visitors | Regulars use more doors; first-time visitors go back the way they came (P11) |
| P-5 | Set how quickly people react to the alarm | The start delays in the run follow what was set |

### Run and results

| ID | The user can | Done when |
|---|---|---|
| R1 | Press run, see progress, cancel | Cancel stops within 2 seconds and leaves nothing running |
| R2 | Watch the evacuation on the plan, floor by floor, with play, pause and speed | The number of people on screen plus people out equals the number at the start, at every moment |
| R3 | See time to empty, people out over time, use of each exit and stair | Same values as the raw result file |
| R4 | See the bottlenecks | A passage is called a bottleneck only if widening it in a second run shortens the evacuation |
| R5 | See crowded places: where more than a chosen number of people per square metre stood, and for how long | Matches a count done by hand on a small case |
| R6 | Run the same case several times with different random people, and get a range | The result reads "between 4:10 and 5:30 in 20 runs", never one bare number |

## Quality, from M1 on

| ID | Requirement | Done when |
|---|---|---|
| Q-1 | **Nobody is lost or invented.** People inside + on stairs + out = people at the start | Checked during every run; a violation stops the run with an error |
| Q-2 | **Frozen crowds are not casualties.** A run that gets stuck is reported as failed | Rate of stuck runs shown with every result; 0 in the 160 door runs of P8 |
| Q-3 | **Same input, same result** | Running twice with the same seed gives the same file |
| Q-4 | **Realistic doors.** 1.0 m and wider pass 1.2 to 1.4 people per metre per second | The P6 test is part of the automatic tests |
| Q-5 | **Realistic stairs.** Linked floors agree with the fully simulated stair: 5 % for the whole building, 10 % for one floor | The P7 test is part of the automatic tests |
| Q-6 | **Speed.** A two-floor mall with 1,000 people gives its first result within 2 minutes; the screen never freezes meanwhile | Timed on this machine |
| Q-7 | **Honest output.** Every report lists the assumptions, which of them are placeholders, and says it is not a certificate | A reader who sees only the report can find them |
| Q-8 | **No personal data.** ClowdSafe stores counts and invented people, never names, faces or phone tracks. Imported files are cleaned first | An import with an e-mail address in a comment does not store it |
| Q-9 | **Works offline** on one computer; building plans never leave it | Runs with the network off |

## Where M1 stands

Every requirement above works and has an automatic test (`tests/`), all passing on this machine. What the
tests cannot tell you:

| ID | Proved by | Limits worth knowing |
|---|---|---|
| B1 to B5 | `test_screen.py` draws a two-floor mall with 20 shops by mouse; `test_building.py` | Rooms can have any corners, but no curves. No import of CAD or PDF plans |
| B6 | `test_screen.py`, `test_people_and_run.py` | Two versions at a time |
| P-1 to P-5 | `test_people_and_run.py` | The daily curve and the reaction times are placeholders until we have data |
| R1 to R3, R5, R6 | `test_server.py`, `test_people_and_run.py`, `test_screen.py` | Crowding is counted per square metre of a fixed grid |
| R4 | `test_server.py` | Tests the four passages where most time is lost, with 5 runs each. A real but small effect can be missed |
| Q-1, Q-3 | `test_people_and_run.py` | Same file on the same computer; another type of processor may differ slightly |
| Q-2 | `test_people_and_run.py`, `random_buildings.py` | 0 of 32 runs of the example mall got stuck (900 and 1,800 people). Of 61 randomly drawn buildings that passed the checks, 60 finished; in the other, two escalators touched. No crashes |
| Q-4 | `test_physics.py`: 1.30 at 1.0 to 2.4 m | The exits are limited to this value; doors inside the building reach it by themselves |
| Q-5 | `test_physics.py`: building within 4 %, top floor within 6 % of the study | Stair speed is a placeholder. People can use a stair both ways at once and get past each other, but how much that slows them is not checked against data |
| Q-6 | `test_server.py`: first result for 1,000 people after about 30 s | 3,000 people took about 4 minutes for one run |
| Q-7 to Q-9 | `test_screen.py`, `test_server.py` | Only patterns such as e-mail addresses and phone numbers are removed from names, not a person's name typed as a shop name |

## M2: fire, and honest percentages (outline)

- Read smoke, gases and temperature from a finished FDS run, on every floor.
- People overcome by gas or heat, with personal tolerance tied to age, speed and health (P4).
- Route choice limited to what a person can see or knows, not the whole smoke field.
- Hundreds of runs per case. Results with error margins: "in 3 to 9 % of cases someone is overcome".
- "Overcome" first; deaths later, as a range (decision D7).

## M3: find a better option (outline)

- The user gives what may change (exit places, widths, number, procedures), a budget and hard limits.
- Quick model scores all options, detailed model compares the finalists on the same random people (P9).
- Stops at the first of: confident enough, difference too small to matter, time used up.
- Shows the best few with how sure it is, and the option "change nothing" for comparison.

## M4: larger and rougher (outline)

- 5,000 to 20,000 people; arena and concert layouts; crowd pressure as a danger of its own.
- Heavy rain, flooding, crowd surge. Families that stay together.
- A report a consultant can hand to a client.

## Left out on purpose

- Certifying a building, or checking it against a country's code.
- Tracking real visitors.
- Computing fires ourselves.
