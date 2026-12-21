# Plan a ZTF eclipse search before spending CPU time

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
