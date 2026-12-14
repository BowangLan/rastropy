# Reproduce the ZTF DR24 index study

The [IRSA tutorial](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
identifies a public HATS catalog with an object ID index. We use its actual
Parquet values to model two Astropy tasks. Selecting random targets and
preparing the local Astropy index are study choices. The experiment does
not time the IRSA service, the HATS implementation or a population of users.
[Gammapy](PROOF.md#downstream-check) is a separate downstream correctness
check. These measurements have no weight in the ten-project target.

## Before measuring

Use the locked CPython 3.12 environment on Linux, a release build and
one available logical CPU. Allow about 1.6 GiB for data and several GiB
of free memory. Run from the checkout root with a fresh output path.
The download command is the only step that accesses survey data online.

```sh
uv sync --python 3.12 --locked --extra parquet
uv run --locked --no-sync python -m benchmarks.index_lookup download --tiers medium large super
uv run --locked --no-sync python -m benchmarks.index_lookup run --tiers medium large super --output benchmark-results/lookup.jsonl
uv run --locked --no-sync python -m benchmarks.index_lookup audit --tiers medium large super --output benchmark-results/lookup.jsonl
```

Use `--cpu 1` on the run command to pin CPU 1 when it is available.
The default is the first CPU in the current affinity mask. Omit the tiers
for a shorter smoke check on the first file. Restrict to one case with
`--cases catalog` or `--cases visits` on all three commands. Each run creates
a journal exclusively. Preserve a failed journal and use a new path for a
subsequent run. The audit needs Python, NumPy and the original runner files.
It requires no input data or compiled extension.

## Work and inputs

| Task | Tier | Input objects | Index rows | Requested IDs | Returned rows |
|---|---|---:|---:|---:|---:|
| Catalog | Medium | 65,536 | 65,536 | 4,096 | 4,096 |
| Catalog | Large | 899,259 | 899,259 | 65,536 | 65,536 |
| Catalog | Super | 4,339,839 | 4,339,839 | 262,144 | 262,144 |
| Visits | Medium | 8,192 | 144,957 | 4,096 | 77,036 |
| Visits | Large | 98,304 | 1,803,118 | 16,384 | 303,542 |
| Visits | Super | 899,259 | 18,700,759 | 65,536 | 1,364,819 |

Use prefixes of the [Npix 558 shard](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet).
The largest catalog appends 385, 386, 557 and 605 in that order.
[The runner](../../../benchmarks/index_lookup.py) pins all five file hashes
and row counts. Each worker verifies the full input before use, checks
file identity after use and projects IDs in a separate read. It takes the
first requested positions in a NumPy permutation with seed 258. The request
list is unique, shuffled and all-hit. Neither target list generation nor
hashing is timed. The input cache is warm. File reads inside the timer
include a fresh Parquet reader and decompression.

* **Catalog** reads object ID, filter ID, right ascension, declination and
  epoch count. Every requested ID has one match.
* **Visits** reads the object IDs and epoch counts, checks the two list
  lengths for every object and flattens all original HMJD and magnitude
  values. Repeating the stored ID for each visit creates an ordinary
  one-to-many table. There is no filtering, imputation or quality cut.

Both tasks create the original Astropy Table, add its `objectid` index,
obtain a list with `rows = t.loc_indices[q]` and materialize `t[rows]`.
The primary elapsed time includes entry and exit of the scope, reading,
conversion, index construction, lookup and gathering the indexed result.
The selection time includes lookup and gathering. Lookup measures just
the public `loc_indices` call on the new resident index. The three times
overlap. They must not be added or counted as independent workflows.

## Controls and decisions

Each cell starts with a fresh stock A and candidate C correctness pair.
Only C in this pair records dispatch, which must be exactly one Rust
lookup. Then run six rounds in orders ABC, BCA, CAB, CBA, ACB and BAC.
Every letter is a new process. A and B both run original Astropy without
importing Rastropy. C uses `accelerate_index_lookup` on the original class.
Each process has single-thread settings, a single CPU, an untimed 256-object
warmup and one measured call. Python warnings in the operation fail the run.
There are no automatic retries or exclusions. Wall time is primary. Process
CPU time covers file through selection and is retained for diagnosis. Peak
RSS covers the whole worker including validation.

Each worker also computes the complete position list via vectorized NumPy
`searchsorted` on the already built index after the primary timer. This
all-hit implementation has no general fallback semantics. Its separately
timed result is an algorithm comparison on warm data, never a stock control
or a target vote. For every role we check agreement with NumPy, label scalar
types, request order, multiplicities, nonaliasing, gathered bytes and return
types. Every ID, label, source and result column, sorted key and index label
is hashed. The state hash includes dtype, shape, strides and flags. The audit
requires matching digests across both gates and all timed roles, a single
runtime, the same native and Python package hashes for C, the exact schedule
and source identity. The [audit tests](../../../tests/test_index_lookup_benchmark.py)
inject divergent outputs, controls, dispatch, timing, provenance and schedule
errors. Hash equality is empirical evidence under collision resistance.

Report the ratio of stock A to C medians and stock A to B medians. Resample
whole paired rounds and compute the 2.5th and 97.5th percentiles over all
46,656 ordered resamples of six rounds. A stage qualifies only if the full
stock control interval is in [0.95, 1.05] and the lower speedup endpoint
is at least 100. Only the six file-to-table comparisons are primary. Six
rounds leave substantial uncertainty. The intervals describe this host and
workload, without correcting for multiple comparisons or shared-host drift.
No extrapolation is made to cold storage, online queries, missing IDs,
concurrent mutation, other architectures or unobserved packages.
