# Data sources

**How we got this list.** This machine could reach the Python package index (PyPI) but not
GitHub, Zenodo, NIST or journal sites. "Here" means the file is on this machine and we used it.
"Cited" means the pyFDS-Evac documentation gives the exact reference, but we have not opened
it. "From memory" means the author of this document recalls it exists: **check before relying on it**.

## Here now

All inside the pyFDS-Evac 0.7.0 source package, which `research/setup.sh` downloads.

| Data | What it gives us | Limits |
|---|---|---|
| **The Station nightclub fire, 2003** (Fahy, Proulx & Flynn 2011, Table 2) | Where 355 survivors stood and which way they got out; a floor plan; 333 people placed accordingly | Survivors only, 28 % left by windows, statements given to police afterwards. To check against, never to tune to |
| FDS smoke field, T-shaped corridor, 2 MW PVC cable fire | A real fire result we can run today | Smoke only, no toxic gas or temperature |
| 41 FDS input files (CO, heat, corridors, rooms) | Ready test fires, once FDS is installed | Inputs only; FDS must be run to get results |
| ISO 20414 test cases 8, 18, 19 as scenarios | Standard checks for evacuation software | The standard's text is copyrighted; we may use the tests, not copy the text |
| Start-delay curves (Lovreglio et al. 2019) | Ready-made distributions | **Offices, mostly drills.** Wrong for a mall; the paper has tables for other building types |

## To download, when convenient

| Data | Why we want it | Where | Status |
|---|---|---|---|
| FDS+Evac guide input decks (182 files) | The official FDS+Evac examples you asked for; should include stairs and several floors | github.com/tkorhon1/FDS-Evac-Guide | Cited. **GPL-3.0**: fine for our testing, not to be shipped inside a closed product |
| FDS itself, and 6.7.7, the last version with FDS+Evac | Run fires; run the original FDS+Evac for comparison | github.com/firemodels/fds | Cited |
| Schröder et al. 2020: room fire with evacuation maps | Published inputs, code and results to compare with | doi.org/10.5281/zenodo.3875550 | Cited |
| Lovreglio et al. 2019, all tables | Start delays for shops and public buildings | doi.org/10.1016/j.firesaf.2018.12.009 | Cited, may be paywalled |
| NIST investigation of the Station fire (NCSTAR 2) | Fire timeline, floor plan, victims | NIST | Cited by name only |
| Jülich pedestrian experiments | Measured paths of people at doors, corridors, stairs; the way to fix P2's body-radius problem | Jülich "Pedestrian Dynamics Data Archive" | From memory |
| NIST stair evacuation measurements | Speeds and flows on real stairs, for addition 1 | NIST technical notes | From memory |
| Crowd disasters: Love Parade 2010, Hillsborough 1989, Itaewon 2022 | Density and timing of real crushes, for addition 4 | Inquiry reports, papers | From memory |
| Public footfall counters (e.g. City of Melbourne) | Daily arrival patterns, for the occupancy model | City open-data portals | From memory |

**Nothing here blocks M1.** The most useful next would be the **Jülich door and stair experiments**
(to replace the textbook values in C1 and C2) and any **visitor counts** (C3).

## The FDS+Evac files and personal data

The download contains names and e-mail addresses of researchers, and the upload check complained. The rule
(D13): **do not upload anything the check flags, and do not try to get around the check.**

We do not need those files as they are:

| File | Needed? | Instead |
|---|---|---|
| FDS program and its manuals | No | For M2 we need *results* of a few fires; FDS can run on another computer |
| FDS+Evac guide (PDF) | No | You can type the few values we ask for |
| Guide input files (`*.fds`) | Only those with stairs, and only as an extra check of C1 | Clean them on your own computer first, see below |

**Cleaning, on your own computer.** Copy `tools/clean_fds_decks.py` there (needs Python 3.8+), then:

    python clean_fds_decks.py  FOLDER_WITH_THE_FILES  CLEANED  --stairs-only

It copies only `.fds` files that contain stairs, keeps only the technical lines, and drops every comment, which is where
names and addresses are written. Your originals stay as they are. Then open `CLEANED/report.txt`, which lists
the free text that is left, and check that it and the file names mention no person. Upload `CLEANED` only if the check accepts it. If
it still complains, stop there: we continue without these files.

We tested the tool on the 41 FDS files we already have: the technical content stayed identical, and one
researcher's name and home folder disappeared. We could not test it on the guide files themselves.

The cleaned files keep their licence (GPL-3.0) and say that they were changed. Keep your original copy,
with its authors and licence text. They are for our tests and are not shipped.
This is a practical rule, not legal advice.

## Licences of the software we build on

| Package | Licence | Meaning for a commercial product |
|---|---|---|
| pyFDS-Evac 0.7.0, PedPy, fdsvismap | MIT | Free to use and change, keep the notice |
| JuPedSim 1.4.2, fdsreader | LGPL-3 | Usable in a closed product as a separate library; changes to the library itself must be shared |
| FDS+Evac guide decks | GPL-3.0-only | Keep out of anything we ship |

Not legal advice; get it checked before the first sale.
