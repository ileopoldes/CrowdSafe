# Gap analysis: what exists, what is missing, where ClowdSafe can be better

Based on FDS+Evac (as documented by the pyFDS-Evac team), pyFDS-Evac 0.7.0 and JuPedSim 1.4.2.

**How sure are we?** Each claim carries a tag.
**[ran]** we ran it here, script in `research/probes`. **[read]** we read it in the source code or
official documentation of pyFDS-Evac 0.7.0. **[memory]** general knowledge, not checked: verify
before telling a client.

## In short

1. **Two of the three FDS+Evac limits you listed are already partly solved** by pyFDS-Evac.
   Building ClowdSafe around them would be catching up, not getting ahead.
2. **The real opening is the combination nobody offers openly:** several floors, a crowd that
   behaves like people, danger from the crowd itself, and honest percentages over many runs.
3. FDS+Evac was removed from FDS in December 2021 [read]. pyFDS-Evac succeeds it, but **lost floors, stairs,
   herding, per-door familiarity and smoke-triggered reaction** on the way [read].
4. pyFDS-Evac calls itself unvalidated research software, "not intended for regulatory or design
   use" [read]. Anything we build on it starts from there.

## Your three points, checked

| Your point about FDS+Evac | Today | What is left for us |
|---|---|---|
| **Geometry** is tied to a rectangular grid | True for FDS+Evac. pyFDS-Evac walks people on free-form shapes [read]. The *smoke* still comes from the rectangular FDS grid | Little in plan view. **The gap is vertical:** pyFDS-Evac is single-floor, and JuPedSim refuses areas that are not connected [ran] |
| **Visibility** only slows people; stairs cannot turn | Slowing is still there, and pyFDS-Evac adds reading exit signs through smoke and avoiding smoky routes [read]. Stairs do not exist at all in pyFDS-Evac [read]. We could not check the FDS+Evac turning limit itself | **Stairs with turns** (P3 shows a way). Also: people there judge routes by smoke they cannot see yet, even future smoke [read] |
| **Incapacitation** ignores differences between people | True for FDS+Evac and for pyFDS-Evac *by default*. An option gives each person their own tolerance [read] | **Linking the traits.** Tolerance is drawn independently of walking speed, so a frail person is as likely to be fast as slow [read]. Activity level is fixed too [read] |

## Gaps worth going after, in order

| # | Gap | What exists now | Why it matters for malls and arenas | Effort |
|---|---|---|---|---|
| 1 | **Floors, stairs, escalators** | FDS+Evac had floors and stairs; pyFDS-Evac has none [read] | Without it there is no mall. The shortcut is unsafe: see P3 | Medium |
| 2 | **Percentages over many runs** | pyFDS-Evac runs one case at a time; its guide shows how to loop by hand [read] | Your "in X % of cases". Needs speed: see P1 | Medium |
| 3 | **Danger from the crowd itself** | No crush or crowd-pressure outcome in pyFDS-Evac; JuPedSim does not report contact forces [read] | In arenas and concerts people can die with no fire at all | Hard: little data |
| 4 | **Following, families, habit** | FDS+Evac had herding and follower types; pyFDS-Evac people never follow each other [read] | Main suspect for the mismatch in P5 | Medium |
| 5 | **Finding a better layout** | Not in pyFDS-Evac [read] | Your "find the better option" | Medium, after 2 |
| 6 | **How many people are inside** | The user must type it in [read] | Your prediction idea. A fixed headcount hides the bad days | Low |
| 7 | **Connected human traits** | Drawn independently [read] | Changes casualty counts: see P4 | Low to code, data needed |
| 8 | **Events other than fire** | Fire only [read] | Rain, flood, surge, blocked exit | Low to hard |
| 9 | **Start delay for shops** | Presets come from offices, mostly drills; smoke does not end the delay [read] | Shoppers finish paying, look for their children | Low, data needed |

## What we measured

This is the first round, P1 to P5. The second round, on how to solve these problems, is in
[challenges.md](challenges.md).

![Results of probes P1 to P4](../research/results/summary.png)

**P1: Speed [ran].** One 7,200 m² mall floor. With 5,000 people inside, one second of evacuation takes
about 10 s of computing on one core at the standard time step, about 1.6 s with a step five
times coarser. Take these as rough: two repeats on this
machine differed by up to 80 %. *So:* a 5-minute evacuation costs up to
8 minutes even with the coarse step, and 300 runs of one layout up to about 10 hours on four
cores. Searching layouts needs a quicker model in front.

**P2: Doors [ran].** 150 people, one door.
- With the default body radius (0.20 m) **the crowd froze for good in 7 of 10 runs at a 0.8 m door** and
  1 of 10 at 1.0 m. pyFDS-Evac lists this as a known defect [read]. Such runs must never be
  counted as casualties.
- Changing the radius to 0.15 m gave no freezes in these runs and raised the flow by 44 to 72 %, depending
  on the door. (Correction: with more runs, P6 still saw 1 freeze in 20 at 0.8 m. P8 has the remedy.) *So:* fit this one number to measured crowds first, and show its effect on results.
- The coarser time step changed the flow by 7 % at most.
- The alternative movement model we tried (anticipation velocity) froze more often, and did not
  repeat exactly with the same seed.

**P3: Two floors [ran].** 200 people on each floor, one stair with a turn, one final exit.
- Counting the stair door as an exit, which is what pyFDS-Evac does when it imports such a file,
  says the upper floor is clear in 67 s (our own re-creation of that shortcut). With the stair included it takes 147 s: **the shortcut
  is more than twice too optimistic.**
- One simulation per floor joined by a stair "link" gave 145 s, and 207 s against 214 s for the
  whole building, *once the link had a flow limit measured on the stair alone*. Without it: 120 s.
- Limits: one building, one stair, down only, and the slowdown on stairs is a placeholder value.

**P4: People differ [ran].** Pure probability, no crowd. In smoke giving the median person 30 % of the
collapse dose, a model of identical people reports 0 collapses per 1,000; with personal
tolerance it is 100; if walking speed also varies and slow walkers are more vulnerable, 134. At a
low dose (10 %) the count more than doubles, from 7 to 17. How strongly speed and vulnerability go
together is **our assumption**, so read the direction, not the size.

**P5: A real disaster [ran].** The Station nightclub, 2003: people placed where survivors said they
were, four runs of unmodified pyFDS-Evac **without fire or smoke**.
- 34 % of door users left by the front door. The witness record says **51 %**.
- Typical miss: of the door users who started between the two bars, 62 % really left by the front
  door and none by the kitchen door. The model sent all of them to the kitchen door.
- Mismatch score 0.42 on a scale from 0 to 1, where a perfect model would score about 0.08.
- This is not a verdict on pyFDS-Evac: a run with the fire might do better, and we have no fire
  data for it. It is our **first number to beat**, and it fits the idea that people go to the door they know.
- Also run: smoke from a real FDS fire in a T-shaped corridor raised the mean time from 52 s to 63 s
  (5 runs each). The whole chain works on this machine.

## Other tools, for orientation [memory]

| Tool | Known for | Likely room for us |
|---|---|---|
| Pathfinder | Commercial, polished, 3-D, several floors, reads FDS smoke | Automatic search, percentages by default, crowd pressure |
| buildingEXODUS | Commercial, detailed behaviour and toxicity, long validation record | Ease of use, openness |
| MassMotion, Legion, Viswalk | Commercial, everyday flow in stations and malls at large scale | Fire and casualties are not their core |
| Vadere | Open source, research, many movement models | No fire link, not aimed at clients |

The commercial tools do have floors. Our claim against them must rest on gaps 2, 3, 5 and 7, and
someone should test the current versions before we say so in public.

## Where not to compete

- **Fire physics.** FDS does it. We read its output.
- **Yet another walking model.** Use JuPedSim, fit it to data, and contribute fixes.
- **Free-form floor plans as a selling point.** Already standard.
