# How long does a full ZTF eclipse search take?

**Astropy took 407.47 CPU minutes. Rastropy took 31.38.** On the
same 64 Gaia candidates, both searched 790,775,640 periods in ZTF
observations. The CSV rows, winning exposures and all defined
periodogram fields matched. Rastropy saved **376.09 CPU minutes**.

<picture>
  <source media="(max-width: 640px)" srcset="budget-mobile.svg">
  <img src="budget.svg" alt="The full 64-star search ran 12.99× faster. With initial cuts both implementations searched seven stars, taking 41.39 CPU minutes in Astropy and 3.11 in Rastropy, a 13.31× speedup.">
</picture>

Both comparisons include reading the photometry, constructing both
grids, selecting the peaks, applying cuts and writing the results.
Each total sums eight batches with one CPU per process. We exclude
imports, downloads and explicit verification. Peak process memory
including checks reached 1,090 MiB for Astropy and 1,093 MiB for
Rastropy on the primary full searches.

| Search with the same inputs | Astropy | Rastropy | Speedup | 95% interval |
|---|---:|---:|---:|---:|
| [Screened 7](observed-screen.csv) | 41.39 min | 3.11 min | 13.31× | 12.55–14.08× |
| [All 64](observed-all.csv) | 407.47 min | 31.38 min | 12.99× | 12.21–13.53× |

**Can the seven-star budget cover all 64?** The full Rust search
finished 10.01 minutes under that Astropy budget, with 9.95 minutes
left on the repeat. The 95% interval spans 7.72 minutes **over**
to 24.55 minutes **under** when we resample whole batches. Seven
batches contain one selected star and one contains none. The result
depends on which stars pass the cuts and how long their searches take.

**Would we follow up the same sources?** Both programs flagged no
sources after initial screening. Searching all stars produced one
lead with a 30.00081-minute period. Its skewness was negative, so
screening had removed it. Of 2,975 later measurements, 1,129 were in
the predicted window. Moving the window to a random phase matched or
exceeded the dimming score 33.98% of the time. It failed the original
[phase test](../eclipse_selection/METHOD.md#fixed-phase-in-later-observations).
That check ran separately. A lead alone cannot establish a detection.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_budget/compare.html)
and open it locally to inspect the lead, see why a star was rejected,
switch clocks or compare repeats. [Full measurements](REPORT.md) ·
[All 64 visits](visits.csv) · [Injected signals](../eclipse_selection/README.md).

## Run the search

The [example](../../../examples/ztf_eclipses.py) reads photometry and
writes one CSV row per star. The default searches every input star.
Use `--screen` to search only those passing the initial variability cuts.
Both approaches use the same Astropy model, periods, durations and
post-search rules. Add `--rust` to enable the Rastropy scope.

[Comparison plan](METHOD.md) · [How the sample was chosen](../eclipse_selection/METHOD.md) ·
[Independent checks](../../../tests/test_eclipse_budget.py)

## Count the periods first

After [installation](../../../README.md#install-with-uv), run these
commands from the repository root. The planning option computes the
size of both grids without allocating either.

```sh
input=docs/benchmarks/eclipse_selection/epochs.csv.xz
out=$(mktemp -d)
uv run --locked --no-sync python -m examples.ztf_eclipses "$input" "$out/screen.csv" --plan --screen
uv run --locked --no-sync python -m examples.ztf_eclipses "$input" "$out/all.csv" --plan
```

| Initial cuts | Selected | Trial periods |
|---|---:|---:|
| Three variability cuts | 7 of 64 | 81,684,671 |
| Keep all eligible stars | 64 of 64 | 790,775,640 |

The counts describe the inputs. A speed comparison also needs the
[paired measurements](METHOD.md). The scientific follow-up is
[how many eclipses the initial cuts miss](../eclipse_selection/ANALYSIS.md).

## Compare one star with both solvers

This source alone has 13,296,491 periods and can take minutes on one
CPU. Keep IDs as text to avoid losing precision in a spreadsheet.
Remove `--source` for a full run or repeat it for several stars.

```sh
id=3728139021470903552
uv run --locked --no-sync python -m examples.ztf_eclipses "$input" "$out/original.csv" --source "$id"
uv run --locked --no-sync python -m examples.ztf_eclipses "$input" "$out/rust.csv" --source "$id" --rust
cmp "$out/original.csv" "$out/rust.csv"
```

For this example both implementations wrote the same bytes on the
tested Linux system. The strongest period was 0.0100401593 days and
144 of 168 exposures fell in the fitted window. Both rejected it.
The fitted duration of 0.0079 days exceeds half the period. This
illustrates why matching Astropy and finding a plausible eclipse
are separate checks.

## Use another light curve

Provide CSV or XZ-compressed CSV with these fields. Apply your own
quality cuts and time window first. The code assumes each `Source`
identifies a single object and every row is a detection. It cannot
tell if a positional match is ambiguous.

| Column | Meaning |
|---|---|
| `Source` | Decimal source ID, treated as text |
| `expid` | Integer exposure ID, unique within that source |
| `hjd` | Mid-exposure heliocentric Julian date in days, strictly increasing within source |
| `mag`, `magerr` | Finite magnitude and positive magnitude error |
| `filtercode` | ZTF `zg`, `zr` or `zi` |

Each source needs at least 100 measurements, r-band data and
nonconstant magnitudes after alignment. Within a star the code
shifts each band to the r-band median, subtracts the first HJD
from the times, and searches negated magnitudes with equal weights.
Measurements with large reported errors can still influence the
fit. The error column enters the first variability cut.

`skipped` means a source failed the requested initial screen.
`rejected` means the strongest peak failed a post-search test.
`lead` means it passed. None establishes a binary. Compare the
[exact cuts and tie rule](../eclipse_selection/METHOD.md#search-and-primary-outcome).
For a searched source, `origin_hjd + center_days` is a fitted
mid-eclipse time in HJD. `days` is the period. The exposure IDs
in the winning window are space-separated. `maxima` counts all
equal best scores and `no_fit` counts invalid periods across both
bands. A band with such a trial [uses Astropy](../../transit-search.md#trials-without-a-valid-fit)
inside the scope. The script refuses to replace an existing output.

The [data credits](../eclipse_selection/METHOD.md#data-credit) apply
to the archived Gaia and ZTF measurements.

## Comparing costs fairly

The [analysis](analysis.py) resamples whole batches with all methods
together. A speedup compares the same targets under the same cuts.
For the question of whether all 64 fit the CPU budget of seven, the
quantity of interest is the signed time left after the larger search.
The [tests](../../../tests/test_eclipse_costs.py) include a repeat
failure, a budget that just breaks even and individual changes to
periodogram fields. See the [full design](METHOD.md).

From a synced source checkout, verify every [measurement](REPORT.md#which-jobs-ran)
against the original ZTF inputs and the earlier searches. Use a
full Git checkout for `--git`. Omit that option in a shallow checkout.

```sh
uv run --locked --no-sync python -m docs.benchmarks.eclipse_budget.charts --check --git
uv run --locked --no-sync pytest -q tests/test_eclipse_budget_results.py
```
