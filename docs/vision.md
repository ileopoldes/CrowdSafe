# Vision and scope

## What ClowdSafe is for

A company describes its building, says how many people are in it and where the emergency
exits are, and finds out what is likely to happen when everyone has to leave. Then it changes
something (an exit, a corridor, the number of visitors, the procedure) and sees whether the
result gets better or worse.

The interesting part is what no single person intends: thousands of reasonable individual
decisions, plus physical limits, producing a blocked stair or a crush.

## How a user would work

1. **Building.** Enter floors, shops, corridors, stairs, escalators, exits.
2. **People.** Use real visitor data if there is any. If not, ClowdSafe predicts how many
   people are inside, where, and what they are like.
3. **Exits and procedures.** Place emergency exits; choose alarm timing, staff, phased or full
   evacuation.
4. **Event.** Fire, heavy rain or flooding, a crowd surge, a blocked exit.
5. **Results.** Many runs, not one: "in 8 % of cases at least one person is overcome", "the
   worst 5 % of cases take longer than 14 minutes", "this stair is the bottleneck in 70 % of
   cases". (Invented numbers, to show the form.)
6. **Find a better option.** The system tries exit positions and procedures until a stopping
   rule you set, and shows the best ones with how sure it is.

## Words we use precisely

| Word | Meaning here |
|---|---|
| Run | One simulated evacuation with one random draw of people and event |
| Case set | Many runs of the same building and event; the only thing we take percentages from |
| Overcome (incapacitated) | Too much toxic gas or heat to keep moving. **Not the same as dead** |
| Crush-exposed | Stood in a crowd dense enough to injure people, for long enough to matter |
| Death | Needs a further model on top of the two above (rescue time, further exposure). See question Q3 in [decisions.md](decisions.md) |
| Bottleneck | A place whose capacity, when raised, shortens the evacuation. Not merely a place that looks crowded |

## Not in scope for now

- Certifying a building or replacing a fire engineer. pyFDS-Evac says of itself that it is "not
  intended for regulatory or design use"; anything we build on it inherits that until we have
  done our own validation.
- Writing our own fire simulator. We read results from FDS, the public fire simulator by NIST.
