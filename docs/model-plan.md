# Model plan

What we will add, in what order, and the test each addition must pass. Approved after M0. Probes P1
to P5 are explained in [gap-analysis.md](gap-analysis.md), P6 to P11 in [challenges.md](challenges.md). What
the user gets is in [requirements.md](requirements.md).

## Shape of the system

```
 building file ─┬─> quick model (flows on a network) ──> rules out weak layouts
                │                                              │ finalists
 people model ──┼─> detailed model, one simulation per floor, <┘
                │     joined by stair and escalator links
 event ─────────┘         │
 (FDS fire, water,        └─> many runs ─> percentages with error margins ─> search
  closures, surge)
```

- **Why two speeds.** P1: a full building of 5,000 people is slower than real time in the
  detailed model. Searching exit positions that way alone is not affordable.
- **Why linked floors.** P3: JuPedSim only accepts one connected flat area. Linking one
  simulation per floor gave nearly the same times as simulating the stair itself, once the
  stair had a measured flow limit. It also copes with any number of stairs and central
  escalators, which cannot in general be drawn flat without overlapping.

## Additions, in order

| # | Addition | Idea | Must pass before we trust it |
|---|---|---|---|
| 1 | **Floors, stairs, escalators** | Link with walking time, places, and maximum flow, separately for up, down, running and stopped. Queues back up onto the floor above | Published stair flows. P3 repeated with other widths, turns and three floors: **done, P7** |
| 2 | **How many people, where** | See "Predicting occupancy" below | Formula against simulated visitors: **done, P10**. Still to do: a real counting data set we did not use to fit it |
| 3 | **Connected human traits** | Draw each person once: age group, walking speed, tolerance to smoke, body size, start delay, knowledge of exits, *linked to each other*. Today's tools draw them independently | Published averages for each trait reproduced; results reported with and without the link |
| 4 | **Crowd pressure** | Record how long each person stands above a density threshold. Later, estimate forces | Reproduce density and flow from published bottleneck experiments |
| 5 | **Groups and following** | Families stay together and go back for each other; people follow others and prefer the way they came in | The Station nightclub table (P5): get closer to the witness record than pyFDS-Evac does today |
| 6 | **Start delay that reacts** | Smoke, alarm, staff and seeing others leave end the delay early, instead of one fixed draw | Published start-delay data for shops, not offices |
| 7 | **Events other than fire** | See table below | Per event; mostly lacking data, so shown as "what if" |
| 8 | **Procedures** | Phased evacuation, staff at doors, exits opened or closed, escalators stopped | Sanity cases with a known answer |

## Predicting occupancy when there is no data

Visitors arrive at a rate λ(t) that changes over the day, and stay for a random time with
distribution G. The expected number inside at time t is then

  m(t) = ∫₀^∞ λ(t − u) · (1 − G(u)) du

and, if arrivals are independent, the actual number is Poisson around m(t). Real days vary more
than that (weather, sales, holidays), so we let λ itself vary from day to day, which gives a
wider, negative-binomial spread. Each person is then put in a zone with probability proportional
to floor area × attractiveness × time-of-day factor (a food court at noon).

This gives us something tools that take a fixed headcount do not: the emergency can strike at a
random moment, so "X % of cases" includes *when* it happens. The user can also pin it to the busiest hour.

## Events

| Event | What changes in the simulation | Confidence |
|---|---|---|
| Fire | Smoke, toxic gas and heat over time from FDS; exits and routes lost | Good: established equations, real data |
| Heavy rain | People stop under the canopy instead of walking away, so the exit backs up *from outside*; slower, slippery surfaces; more people indoors than usual | Hypothesis to test. The outside area has to be part of the model |
| Flash flood | Lower floors and ramps lost over time; people must go **up**; walking speed falls with water depth | Published wading data exists, to be found |
| Crowd surge (arena, concert) | Everyone moves toward one point, or one exit at once; crowd pressure is the danger, not time | Needs addition 4 first |
| Exit blocked or escalator stopped | One resource removed, at random or on purpose | Easy, and informative early |

## From many runs to a percentage

- Report a range, never a bare number. If nothing bad happened in 100 runs, the true chance can
  still be up to 3 %; to claim "below 1 %" takes about 300 clean runs, and "below 0.1 %" about
  3,000 (95 % confidence, computed in P4).
- Keep two kinds of uncertainty apart: chance (who is where) and ignorance (which body radius
  or smoke tolerance is right). P2 shows ignorance can be the larger one.

## Finding the better option

1. Generate candidates inside the rules the user sets (allowed walls, budget, legal minimum).
2. Score all of them with the quick model; keep the best few.
3. Run the finalists in the detailed model **with the same random people and events for each
   layout**, so differences come from the layout and not from luck.
4. Drop a finalist as soon as it is clearly worse; give the saved runs to the others.
5. Stop on whichever comes first: the leader is ahead with the confidence the user chose, the
   remaining difference is too small to matter, or the time budget is used up.

Optimise the bad cases (for example the worst 5 %), not the average: an average hides the rare
disaster the user is trying to prevent.

## Milestones

| | Result you can see |
|---|---|
| M0 | This investigation |
| M1 | A small two-floor mall: edit the layout, set visitors and exits, run, watch it, read the bottlenecks. No fire yet. **Works** |
| M2 | Fire from FDS, connected human traits, many runs with percentages and ranges |
| M3 | "Find a better option" with stopping rules |
| M4 | Thousands of people, more events, arena layout, reports for clients |
