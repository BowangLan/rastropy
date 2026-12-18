# What the map-copy checks establish

## Observable contract

Use Python 3.12.16 with the [locked consumer](../development292/consumer/uv.lock),
the release extension and unmodified copy, NumPy, Astropy, regions and
Gammapy protocols. The caller has exclusive access to the inputs on the
main thread. A copy must preserve concrete classes, scalar values, units,
array contents and layout as returned by the reference, coordinate caches,
field order and repeated references. Mutating copied pixels, metadata,
sky region, energy axis or projection must leave the source unchanged.
The scope restores its own patches on exit, including exceptional exits.

The fast path covers ordinary zero-argument copies of an exact
`RegionNDMap` with the observed five-field `RegionGeom`, a circular sky
region, numeric axes and a standard WCS. It requires the reviewed
module hashes and copy protocols in [the scope](../../../src/rastropy/_gammapy_maps.py).
The array extension accepts native NumPy float32 and float64 descriptors,
rank zero or one and at most 8,192 elements per node. The only extra
attribute on a plain Quantity must be its unit. Region angles have their
own scalar checks. Extra geometry caches, custom reducers, cycles in the
planned graph, unrecognized array types and constructor overrides can
cause delegation. A valid unpickled array with a different dtype identity
can also delegate. The original constructor handles shape errors.

## Conditional argument

1. [Rust](../../../rust/src/region_copy.rs) traverses region, axes and bin
   size in source field order, with one identity table. It rejects a back
   edge, unsupported type, depth above 128, more than 8,192 mutable nodes
   or a container outside the reviewed limits before executing a copy.
2. For an admitted acyclic graph, induction on postorder gives one result
   per mutable source identity. Leaf values follow the immutable or array
   rule. Each parent receives the results already assigned to its children.
   Repeated references therefore select the same destination, while
   distinct mutable nodes receive fresh destinations. This proves the
   alias property of the plan assuming the leaf operations and object
   construction satisfy their stated contracts.
3. NumPy owns the numeric copies. Rank at most one makes C and K order
   agree for these numeric dtypes. The Quantity copy operation is the
   one called by its standard deepcopy hook. Rust reads no array elements.
   Source nodes stay alive through their owning geometry.
4. Python finishes `deepcopy(geometry, memo)` with the completed prefix,
   including WCS and the remaining fields. The outer geometry cannot be
   a child of the planned prefix. Gammapy receives this one completed
   argument and still copies data, metadata and unit with separate memos.
   A copy operation that has started is never retried by the wrapper.

The argument excludes custom callbacks that inspect the private memo,
mutation during a copy, tracing, finalizers, memory exhaustion and stack
exhaustion. The internal order of memo entries, the private keepalive list
and timing of class-level slot cache initialization can differ. Tests
cannot prove general fidelity of every C extension field, arbitrary
user-defined state or other dependency versions.

## Empirical evidence

* [Map tests](../../../tests/test_gammapy_maps.py) and
  [region tests](../../../tests/test_gammapy_regions.py) passed 71 cases.
  They compare concrete outputs, aliasing, nested mutations, read-only
  and unaligned views, zero and negative strides, the element limit,
  invalid shapes, callbacks, thread isolation and restoration. One test
  enumerates all 52 partitions of five reference slots across the
  region, axis and WCS. It checks the full identity relation before
  mutation and every affected value afterward. This exhausts only
  those five slots with the fixed numeric fixtures.
* A separate [instrumented replay](audit.py) called Python deepcopy with
  the backend disabled on the same live geometry for every accelerated
  copy. The [record](audit.json) covers 3,395 copies, 645,644 graph nodes,
  219,672 seeded memo entries and 21,033 arrays. The observer checks the
  reference and candidate with a two-way correspondence, array bytes,
  shapes, flags, strides, WCS header and three projection probes. It
  observed one distinct projection digest. These checks exclude the
  tutorial's out-of-band checkpoint observers. Solver trial counts
  can differ between environments. Each hosted tutorial with maps
  enabled copied 3,399 geometries, four more than the local replay. The local replay is independent of the hosted
  trials. We compare dispatch counts within a host and do not require
  the local replay and a different CPU to make identical trial counts.
* [Gammapy's region suite](upstream.py) passed all 56 tests in both modes
  with the same setup, call and teardown outcomes. Both runs emitted one
  log-scale plotting warning. The scoped run made 30 Rust WCS component
  copies and zero accelerated map copies. This is a compatibility check.
  The local tests and instrumented tutorial exercise the map path.
* [The timed observer](worker.py) checks selected state at 19 checkpoints,
  including aliases, warnings, two fit statistics, plots and normalized
  outputs. It inspects the last four maps of each standalone batch. The
  [verifier](verify.py) also mutates saved records to test rejection.
  Standalone timings repeat the four input maps, so they give no evidence
  for scaling to larger sky images or additional independent observations.

## Replay from the checkout

Build the release extension and use the checksum-verified data directory
from [the protocol](METHOD.md). Set GAMMAPY_DATA to that absolute path.
Run the audit in an empty working directory.

```sh
root=$PWD
study=docs/benchmarks/development344
consumer=docs/benchmarks/development292/consumer
uv sync --locked --python 3.12.16
uv run --locked maturin develop --release --locked --skip-install
uv sync --locked --project "$consumer" --python 3.12.16
export PYTHONPATH="$root/src:$root" PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv run --no-sync --locked --project "$consumer" python -B -m pytest -q tests/test_gammapy_maps.py tests/test_gammapy_regions.py
out=$(mktemp -d)
(cd "$out" && "$root/$consumer/.venv/bin/python" -sB "$root/$study/audit.py")
for mode in stock scoped; do
  uv run --no-sync --locked --project "$consumer" --with pytest-astropy-header==0.2.2 python -B "$study/upstream.py" "$mode" "$out/$mode.json"
done
cmp "$out/stock.json" "$out/scoped.json"
uv run --no-sync --locked python -B "$study/verify.py" --git
uv run --no-sync --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --no-sync --locked python -B "$study/charts.py" --check
```

The Git check requires the measured commit in local history. A locally
rebuilt binary can have a different digest. The archived hashes identify
the actual binaries used for each run.
