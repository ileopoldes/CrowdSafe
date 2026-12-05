# Changelog

Newest first. One entry per finished step: what changed, what we learned, what is next.

## M1: a mall you can edit, run and watch (2026-12-05)

- Built the program: drawing, people, runs in the background, playback, ranges, bottleneck test, crowding map, comparison of two
  versions, printable report. Start it with `./start.sh`.
- 48 automatic tests cover all M1 requirements.
- Found and corrected: exits passed 1.7 instead of 1.3 people per metre and second (also in P3, P7 and P9); people blocked each other
  head-on; people swept into an escalator blocked it; a narrow
  stair used both ways locked up. See C2 in `docs/challenges.md`.
- D10 to D13 approved. D14 to D16 were decided while building.
- Next: stair data and visitor counts from you, then M2 (fire).

## Requirements and challenge studies (2026-12-04)

- Decisions D4 to D9 and all defaults approved. D10 to D13 proposed.
- Wrote the requirements (M1 in detail) and a study of ten challenges.
- Ran six more probes. Linked floors match a simulated stair (P7); artificial freezes can be removed (P6, P8); a
  quick model plus a short race found the best of 120 layouts with 47 runs instead of 600 (P9); the occupancy formula
  works (P10); "doors they know" explains the Station nightclub better than "nearest door" (P11).
- Added a tool that removes personal data from FDS input files before they are uploaded.
- Corrected P2: a small body radius does not fully prevent freezes.
- Next: approve D10 to D13, then build M1.

## M0: Investigation (2026-12-04)

- Set up the documentation and the decision log.
- Read pyFDS-Evac 0.7.0 (code and documentation) and compared it with FDS+Evac.
- Ran five probes. Main lessons: stairs cannot be skipped (P3), the detailed model alone is too slow
  to search layouts (P1), body size matters more than expected (P2), differences between people
  change casualty counts (P4), and we have a real disaster to measure ourselves against (P5).
- Next: answers to Q1 to Q6 in `docs/decisions.md`, then M1.
