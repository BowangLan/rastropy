# Combining photometry with redshifts on Legacy Surveys DR9

[Paired times and intervals](REPORT.md) · [Study design and credits](METHOD.md) ·
[Supported inputs and parity](PROOF.md) · [Example script](../../../examples/legacy_photoz.py)

**If you need all 129 columns**, the original `hstack` took 1.552 s for
2,014,996 objects. Rastropy took 0.521 s. The full FITS job took 1.897 s
and 0.867 s respectively. **If you only need the selected objects and
16 output fields**, keep the 19 input columns needed for the checks and
output. That reduced the stock job to 532 ms. Applying the same Rust
scope to the smaller tables brought the time to 440 ms.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Full DR9 sweep pair. Rastropy hstack ran 2.99× as fast as Astropy for 129 columns and 2.05× for 19. The corresponding complete FITS jobs ran 2.19× and 1.22× as fast.">
</picture>

Compare the bars within each row. Shorter is faster. The speedups are
medians of paired ratios. The time labels show each version's median.
[Save the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development362/compare.html)
and open it locally to change the number of columns, see the stock repeat
or compare both column choices with unmodified Astropy.

## What changes in the code?

`astropy.table.hstack` adds columns in row order. Verify the IDs first.
Equal lengths alone cannot guarantee that rows refer to the same object.
For these files the [example's checks](../../../examples/legacy_photoz.py)
compare `RELEASE`, `BRICKID` and `OBJID` at each position. Use a keyed
join for unordered records.

```python
from astropy.table import hstack
from examples.legacy_photoz import read_catalog, prepare
import rastropy as rt

photo = read_catalog("sweep-180p045-190p050.fits")
redshift = read_catalog("sweep-180p045-190p050-pz.fits")
tables = prepare(photo, redshift, project=False)

# Original Astropy
original = hstack(tables, join_type="exact", table_names=["photo", "z"])

# Same public call using Rastropy
with rt.accelerate_hstack():
    fast = hstack(tables, join_type="exact", table_names=["photo", "z"])
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/operations.py)
normally takes a slice of each column and adds it to the output table.
[Rust](../../../rust/src/hstack.rs) determines which names need a suffix,
checks for conflicts and copies eligible fields in blocks of 64 rows.
The [Python wrapper](../../../src/rastropy/table/_horizontal.py) retains the
original classes and column attributes. Astropy handles argument checks
and table metadata, including warnings and failures. The scope delegates
unsupported layouts to the original function. There is also a
[direct import](../../table.md#stacking-tables).

## All 129 columns

The first chart measures the single call inside the file job. The second
includes scope setup and restoration, both FITS reads, checking the IDs,
the stack, filtering and writing the output. These clocks overlap.

<picture>
  <source media="(max-width: 640px)" srcset="wide-stack-mobile.svg">
  <img src="wide-stack.svg" alt="Stacking 129 columns on 16,384, 131,072 and 2,014,996 objects. Rastropy speedups over Astropy were 2.53×, 1.53× and 2.99×.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="wide-job-mobile.svg">
  <img src="wide-job.svg" alt="Complete FITS jobs with 129 columns on the same three sizes. Rastropy speedups over Astropy were 1.14×, 1.24× and 2.19×.">
</picture>

## Keep 19 columns before combining the tables

Set `project=True` in `prepare` above or add `--project` to both
[example commands](../../scripts.md#stacking-matched-fits-catalogs).
Both versions open both files. Each stack now copies 80 bytes per object
instead of 504. The selected rows still have 16 fields because the three
identifier columns appear twice.

<picture>
  <source media="(max-width: 640px)" srcset="projected-stack-mobile.svg">
  <img src="projected-stack.svg" alt="Stacking 19 columns on 16,384, 131,072 and 2,014,996 objects. Rastropy speedups over Astropy were 1.42×, 1.26× and 2.05×.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="projected-job-mobile.svg">
  <img src="projected-job.svg" alt="Complete FITS jobs with 19 columns. The 1.01× and 1.04× results were inconclusive by design. The full sweep ran 1.22× as fast.">
</picture>

Selecting columns early gave **3.55×** [3.52, 3.61] on the full job with
stock Astropy alone. This gain comes from changing the input tables.
With the same 19 columns on both sides of the comparison, Rastropy
gained **1.22×** [1.20, 1.24]. Its peak process memory for the full sweep
was 1,257 MiB, compared with 1,252 MiB for stock. Memory includes setup
and validation. The two smaller jobs saved less than 5% with the Rust
scope, below the threshold set in advance.

## What was checked?

Across 30, 24 and 18 rounds, all 432 timed jobs and 18 warmups matched
the stock observations for their input size and layout. Each scoped
warmup used the Rust implementation once. Dispatch recording was off
during timing. Both layouts produced byte-identical FITS files on each
input size. The full sweep saved 264,833 objects. All five unit warnings
from writing survey columns with the `nanomaggy` label matched.

An [independent reader](reference.py) obtains field digests, output
records and selected positions from the raw FITS bytes. See the
[reference records](reference.jsonl) and [record verifier](verify.py).
The measurements cover nested subsets of one sky area with warm files
and one CPU per host. The proofs cover specific arithmetic and storage
properties. The observed results do not establish general equivalence,
a typical speedup over all catalogs or another project in the
[ten-project comparison](../../workflow-timings.md).

The [first full-size worker](https://github.com/BowangLan/rastropy/actions/runs/50581841919/attempts/1)
could not connect to NERSC and produced no timings. The
[second attempt](https://github.com/BowangLan/rastropy/actions/runs/50581841919/attempts/2)
ran the failed size at the same commit. Both smaller records come from
the first attempt. All three used the same Rust binary digest.

## Reproduce the checks

See [the protocol](METHOD.md#reproduce-the-clocks) to download and
measure the original data. To rebuild the charts from the archived
records, use a checkout containing the [measured revision](https://github.com/BowangLan/rastropy/tree/be4bc8323899e2240e698fffe0a7a51108a1f3e2).
Omit `--git` in a shallow clone to skip historical source comparisons.

```sh
study=docs/benchmarks/development362
uv sync --locked --python 3.12
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python "$study/verify.py" --git
uv run --locked --no-sync python "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --locked --no-sync python -m pytest tests/test_hstack.py tests/test_hstack_charts.py tests/test_legacy_photoz.py
```
