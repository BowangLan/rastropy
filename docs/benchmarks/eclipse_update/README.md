# Can a local fit still predict an eclipse several years later?

Suppose a full search gives one candidate period. Adding years of
photometry can help distinguish nearby periods. This example repeats
the fit at 64 times the original frequency density in a narrow window.
It keeps the first maximum, even if several periods fit equally well.

| Prediction | Observations used to fit | Where to look |
|---|---|---|
| Original | Discovery only | Both full [Keller grids](../keller_sample/README.md) |
| Refined | Same discovery data | Within one cycle over the discovery span, inside the winning band |
| Updated | Discovery plus 2020–23 | Exactly the refined grid |

All three predictions use the same 9,656 **separate** ZTF measurements
for evaluation. How often is a star fainter inside the predicted eclipse
than outside it? The [study plan](METHOD.md) fixes the comparison, including
what happens if no points land inside the window. We designed this
exploratory analysis after seeing the original fits on 2020–23 data.
The sample contains 33 known binaries. The data cannot tell us the
fraction of *new* discoveries a survey would make.

## Try one star

In a [uv checkout](../../../README.md#install-with-uv) use three files.
The [seeds](seeds.csv) give the band and zero-based frequency index of
each discovery peak. No published periods or evaluation measurements
are inputs to [the fitting code](../../../examples/ztf_update.py).

```sh
data=docs/benchmarks
early="$data/keller_sample/epochs.csv"
extra="$data/bls_resolution/later.csv.xz"
peaks="$data/eclipse_update/seeds.csv"
uv run --locked --no-sync python -m examples.ztf_update "$early" "$extra" "$peaks" stock.csv --target J1637+4917
uv run --locked --no-sync python -m examples.ztf_update "$early" "$extra" "$peaks" rust.csv --target J1637+4917 --rust
cmp stock.csv rust.csv
```

Each invocation fits two grids of 25,601 periods, covering 897 and
3,460 detections from that source. The two output rows include the
period in days, HJD origin, center relative to that origin in days,
duration, magnitude depth, first winning index, number of tied peaks
and all in-window exposure IDs in time order. `--rust` wraps the same
Astropy call with `accelerate_transit_search(workers=1)`. Use new file
names each time. To count all 66 fits and 1,597,506 trial periods
without computing any periodograms, run

```sh
uv run --locked --no-sync python -m examples.ztf_update "$early" "$extra" "$peaks" plan.csv --plan
```

Inputs use the columns `name, expid, hjd, mag, magerr, filtercode`.
Each star needs at least 100 discovery detections including r, positive
uncertainties, finite values, unique decimal exposure IDs and strictly
increasing dates across the two files. Leave the original date and
quality cuts in place. Ranks, filters and time units matter. The
[tests](../../../tests/test_eclipse_update.py) exercise both frequency
limits, the unchanged seed period, date boundaries and ordered masks.

## Audit the samples

```sh
uv run --locked --no-sync python -m docs.benchmarks.eclipse_update.sample
```

This checks the 20,879 discovery observations, 36,017 updates, the
[2024–25 evaluation file](evaluation.csv.xz), [selection counts](selection.json)
and seeds offline. To repeat extraction, append `--compare DIR` with
the exact 33 [original responses](../keller_sample/provenance.json).
The public data end before the last date in the window. We retained
240 nonzero quality flags below 32768. See [data credits and limitations](../keller_sample/METHOD.md#data-credit).

## Repeat the comparison

On Linux x86-64 with Git, curl and uv, start in a clean checkout
and choose an output directory that does not yet exist.

```sh
bash docs/benchmarks/eclipse_update/measure.sh /tmp/local-eclipse-fits full
```

Use `practice` for a four-visit functional check on J1637+4917.
Both Astropy processes and both public-wheel processes in the rehearsal
agreed on the full fit results and CSV. This check contributes no timing
observations to the full study. The [workflow](../../../.github/workflows/eclipse-update.yml)
runs a complete warmup and eight matched rounds. The clocks include
file handling, model setup, scopes, selection, masks and CSV output.
They exclude the earlier discovery, subsequent evaluation and additional
verification. Peak resident memory includes verification. Raw records
capture individual visits and any delegation to Astropy.

The [analysis](analysis.py) computes the brightness contrast twice,
using direct pair counts and centered ranks. It takes differences
as exact fractions before counting gains or losses. The
[tests](../../../tests/test_eclipse_forecasts.py) cover tied magnitudes,
points exactly on an eclipse edge, incomplete coverage and timing
controls. The [verifier](verify.py) also supports an independent
Astropy replay of every period on the pinned software stack.
