# Decisions

One entry per decision. Never delete an entry; if we change our mind, add a new one and mark the
old one "replaced by Dn". Status: **decided**, **proposed** (waiting for you), **replaced**.
D4 to D9 and the defaults for Q1 to Q6 were approved by the project owner after M0, D10 to D13 before M1.

| # | Decision | Why | What it costs us | Status |
|---|---|---|---|---|
| D1 | Plain Markdown docs in one Git repository, few files | Easy to read, history for free | None | decided |
| D2 | Every claim about another tool is tagged [ran], [read] or [memory] | Clients will check us | A little discipline | decided |
| D3 | Research code in Python, versions pinned | JuPedSim and pyFDS-Evac are Python | None for research | decided |
| D4 | **Build on JuPedSim and reuse parts of pyFDS-Evac** instead of starting from zero | Years of work on walking and toxic dose; licences allow it | We inherit their bugs (P2) and their pace: pyFDS-Evac released 11 versions in October 2026 alone | decided (you, M0 review) |
| D5 | **One simulation per floor, joined by stair and escalator links** | Works in P3; any number of stairs | Each type of stair needs a measured flow limit | decided (you, M0 review) |
| D6 | **Two models: a quick one to rule layouts out, a detailed one for finalists** | P1: the detailed one alone is too slow to search with | Two models to keep consistent | decided (you, M0 review) |
| D7 | **Main results are "overcome" and "crush-exposed", with ranges** | That is what the science supports; see Q3 | Less dramatic than a death count | decided (you, M0 review) |
| D8 | **The Station nightclub table is our first benchmark, and we never tune to it** | Real disaster, usable now | We need other data for tuning | decided (you, M0 review) |
| D9 | A frozen simulated crowd is reported as a failed run, never as casualties | P2 | Some runs are wasted | decided (you, M0 review) |
| D10 | **Each stair type has its own flow value**, and top-floor times carry a 9 % margin | P7: one value for all was 11 % wrong on turning stairs | Every new stair type must be measured | decided (you, before M1) |
| D11 | **Body radius 0.17 m plus the freeze remedy**, provisional | P6 and P8 | Tied to one textbook door flow until we have measured crowds | decided (you, before M1) |
| D12 | **People use the doors they know**, not the nearest one | P11: closer to the witness record than nearest-door or today's pyFDS-Evac | One more input: the share of regular visitors | decided (you, before M1) |
| D13 | **Files with personal data do not enter the project.** We take technical content only, cleaned before upload | Not needed, and not ours to spread | One extra step per data set | decided (you, before M1) |
| D14 | **Exits let out at most 1.3 people per metre and second** | Found while building M1: without a limit they passed about 1.7, because nobody is in the way outside | Every exit behaves the same; ramps, steps or crowds outside are not seen | decided while building, please object if you disagree |
| D15 | **People step aside, let others off a stair, and whoever is swept onto a stair or through an exit takes it** | Without this, pairs blocked each other for ever and trapped people blocked an escalator | A few small rules of our own on top of JuPedSim; how often they act is shown in the report | decided while building |
| D16 | **A local web program**: Python behind, plain JavaScript in front, nothing sent out | Works offline (Q-9), no build step, the same engine as the research | One user at a time; no phone version | decided while building |

Template for a new row: *what we chose; why; what it costs; status.* If it needs more than a row,
add a section below with the same number.

## Questions answered

You accepted the default for every question. They now drive [requirements.md](requirements.md).

| # | Question | Why it matters | Answer |
|---|---|---|---|
| Q1 | Who uses it first: a safety consultant, a mall operator, or an event organiser? | Decides how much we hide and what the report looks like | Mall operator, with a consultant reading the report |
| Q2 | Mall first, or arena/concert first? | A mall needs floors first; an arena needs crowd pressure first, which has the least data | Mall |
| Q3 | Do you want a number of deaths? | Toxic dose tells us who is *overcome*. Deaths also depend on rescue time and further exposure, so the number would be much less certain | Show "overcome"; deaths later, as a range |
| Q4 | Open source or closed product? | Some test data is GPL and cannot ship in a closed product | Keep both possible |
| Q5 | Which country's rules apply first? | Minimum exit widths and travel distances limit the search | None built in; the user types the limits |
| Q6 | Do you have a real building we may use, with plans or visitor counts? | Best possible test | Invented mall |

## Known risks

- **Results are believed more than they deserve.** Ranges everywhere, and a plain statement of what
  has been validated.
- **Too little data** on crush, rain and shopper behaviour. Shown as "what if" until there is some.
- **Dependence on two young projects.** Versions pinned; the probes are rerun before every upgrade.
