# Challenges and how we will approach them

One section per hard problem: what we tried, what we will do, what is still open. Everything with
a P-number was run here; the scripts are in `research/probes`, the raw numbers in `research/results`.

![Results of probes P6 to P11](../research/results/summary2.png)

## Where we stand

| # | Challenge | Status | Milestone |
|---|---|---|---|
| C1 | Floors and stairs | **Approach works** (P7) | M1 |
| C2 | Crowds that freeze; the right body size | **Approach works**, body size provisional (P6, P8) | M1 |
| C3 | How many people are inside | **Formula works**, real inputs missing (P10) | M1 |
| C4 | Which door people choose | **Better than today's tool**, not good yet (P11) | M1, M2 |
| C5 | Finding a better layout | **Approach works** on one building (P9) | M3 |
| C6 | Honest percentages | Arithmetic settled (P4) | M2 |
| C7 | Linked human traits | Planned, needs data | M2 |
| C8 | Fire data | Route clear, not started | M2 |
| C9 | Danger from the crowd itself | Planned, hardest | M4 |
| C10 | Rain, flood, surge | Ideas only | M4 |

## C1: Floors and stairs (P7)

**Tried.** Straight and turning stairs, 1.2 to 2.0 m wide, two and three floors. Each building was
simulated twice: with the whole stair, and with one simulation per floor joined by a link.

**Found.**
- Turning stairs pass about 19 % fewer people per metre than straight ones. One value for all
  stairs made turning stairs 11 % too fast, so each *type* needs its own value.
- With a value per type, the time to empty the building is within 5 % in all eight buildings.
- The time to clear the top floor is always too short, by 2 to 9 %. **That is the unsafe direction.**

**We will** use links, with a value per stair type, and add the 9 % as a stated margin until the cause is fixed.

**Open.** The slowdown on stairs is a placeholder, so these flows are not real-world values yet. Not
tried: people going up and down at once, escalators, a stair shared by many floors.

## C2: Frozen crowds and body size (P6, P8)

**Tried.** Six body radii against the door flow FDS+Evac assumes, 1.3 people per metre per second. Then a
remedy for freezes: if nobody in a doorway has moved for 3 seconds, those people turn
sideways for 1 second.

**Found.**
- A radius of **0.17 m** gives 1.26 to 1.31 at doors from 1.0 to 1.6 m. At 0.8 m it gives 1.13.
- Without the remedy 23 of 160 door runs froze; **with it none did**. In runs that were
  healthy anyway, the flow changed by less than 1 %, except at the worst case (0.20 m bodies, 0.8 m door: 5 % more).
- **Correction, found while building M1:** the *exits* in P3, P7 and P9 passed about 1.7 people per metre and second,
  not 1.3, because whoever is out vanishes and leaves room. Times in those studies are therefore too short where an exit was the limit.
  What they were for, comparing methods and ranking layouts, used the same exits on both sides. The product limits exits to 1.3.
- Stairs showed a second kind: two people pinned in the corner beside the opening. A wider watch
  zone solved that too.

- A whole mall showed two more: two people walking in opposite directions round the same corner block each other for ever,
  and people swept into the mouth of an escalator they do not want block it. Now people step to their right, and whoever is swept
  onto a stair takes it. With both rules 32 of 32 runs of the example mall finished (900 and 1,800 people); before, 1 of the first 5 got stuck.

**We will** use 0.17 m and the remedies, and count how often the remedy acts in every run. A run that
needs it a lot is telling us something is wrong.

**Open.** 1.3 is one textbook value. Measured crowds should replace it. Until then each result is
also run with 0.16 and 0.18 m to show how much this matters.

## C3: How many people are inside (P10)

**Tried.** The formula from [model-plan.md](model-plan.md) against 4,000 simulated days of individual visitors.

**Found.** Average and spread agree to about 2 %. In the invented example the busiest moment has 1,535
people on average, a random moment 806, and one busy moment in twenty more than 2,217. **The choice
of moment changes the crowd by more than a factor of two**, so every result must say which moment it is for.

**We will** ask for opening hours, visitors per day and usual length of stay: three things an
operator knows.

**Open.** Real arrival curves, and how much days differ. Any visitor count you can get helps.

## C4: Which door people choose (P11)

**Tried.** Six simple rules on the Station nightclub, compared with the witness record. Nothing was
fitted, and all six are shown in the figure.

**Found.**
- "Nearest door" is a bad model of people: mismatch 0.51, with 18 % at the front door against 51 % in reality.
- "Only doors they probably know" scores 0.29. Unmodified pyFDS-Evac scored 0.42 (P5). A perfect model would score about 0.08.
- Letting people also notice any door within 10 or 15 m makes it **worse**. That fits the 25 survivors who
  said they never noticed an exit sign.
- The rule now overshoots: 64 % at the front door against 51 %. Fire, crowding and people following
  each other are missing.

**We will** give each person a personal set of known doors, drawn from how often they visit, with a
small chance of noticing others.

**Open.** One building, one night, survivors only, and this compares the choice alone, without walking. A
mall has many entrances and more first-time visitors. We need a second case before trusting the numbers.

## C5: Finding a better layout (P9)

**Tried.** "Where should three exits go?" on the P1 mall floor, about 500 people, 10 possible
places, 120 layouts. We ran the detailed model on **all** of them (600 runs) to know the true
answer, then checked whether a shortcut finds it.

**Found.**
- It matters: the best layout gets 95 % of people out in 120 s, the middle one in 151 s, the worst in 203 s.
- The quick model (walking time plus a queue at each exit) takes under a thousandth of a second per score,
  against 15 s. Its ranking agrees well (0.86, where 1 is perfect) and it put the true best third.
- Quick model first, then a race between its top 12: **the true best, with 47 detailed runs instead of 600.**
- Using the same random days for every layout is worth about 15 times as many runs.
- On ten new days the winner was still first, but the next two were within 1 s: a tie. All three were
  about 26 s faster than the middle layout.

**We will** build it this way, and show ties as ties ("these three are equally good").

**Open.** One floor and clear air. With fire or several floors the quick model needs smoke and stairs, and
must be checked again like this. It also cannot see a crush.

## C6: Honest percentages

Nothing bad in 100 runs still allows a true chance of 3 %; claiming "below 1 %" takes about 300 clean
runs (P4). So results are ranges, and the number of runs follows from the claim. Failed runs are
shown, never silently dropped. Uncertain inputs such as body size are varied on purpose and shown separately
from chance.

## C7: Linked human traits

Draw an age group first, then speed, tolerance to smoke, body size and reaction time given that age group. This
is simple to code. The work is finding published values per age group. Until then the strength of the link is a slider whose
effect is shown, not a hidden constant.

## C8: Fire data

FDS is a separate program and is not needed for M1. For M2 we need results from a few fires, not FDS
itself: someone runs FDS, and ClowdSafe reads the output. Already here: one real smoke field and 41
input files. What to do about the FDS+Evac files is in
[data-sources.md](data-sources.md#the-fdsevac-files-and-personal-data).

## C9: Danger from the crowd itself

The walking model has no forces, so it cannot say when ribs break. First step: record how long each
person stands above a chosen density, and report "crush-exposed". P6 gives a warning: the highest
density at a 1.0 m door was 5.3 or 7.2 people per m² depending only on the body radius, so this result is worth
nothing until C2 is settled with measured crowds. Second step, later: a model with contact forces for
the few places where density gets dangerous.

## C10: Rain, flood, surge

- **Heavy rain:** the canopy outside becomes a room that fills up. Add the outside as one more "floor" with limited
  space and a slow way out; the machinery of C1 then does the rest. Quick to try after M1.
- **Flood:** floors close one after another, and the goal becomes going up. Needs stairs in both directions.
- **Surge:** depends on C9.
