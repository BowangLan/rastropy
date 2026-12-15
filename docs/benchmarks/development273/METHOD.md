# Measuring variability with quality masks

## Scope

Use the [IRSA DR24 tutorial](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
for the structure of the per-object light curves and their quality flags.
The [ZTF classification paper](https://arxiv.org/abs/2102.11304) motivates
computing several features on the same time series. The
[Astropy table guide](https://docs.astropy.org/en/stable/table/operations.html)
shows grouped statistics. We combine these ideas into a specific analysis.
It is a benchmark, with no claim to reproduce a published classifier or
to identify astrophysical variables. The choice of thresholds, prefixes
and filters belongs to this experiment. No extra project weight follows
from these three cuts of one sky region.

Use the [pinned public tile](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
in sky pixel 558. Check all 247,489,315 bytes with SHA-256 before and
after the series. Read 4,096, 24,576 and 131,072 complete object records
from the first row group. The prefixes overlap. Preserve file order and
each object's original observations. Mark visits with nonfinite time,
magnitude or uncertainty, nonpositive uncertainty or nonzero `catflags`
as missing. Keep every visit of objects with at least 20 valid visits.
The [reader](../../../benchmarks/ztf.py) checks the nested layout and
exposes a validity vector. Do not replace hidden values or drop bad rows
inside eligible groups.

## Calculation

The [driver](../../../benchmarks/masked_visits.py) builds an original
Astropy Table with a float32 MaskedColumn in magnitudes. Group it by ZTF
object ID, preserving band-specific objects. Use three default callbacks
on the table. Keep population standard deviation, the
[MAD-based estimate](https://docs.astropy.org/en/stable/api/astropy.stats.mad_std.html)
and all three [sigma-clipped outputs](https://docs.astropy.org/en/stable/api/astropy.stats.sigma_clipped_stats.html).
Select groups where the clipped and robust scatter both reach 0.10 mag
and the raw scatter is at most twice the clipped value. Materialize all
five statistics for those objects.

A and B use stock Astropy without importing Rastropy. C uses the same
program under `accelerate_tables(aggregate=True)` with a release wheel.
Verify the three Rust callbacks, scope exit and descriptor restoration,
input and grouped table digests, group keys and boundaries, intermediate
results, cut, selected sources, masks, underlying bytes, classes, array
layouts, units, fill values, metadata and warnings. Stop on any discrepancy.
Each tier starts with one unscored run of each arm. A medium pilot
preceded this specification to check the code and timing boundaries.

## Timing and decision

Each job gets a fresh interpreter, the same logical CPU and one thread
for the numerical libraries. Use Linux, CPython 3.12, the locked
benchmark environment and a warm local file. Preserve all nine measured
rounds per tier. In each successive block of three rounds, randomize the
order and rotate the arms so each occupies each slot once. The seed
is 20261223 plus the prefix length.

The primary interval starts before entering the scope and ends after
leaving it. Include local Parquet reading and decoding, filtering, table
construction, grouping, all callbacks and final selection. Include lazy
imports and dispatch recording during those calls. Exclude interpreter
launch, initial imports, remote download, driver checks and result
hashing. Record process CPU time and peak worker RSS through selection.
Use elapsed time for decisions. The two other clocks overlap the first.

* Catalog processing starts after building the masked Table and includes
  grouping, all three statistics, the final selection and scope exit.
* Callback timing covers the three public group aggregations only.

For each clock use the ratio of the A median to each other median.
Resample the nine **paired rounds** together 10,000 times with
`numpy.random.default_rng(20261223)`, then take the 2.5 and 97.5
percentiles. Call a comparison inconclusive if the A/B interval leaves
[0.95, 1.05]. Otherwise require an A/C ratio over 1.05 with lower bound
above one for a gain, and a lower bound of at least 100 for 100×.
These descriptive intervals assume exchangeable rounds on one host.
No multiple-testing correction is applied. An inner clock cannot qualify
the entire task. This survey is outside the frozen
[ten-project denominator](../../workflow-mix.md).

## Reproduction

Run from a clean full checkout with uv and a Rust toolchain. Replace
the tile variable with an existing file to skip downloading it. Choose
a CPU in the process affinity set. Use a new output directory. To test a
single tier append `--tiers medium` to the driver invocation. The full
comparison can take an hour or longer. Leave Python assertions enabled.

```sh
uv sync --locked --extra benchmark-data --python 3.12
d=$(mktemp -d)
tile="$d/ztf.parquet"
url=$(.venv/bin/python -c 'from benchmarks.ztf import PINNED_REFERENCE as p;print(p["url"])')
curl -fLsS "$url" -o "$tile"
uv run --no-sync --locked maturin build --release --locked \
    --interpreter "$PWD/.venv/bin/python" --out "$d/wheels"
uv pip install --no-deps --target "$d/install" "$d"/wheels/*.whl
cpu=$(.venv/bin/python -c 'import os;print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" uv run --no-sync --locked python -m benchmarks.masked_visits run \
    "$tile" "$d/install" "$d/jobs"
```
