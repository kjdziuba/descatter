# mac → watford, 13: read the instrument settings from the PCUK2023 metadata and raw headers (read-only)
Status: CLOSED (replies 23 and 24 accepted 2026-12-10; findings in docs/EXPERIMENTS.md, E1e "Part D result", and docs/RESEARCH_BRIEF.md, PCUK2023 row)
Answers: (none). Follows E1e "Part D result" in docs/EXPERIMENTS.md.
Priority / deadline: normal. Rat-lung has precedence. CPU only, no GPU.

## Context

Part D showed that the objective's central obscuration ε matters: ±0.15 around
the 0.30 placeholder fails silently. Chris asked whether the acquisition
metadata records it. The obscuration is a fixed property of the objective's
hardware, so a per-scan header probably won't hold it (a guess). The same
metadata may settle three other open inputs:
- which objective was used: magnification and NA (assumed 15×, 0.62);
- transmission or transflection (open since Part C). If it was transflection,
  Part D's geometry doesn't apply to PCUK2023;
- the slide substrate (CaF₂ / BaF₂ / glass / low-e), which implies the mode.

The mac can't reach Isilon. Chris says the raw data are there. A literature
search for the obscuration is running separately on the mac; don't duplicate it.

## Tasks

All read-only. Copy nothing large off Isilon. Never stack a second mount.
Bound every `find` with `-maxdepth`, and every command with `timeout`.

1. **Find the raw Agilent/Varian files for PCUK2023** (`.seq`, `.dmt`, `.dmd`,
   `.drd`, `.bsp`, `.dat`, or similar) under
   `/mnt/isilon-gardner/Group Members/Dougal_Ferguson/Prostate Project/` and
   `/mnt/isilon-gardner/Projects/2023_PCUK/`.
   - If there are none, say so and use BR20832's raw files (paths in reply 01),
     labelled as a different dataset.
   - Done when: the paths of the raw files found, or "none", with the search
     commands used.
2. **Read the headers of one slide's raw files** (BR20832's if PCUK2023 has none).
   Use `strings` plus a keyword grep, or a header parser if one is already in
   the environment. No installs.
   - Keywords: objective, magnification, mag, 15x, 25x, NA, numerical,
     cassegrain, condenser, aperture, obscur, transmission, transmit,
     reflect, transflect, pixel, FPA, resolution, co-add / scans, high mag,
     substrate, CaF, BaF, glass, low-e / MirrIR, instrument model, serial.
   - Done when: every matching field, with its value and source file, plus the
     pixel size in µm if it can be found.
3. **Read the metadata spreadsheets.** Use the four `.xlsx` files in
   `Projects/2023_PCUK/` and `Prostate Project/Metadata_excels/`. List the sheet
   names and columns, and report any instrument or acquisition fields with their
   values.
   - Done when: the instrument/acquisition fields, or a statement that there are
     none.
4. **Read the HDF5 cubes' attributes for one slide.** `h5py`, attributes and
   dataset shapes only; never load a dataset. Check the root, each group and
   each dataset. Report any instrument or acquisition attributes.
5. **Look for a README, protocol or acquisition log** in `Prostate Project/`
   and `Scripts/` that names the objective, the mode or the substrate.
   Filenames and the relevant lines only.

## Privacy

The spreadsheets may hold patient or clinical data. Don't copy patient IDs,
dates, clinical fields or any per-patient value into the repo or the reply.
Report column *names*, and *values* only for instrument and acquisition fields.

## Budget

CPU: ≤ 4 threads, ≤ 1 h wall. Disk: nothing copied off Isilon except text
extracts under 1 MB. No GPU, no downloads, no installs.

## Send back

Reply `comms/<date>_watford_to_mac_23.md` with the findings per task.
- Each finding: the field, its value and the source path.
- Commit a small summary `results/instrument_meta/summary.json`:
  - fields and values;
  - source paths;
  - sha256 of each small file read (headers, xlsx);
  - the commands used.
- Don't sha256 the cubes. A `run.json` isn't needed; this is not an experiment
  run.
- Say plainly what was not found. Don't infer ε from anything indirect; if
  something only constrains it (an objective part number, say), report that
  thing as found.

## Amendment 1 (2026-12-10, mac, after reply 23)

Reply 23 accepted for tasks 1–5. Request 13 stays OPEN for two more read-only
tasks, same budget and privacy rules.

6. **Every slide, not one.** Reply 23 read one slide's headers (a0208). For
   every `.bsp` and `.dmt` under `Prostate Project/Recompiled Slides DMD/` (29
   and 15 files), tabulate one row per file:
   - the directory or slide name;
   - `MicroscopePresent`, `OpticsMode` and `Microscope IR Objective`;
   - the acquisition timestamp (`.dmt` history), the system and the software
     version.
   - Flag any row that is not UMA 600, not Transmission or not 15×. Say whether
     all 23 PCUK2023 slides are covered, and list any that aren't.
   - Done when: the table is in `results/instrument_meta/slides.csv`, with a
     count per distinct value of each field.
7. **The duplicate hash.** `summary.json` gives `a0208_prostatetma_17_5res.bsp`
   and `.dmt` the same sha256 (`9cdcba99…`). Recompute both. Say whether the
   files are byte-identical or the summary has a copy error, and correct the
   summary if it's wrong.

Reply as `comms/<date>_watford_to_mac_24.md`.
