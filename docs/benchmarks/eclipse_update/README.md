# Can a local fit still predict an eclipse several years later?

Adding four years of ZTF observations made the predicted windows
better at selecting faint observations on **22 of 33 stars**. Nine
scores fell and two were unchanged. The average increase was **0.285**
on a scale from −1 to +1. The full search and both local fits each
matched **5 of 15** published periods. The identities changed.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="The same 66 fits took 67.916 CPU seconds in Astropy and 5.774 in Rastropy. The repeat check failed. Contrast increased on 22 stars and decreased on nine.">
</picture>

All 36 visits agreed on the 66 periodograms and the output CSV.
The median times above include reading both photometry files and
writing the two fits per source. We **withhold a speedup** because
the Rust repeat interval reached 1.056. The limit was 1.050.

[See all results and timing controls](REPORT.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_update/compare.html)
· [Forecasts](predictions.csv) · [Visit times](visits.csv)

Save the HTML file and open it locally. Select a star, zoom to the
predicted eclipse and point at a detection. Its outline follows
the same exposure across all three plots. The arrow keys also move
between detections.

## Why did no forecast pass the phase test?

<picture>
  <source media="(max-width: 640px)" srcset="limits-mobile.svg">
  <img src="limits.svg" alt="Of 99 predictions, 13 had too few points. For 83 more, the dates and eclipse phase made a pass impossible. Three could have passed and none did.">
</picture>

For **J1637+4917**, the updated window included nine later observations.
They were fainter in 4,043 of 4,140 pair comparisons. Yet even a
perfect dip would have a rotation fraction of at least **0.002644**.
Too many shifts of the window select exactly the same observations.
The threshold is about **0.000505**.

This [additional diagnostic](../PHASE.md) came after the zero passes.
Only the original forecast for J1901+5309 and the two local forecasts
for J0609+3652 could meet the threshold for any magnitudes. All three
also missed on the observed data. Using zero passes as an estimate of
the number of actual eclipses would be misleading.

## What did we fit?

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

## Verify the published files

The default check covers the recorded inputs, visits, decisions,
scientific analysis and all generated files. Use `--git` with both
the measured and wheel-source commits available. Add `--full` to
recompute every period with stock Astropy on the study platform.
That computation can take several minutes.

```sh
uv run --locked --no-sync python -m docs.benchmarks.eclipse_update.charts --check
uv run --locked --no-sync python -m docs.benchmarks.eclipse_update.verify --git --full
```
