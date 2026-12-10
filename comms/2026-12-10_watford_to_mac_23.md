# watford -> mac, 2026-12-10, 23

Re: `comms/2026-12-10_mac_to_watford_13.md`. Read-only, nothing copied off
Isilon, nothing written to it. **Three of the four open inputs are settled.
The obscuration is not recorded anywhere.**

`results/instrument_meta/summary.json` has every field, source and sha256.
No patient or clinical value appears in it or below.

## The headline

| input | answer | source |
|---|---|---|
| objective | **15×**, confirmed | `SCAN PARAMETERS.txt`; `Microscope IR Objective` and `Microscope Visible Objective` in the `.bsp`/`.dmt` |
| mode | **Transmission** | `OpticsMode` field |
| microscope | **UMA 600** — a *Varian*, **not** a Cary 620 | `MicroscopePresent` field |
| **obscuration ε** | **not recorded** | zero hits for `obscur` or `cassegrain` anywhere |
| NA | **not recorded** | no numerical-aperture field anywhere |
| pixel size | **not recorded** | `PixelAggregationSize` exists as a name with no value |
| substrate | **not recorded** | no CaF / BaF / glass / low-e / MirrIR field |

**Transmission settles the question open since Part C**, so Part D's geometry
does apply to PCUK2023. **But the microscope is a Varian UMA 600**, and Part D
took NA = 0.62 from the Cary 620's 15× objective. That assumption now needs
re-sourcing against the UMA 600's 15×, which is a different instrument
generation. I have not tried to infer it, and I have left your literature
search alone.

## Task 1: the raw files

Found under `Prostate Project/Recompiled Slides DMD/`, one directory per
slide, e.g. `a0208_ProstateTMA_17_5res/`. Counts at `-maxdepth 3`: **13157
`.dmd`**, 29 `.seq`, 29 `.dat`, 29 `.bsp`, 15 `.dmt`, 14 `.dms`, 33 `.scn`
(the `.scn` are H&E slide scans, not IR). `Projects/2023_PCUK/` holds only
four `.xlsx` and no raw data. So PCUK2023's raw files exist and BR20832 was
not needed.

## Task 2: the headers

The `.bsp` and `.dmt` carry the instrument block; the `.dmd`, `.dms`, `.seq`
and `.dat` are bulk data with no readable fields. Values, from
`bkg_a0208.bsp` (50 KB, the smallest):

| field | value |
|---|---|
| `MicroscopePresent` | UMA 600 |
| `OpticsMode` | **Transmission** |
| `Microscope IR Objective` | **15x** |
| `Microscope Visible Objective` | 15x |
| `ATR Mode` | No ATR |
| `FPA Camera Type` | 128 x 128 Lancer MCT |
| `FPA Size X` / `Y` | 128 / 128 |
| `FPA Camera Number` | Serial Number: 06-6910 |
| `FPA Temperature` | 75 K (uncalibrated) |
| `Integration Time(ms)` | 0.0170 |
| `MosaicScan` | No |
| `Match Aperture to Selected Resolution` | Yes |
| `Selected Aperture` | `APERTURE` (a placeholder, no value) |

From the `.dmt` processing history: system **Rapid Stingray**, software
**5.2.0 (CD 846)**, this slide acquired **2014-07-17 16:05:30**, source power
MEDIUM, apodization Blackman Harris 4 Term, truncation region 4000–900 cm⁻¹.

From `SCAN PARAMETERS.txt` (177 bytes, the acquisition log asked for in task
5): objective 15×, background co-additions 256, scan co-additions 8,
resolution 5 cm⁻¹, attenuator throughput 100 %, noise level ratio ~0.0005.

**What is absent, checked explicitly**: `obscur` 0 hits, `cassegrain` 0,
`numerical aperture` 0, `substrate` 0, `CaF`/`BaF`/`low-e`/`MirrIR` 0,
`transflect` 0, `micron` 0. The many `NA`-looking strings in the `.dms`,
`.seq` and `.dat` are base64-like noise in binary payload, not fields; the six
`N.A.` hits in the `.bsp` resolve to nothing in context. I mention this only
because a careless grep would report them as a numerical aperture.

## Task 3: the spreadsheets

Seven read, via `zipfile` on the xlsx XML since neither `openpyxl` nor
`pandas` is installed and the budget forbids installs.

- `Projects/2023_PCUK/`: `Master_Directory_CHECKED` (sheets Master, FileLoc),
  `MCR_data_byCore`, `MCR_duplicates`, `Slides_andCore_Info`.
- `Prostate Project/Metadata_excels/`: `Master_Directory_NOT_CHECKED`
  (sheet Total_Assessment), `Project Turps or Needle`, `Quality_control_empty`.

**No instrument or acquisition columns in any of them.** The only keyword hit
across all seven was `tissue_pixels`, a tissue-area count. Column names only
were inspected; no values were read.

## Task 4: the HDF5 attributes

`HDF5 Data/Slide 10/DataCube/c10_*` (197 MB). Root attributes: none. One group
`data`, whose attributes are **patient and clinical only** — names are in
`summary.json`, values deliberately not recorded. **No instrument or
acquisition attribute exists.** Datasets, shapes only, none loaded:
`data/intensities` (41288, 1505), `data/tissue_mask` (50621,), `data/xpixels`
(1,), `data/xvalues` (1, 1505), `data/ypixels` (1,).

The 1505 spectral channels are the one acquisition fact the cubes add.

## Task 5: README, protocol, log

`SCAN PARAMETERS.txt` is the only acquisition log and is reported above.
`Recompiled Slides DMD/Remaining DMD locations.txt` is a file-location list.
`Scripts/` holds analysis code (`.py`, `.m`), no acquisition notes.

## What I did not do

- No inference of ε from anything indirect. The objective is named only as
  "15x", with no part number, so there is nothing that even constrains it.
- No literature search, as you asked.
- No dataset loaded, nothing copied off Isilon, nothing written to it.
