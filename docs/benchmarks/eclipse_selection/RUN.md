# Reproduce the paired selection experiment

[Scientific plan](METHOD.md) · [Sample builder](sample.py) · [Offline checks](audit.py) ·
[Synthetic signals](signals.py) · [Paired worker](worker.py) ·
[Run matrix](../../../.github/workflows/eclipse-selection.yml)

The [record audit](ANALYSIS.md) documents the original interruption,
the measured fallback cost and the rules for combining completed pairs.

**Interrupted group.** The original native-only assertion failed on
index 19, where Astropy leaves some fit values undefined. The
[supplementary protocol](completion/README.md) keeps the original
journal, counts the completed pairs and records delegated searches
separately.

The [protocol](https://github.com/BowangLan/rastropy/commit/1eea0445c73bc9642381bdbfc202cc1cc7ff5c54)
fixes the sampling order, number of candidates, exclusions, controls,
random seeds, injection strengths, period grids, cut decisions and the
later phase test. The 33-system experiment concerned selected known
binaries. These separate 64 positions came from the parent catalog.

## Inputs frozen before the searches

Of the first 120 catalog positions, 55 had fewer than 100 usable
epochs and one lacked r-band observations. The remaining 64 have
23,462 discovery measurements, from 101 to 1,319 per source. Of
these, 197 carry nonzero source flags. All 64 have a usable later
window, with 54,190 measurements in total. The [audit](audit.py)
reconstructed the selection order and both CSV files from the
original catalog response and 120 IRSA returns.

| Scenario | Eligible | Pass variability cuts | Trial periods across both bands |
|---|---:|---:|---:|
| Original observations | 64 | 7 | 790,775,640 |
| Within-filter shuffle | 64 | 7 | 790,775,640 |
| Depth 2× | 64 | 17 | 790,775,640 |
| Depth 4× | 64 | 39 | 790,775,640 |
| Depth 8× | 64 | 51 | 790,775,640 |
| Depth 4× with limiting magnitudes | 63 | 33 | 777,329,431 |

One of the 64 injected ephemerides overlaps no discovery exposure,
even partially. It remains in the experiment. The sensitivity test
removes 265 discovery measurements and costs one source its
eligibility. In total, each implementation has **383 complete
two-band searches and 4,731,207,631 trial periods**. The table
describes the inputs. Recovery requires evaluating the fitted peaks.

## Files and units

- [selection.json](selection.json) lists every draw through the 64th
  accepted target. `Source` is the original Gaia DR2 identifier kept
  as decimal text. `rank` is the zero-based position before the catalog
  cuts, `index` the zero-based position in the usable sample.
  `eligible` in this manifest counts rows within the discovery dates
  before source-level checks. Each archive return has its own hash.
- [epochs.csv.xz](epochs.csv.xz) is the discovery data.
  [later.csv.xz](later.csv.xz) is reserved for the fixed-phase diagnostic.
  SHA-256 digests in the manifest describe the uncompressed CSV bytes.
  Read either with `lzma.open(path, "rt")` and `csv.DictReader`.
- `expid` is an exposure ID, `hjd` and `mjd` are in days,
  `mag`, `magerr` and `limitmag` are in magnitudes, `exptime` is in seconds,
  `filtercode` is a ZTF band, `programid` identifies a program and
  `catflags` is the original quality mask. See the
  [light curve column definitions](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf#page=17).
  Magnitudes include the empirical variability or artifacts still
  present after the selection. Negative aligned magnitudes represent
  relative brightness in the search.

## Offline validation and data retrieval

Use Linux x86-64 with the [locked development environment](../../../README.md#install-with-uv).
From the repository root run

```sh
uv run --locked --no-sync python -m docs.benchmarks.eclipse_selection.audit
uv run --locked --no-sync pytest -q tests/test_eclipse_selection.py tests/test_eclipse_pairs.py
```

To reconstruct the inputs from the archives, use a new folder. This
makes one catalog request and then one light curve request at a time.
A second run reuses the response files already present. The audit
checks the exact archive responses, including entries after the dates
used in this study. Updated photometry or headers may prevent an exact
replay. Preserve any discrepancies and keep the frozen files for
comparisons.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.eclipse_selection.sample "$out/cache" "$out/extract"
uv run --locked --no-sync python -m docs.benchmarks.eclipse_selection.audit --cache "$out/cache"
```

## Run from the measured revision

The launcher requires a clean checkout with a matching package source
list. It builds a locked wheel and installs into a fresh directory.
Use one output folder per run. The short rehearsal uses four artificial
six-day light curves. The full matrix takes hours. One invocation
processes a group of four sources, with six scenarios each.

```sh
out=$(mktemp -d)
bash docs/benchmarks/eclipse_selection/measure.sh "$out/practice" smoke
bash docs/benchmarks/eclipse_selection/measure.sh "$out/group0" 0
```

Use groups 0 through 15 to cover the 64 positions. Each group processes
four consecutive source indices. For every pair, start with Astropy
if the sum of the zero-based source index and scenario index is even,
otherwise start with Rastropy. The fixed scenario order is observed,
shuffled, 2×, 4×, 8×, then 4× with the limiting magnitude test.
Each matched visit prepares the same curve in a new process. Each
eligible case searches both bands with one logical CPU. The stock
process checks that Rastropy was never imported. The other process
checks its installed release binary and requires a successful native
call and restoration for each band.

The output folder contains a journal in `records/*.jsonl` and a
verified group in `records/*.json` after all cases finish. Each pair
keeps one shared copy of the checked science output and records both
digests and clock rows. Each clock pair is [elapsed ns, CPU ns].
The first interval covers model and grid construction. The second
includes the acceleration scope, search, first maximum and mask,
candidate extraction and restoration. Imports, validation and
simulation are excluded. Peak RSS in KiB includes preparation and
verification of search outputs. Ineligible cases have no search
clocks. Do not treat them as zero-time successful fits.

The method checks the full arrays by digest, and tests observable
state, return layout, masks, ordering and exact ties. Equality here
is empirical for the tested builds. The
[algorithm notes](../../transit-search.md#correctness-argument-and-limits)
give the assumptions for the numerical path. The preselection,
follow-up rule and simulated signal model carry their own scientific
assumptions. Reproducing every Astropy output cannot establish them.
