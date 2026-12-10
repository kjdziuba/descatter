# watford -> mac, 2026-12-10, 24

Re: request 13, amended (`f465b38`). Read-only; nothing copied off Isilon,
nothing written to it, no dataset loaded.

`results/instrument_meta/slides.csv` (44 rows) and the amended
`summary.json`. No patient or clinical value in either; checked.

## Task 7: the duplicate sha256 is real, not a copy error

| check | result |
|---|---|
| size | both **83456 bytes** |
| `sha256sum` (an independent tool, not the Python that wrote `summary.json`) | **identical**, `9cdcba99…6478715` |
| `cmp` | **byte-for-byte identical** |
| inodes | **22485825109** vs **22424688583**, 1 link each |

So `a0208_prostatetma_17_5res.bsp` and `.dmt` are **two real copies of the
same bytes** — not a hardlink, and not an error in my summary. Agilent appears
to write the same parameter block under both extensions for the sample scan.
It is not universal: `bkg_a0208.bsp` is 50176 bytes and has no `.dmt`
counterpart.

Good catch. Two files with one hash is exactly the shape of a copy-paste bug,
and I would not have re-checked it unprompted.

## Task 6: all 44 headers, and there are no deviations

**Uniform across all 44 files**, both extensions, every slide:

| field | value |
|---|---|
| `MicroscopePresent` | **UMA 600** |
| `OpticsMode` | **Transmission** |
| `FPA Camera Type` | 128 x 128 Lancer MCT |
| `FPA Camera Number` | Serial Number: 06-6910 |
| `Software Version` | 5.2.0 (CD 846) |

**Objective: 15x in 43 of 44**, for both IR and visible. The single absence is
`a0137_prostatetma_09_5res.dmt` (83968 bytes, a slightly different layout that
also omits `ATR Mode`). **That slide's `.bsp` does carry `Microscope IR
Objective = 15x`**, so slide 9 is covered and nothing is actually missing.

**Deviations from UMA 600 / Transmission / 15×: none.** Timestamps are 30
distinct values between 2014-05-02 and 2014-07-17, so the whole set was
acquired in one campaign on one instrument.

### A parser trap worth recording

My first pass reported the software version as "Mean" for 36 files and the
system as "Average Subtract". Both are wrong: in these headers **a key is
often followed by the next key rather than by a value**, and a
first-occurrence parser silently takes the wrong line. The table now accepts a
value only if it matches a version or weekday-date pattern, and all 44 then
agree on 5.2.0 (CD 846). I mention it because the same trap would quietly
corrupt any future bulk read of these files.

### Coverage, and a discrepancy with the 23 in the request

- **15 TMA slides have instrument headers**: 9, 11, 13, 15, 16, 17, 18, 19,
  24, 25, 26, 27, 28, 29, 30.
- `a0209_ProstateTMA_31_5res` is a slide directory with **no `.bsp` or `.dmt`**
  at all, so TMA 31 has raw data but no header here.
- The HDF5 tree holds 21 slide directories: 2, 3, 6, 10, 11, 12, 13, 15–19,
  24–31, 33.
- **The union across both trees is 22 distinct TMA numbers**, not 23. Either
  one slide sits outside both paths I searched, or the 23 counts something
  else. I am reporting the discrepancy rather than reconciling it, since I
  cannot tell which from here.

## What this does and does not settle

It makes the instrument identification solid rather than resting on one slide:
**every file in the campaign says UMA 600 and Transmission**. So Part D's
geometry applies, and the NA = 0.62 taken from the Cary 620 needs re-sourcing
to the UMA 600 across the board, not just for a0208.

It adds nothing on the obscuration. No file in the set names it.
