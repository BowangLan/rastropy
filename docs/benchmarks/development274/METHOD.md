# A matched reader comparison for ZTF photometry

## Question and reference

Can a program that keeps the original Astropy table calls reach 100×
on masked survey light curves when the input is projected efficiently?
How much does changing the loader as well contribute?

Use the same [DR24 observations, cut and output](../development273/METHOD.md)
as the earlier survey experiment. The [IRSA tutorial](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
describes the nested HATS data. Astropy documents [table grouping](https://docs.astropy.org/en/stable/table/operations.html)
and [missing values](https://docs.astropy.org/en/stable/table/masking.html).
The [ZTF classification paper](https://arxiv.org/abs/2102.11304)
motivates multiple light curve features. Our eligibility and variability
thresholds are experimental choices. This is one composed survey task on
one sky pixel, outside the [ten-project comparison](../../workflow-mix.md).

The [new driver](../../../benchmarks/quality_catalog.py) and
[original pipeline](../../../benchmarks/masked_visits.py) process
4,096, 24,576 and 131,072 complete input records. These overlapping
prefixes have published expected counts and hashes from stock Astropy.
An object needs 20 valid visits. Keep all slots of eligible objects,
including the hidden data behind quality masks. Require exactly the
earlier keys, masks, data, cut, metadata, representation and intermediate
digests at each size. No binding drift, warnings or output mismatches
are acceptable. Check the pinned file hash before and after the series.

## Four arms

* **A, stock**, and **B, control**, each use a fresh process with no
  Rastropy import. Read the six required fields with PyArrow in a single
  pass over the requested records. Access the contiguous primitive
  buffers directly. Check offsets and lengths, compute quality with
  NumPy and build an Astropy Table containing the masked magnitudes.
* **C, scoped**, uses exactly this same loader and downstream calls
  inside `accelerate_tables(aggregate=True)`. Require one Rust grouping
  and the three expected Rust aggregates. **A/C is the primary comparison.**
* **D, reader**, opens the same scope and explicitly calls
  `read_lightcurves(..., masked=True).to_table(...)` with matching
  settings. Require the additional Rust reader dispatch. A/D measures
  an adapted program. C/D compares the two accelerated programs.

All arms use the same public grouping, three aggregate calls and selection.
The projected loader is a benchmark implementation for this pinned
null-free file. It avoids the earlier generic reader's extra decoding
pass, unused fields, expansion of unrelated IDs and optional pandas
initialization. The control is therefore stronger on preparation.
Do not divide the earlier stock times by these new timings.

## Procedure and decision

A pilot checked correctness and the dispatch routes before scoring.
Use a warm local file, fresh processes pinned to the same Linux logical
CPU and one thread for the numerical libraries. Each tier starts with
one unscored run per arm. Keep 12 measured rounds of four arms in three
blocks. Each block randomly relabels a four-treatment balanced Latin
square and shuffles its rows with seed 2742026 plus prefix length.
Each arm occurs once per position and each ordered neighboring pair
once within each block, excluding joins between rounds. Retain all
observations. No time-based removal, retries or early stopping for speed.

The primary clock starts before entering the scope and ends after
selection and scope exit. It includes lazy imports, dispatch recording
and five consecutive intervals. They cover scope entry, read through
table creation, grouping, three callbacks, and selection through scope
exit. Exclude interpreter launch, initial module imports, file download,
hashing and result audits. Use `-B` to prevent workers from writing
bytecode. This can penalize modules imported lazily from a wheel that
lacks cached bytecode. Record process CPU time over the primary clock
and Linux process peak RSS through scope exit. RSS includes imports.

For each size take ratios of median elapsed nanoseconds. Bootstrap all
arms with the **same** 12 paired round indices in each of 10,000 draws,
using `np.random.default_rng(2742026)` with a 10,000 by 12 matrix.
Use the 2.5th and 97.5th percentiles. Apply the earlier decision rule
to complete elapsed times. If the A/B interval extends outside
[0.95, 1.05], mark all ratios for that size inconclusive. Otherwise a
gain requires a ratio over 1.05 and a lower bound above 1. A 100× gain
requires a lower bound of at least 100. Stage times, CPU and RSS are
diagnostics. They cannot promote a complete task. These intervals
assume exchangeable rounds on one shared host and have no correction
for multiple comparisons.

## Replay

From a full checkout on Linux, choose a CPU from the allowed set and
a new output directory. Python assertions must remain enabled. For a
shorter run append `--tiers medium`. The full series may take hours.

```sh
uv sync --locked --python 3.12 --extra benchmark-data
d=$(mktemp -d)
url=$(.venv/bin/python -c 'from benchmarks.ztf import PINNED_REFERENCE as p;print(p["url"])')
curl -fLsS "$url" -o "$d/tile.parquet"
uv run --no-sync --locked maturin build --release --locked \
    --interpreter "$PWD/.venv/bin/python" --out "$d/wheels"
uv pip install --no-deps --target "$d/install" "$d"/wheels/*.whl
cpu=$(.venv/bin/python -c 'import os;print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" uv run --locked --no-sync python -B -m benchmarks.quality_catalog \
    run "$d/tile.parquet" "$d/install" "$d/jobs"
```
