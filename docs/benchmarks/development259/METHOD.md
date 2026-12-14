# Index construction and ordered selections on ZTF DR24

Use Linux with `taskset`, a Rust toolchain, uv, CPython 3.12 and several
GiB of free RAM. The survey files need about 1.6 GiB of disk space.
Run from the checkout root. `download` is the only command here that
fetches survey data over the network.

```sh
uv sync --locked --python 3.12 --extra parquet
uv run --locked --no-sync python -m benchmarks.index_order download --tiers medium large super
uv run --locked --no-sync python -m benchmarks.index_order run --tiers medium large super --output benchmark-results/ordered.jsonl
uv run --locked --no-sync python -m benchmarks.index_order audit --tiers medium large super --output benchmark-results/ordered.jsonl
```

The default is medium. Use `--cases catalog` or `--cases visits` on all
three commands to restrict the study. Use `--cpu 1` on the run command
when CPU 1 is available. The default is the first allowed logical CPU.
The coordinator creates its journal exclusively and syncs each record to
disk. It stops on disagreement. There is no automatic retry or trimming.
The audit only needs Python, NumPy, the runner sources and the journal.

## Two ordered products

The [IRSA tutorial](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
describes the source catalog. We use the same [input files, row prefixes,
counts and request generation](../development258/METHOD.md#work-and-inputs)
as the earlier lookup study. We added stable ordering and materialization
of a second indexed table. The scenarios are designed examples on observed
data. They do not supply weights for the [public-code survey](../development229/SURVEY.md).

| Task | Tier | Index rows | Requested IDs | Returned rows | Final order |
|---|---|---:|---:|---:|---|
| Catalog | Medium | 65,536 | 4,096 | 4,096 | Right ascension |
| Catalog | Large | 899,259 | 65,536 | 65,536 | Right ascension |
| Catalog | Super | 4,339,839 | 262,144 | 262,144 | Right ascension |
| Visits | Medium | 144,957 | 4,096 | 77,036 | Observation time |
| Visits | Large | 1,803,118 | 16,384 | 303,542 | Observation time |
| Visits | Super | 18,700,759 | 65,536 | 1,364,819 | Observation time |

Each worker independently verifies full file hashes and checks identity
before and after the run. The file cache is warm. A separate ID projection
provides an all-hit target list from a fixed permutation with seed 258.
Input validation, imports, request construction and a warmup on up to
8,192 rows of the medium input are outside the timer. The timer includes
a fresh Parquet reader and decompression, projecting observed fields,
flattening visit times and magnitudes where applicable, constructing a
Table, building the index, collecting every matching position, gathering
an indexed result, computing its stable permutation and materializing the
ordered indexed table. Every role uses original Astropy classes and the
same public operations.

```python
table.add_index("objectid")
rows = table.loc_indices[requested]
selected = table[rows]
order = selected.argsort("objra" if case == "catalog" else "hmjd", kind="stable")
ordered = selected[order]
```

The primary endpoint `file_to_ordered` includes scope entry and exit.
The `read` interval includes context entry and Table construction.
`build` times `add_index`. `selection` is the sum of `lookup` and
`gather`. `file_to_selected` includes everything through the first indexed
output. `order` and `materialize` cover the two final lines. Overlapping
intervals must not be summed or counted as independent tasks.
Process CPU time is recorded for the primary interval. Peak RSS includes
startup, warmup and verification as well as the operation.

## Four roles

* **A and B** are independent stock processes with no Rastropy import.
* **L** enables only `accelerate_index_lookup` on the measured wheel.
  It controls for the existing integer lookup on the same build.
* **C** enables both `accelerate_index_lookup` and `accelerate_column_sort`.

Each task and tier starts with fresh A, L and C correctness workers.
L must record exactly one native lookup. C must also record three native
permutations. For visits two are compressed runs of object IDs and the
third orders observation times. For catalog data all three use dense
radix ordering. Timed processes disable dispatch logging. All roles must
match the gate on the full output checks. The two candidate roles must
use identical binary and Python file hashes.

Then run eight rounds with one new process per role per round. The
[runner](../../../benchmarks/index_order.py) uses ABCL, BLAC, LCBA, CALB,
BACL, ALBC, LCAB and CBLA. Each role appears twice at each position and
each ordered pair appears twice consecutively within rounds. Workers
are pinned to one logical CPU, with single-thread library settings.
Warnings during the timed work or warmup are errors.

The runner checks position scalar types, all input, selected and ordered
column bytes, index keys and row labels, result layouts, ownership,
metadata, stable tie order, request order and cardinalities. It compares
the permutation to NumPy's stable argsort on the underlying array, and
positions to a vectorized NumPy search. The [auditor tests](../../../tests/test_index_order_benchmark.py)
include corrupt output, schedule, source, timing and resource records.

## Reading the numbers

Report ratios of median wall times. A/C is the improvement relative to
stock. L/C isolates the incremental change from enabling stable sorting.
A/B is a measure of stock variation. Resample whole paired rounds, keeping
the roles together. There are 8⁸ ordered resamples. The implementation
evaluates the 6,435 distinct multisets with their exact multinomial
multiplicities, then takes linearly interpolated 2.5th and 97.5th
percentiles of the expanded distribution. A unit test compares the
compressed calculation with full enumeration for two through six rounds.

A stage qualifies only if the entire A/B interval is inside [0.95, 1.05]
and the lower A/C endpoint is at least 100. Only the six complete workloads
are primary. An L/C interval spanning 1 leaves the incremental direction
uncertain. The intervals describe eight measurements per role and have no
correction for simultaneous comparisons, hardware differences or drift.
The file access is warm and local. Generalization to a cold or remote
archive, new survey, host, library build or workload mix remains open.

## Follow-up on the final gather

The first four completed cells showed a large cost in `selected[order]`
for visits. We kept the original study unchanged and added a separate
[paired comparison](../../../benchmarks/index_materialize.py). It is
exploratory and earns no additional workflow votes. The control uses C's
lookup and stable sort scopes. R also enters the existing
`accelerate_indexed_slicing` context. This activates the
[dense inverse mapping](../../downsampling.md) when copying a full
indexed permutation. A single pilot on medium visits informed this
choice and is excluded from the follow-up journal.

Use the exact input, environment, CPU and complete reference journal
from the first study. The script follows the CPU recorded in the
reference, including when it is not CPU 1. For a subset, use the same
cases and tiers on both runs.

```sh
uv run --locked --no-sync python -m benchmarks.index_materialize run --tiers medium large super --reference benchmark-results/ordered.jsonl --output benchmark-results/relabel.jsonl
uv run --locked --no-sync python -m benchmarks.index_materialize audit --tiers medium large super --reference benchmark-results/ordered.jsonl --output benchmark-results/relabel.jsonl
```

Every task and size starts with a C and R correctness pair. Then run
six fresh paired rounds in orders CR, RC, RC, CR, RC, CR. The two roles
warm the final gather as well as the lookup and sort. The timer includes
entry and exit for all enabled contexts. The slicing owner's built-in
counters stay active for R. Every R process must report one accepted
full Column permutation with the expected cardinality and successful
restoration. No fallback is accepted. All output hashes, input hashes,
package fingerprints, runtime, native binary and CPU must match the
original C correctness worker. The additional helper hashes must remain
constant.

The ratio C/R compares medians of these fresh pairs. Intervals cover
all 46,656 ordered paired resamples. The time before the final gather
includes scope entry, making it useful for checking drift or extra
setup cost. R has no contemporaneous stock control. Do not multiply
a ratio from the first study by a ratio from the follow-up to estimate
a speedup over Astropy.

When the gather is a permutation, each old position has exactly one
new position. A dense array storing those new positions implements the
same function as the dictionary used by Astropy. Traversing the old
sorted index labels in order and replacing each label with its inverse
therefore retains both key order and duplicate order. This argument
requires valid index storage and a genuine permutation. The existing
native guard checks those conditions and retains Astropy's key-data
slicing and attachment. Hash comparisons of outputs cannot establish
absolute equivalence for allocator behavior or unobserved callbacks.
