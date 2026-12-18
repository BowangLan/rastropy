# What an independent region copy must preserve

## Entry and fallback

Use the [locked CPython 3.12 environment](../development292/consumer/uv.lock)
with Gammapy 2.2, regions 0.13 and Astropy 7.2.4. A release extension
provides the [copy implementation](../../../rust/src/region_copy.rs).
The [scope](../../../src/rastropy/_gammapy_regions.py) temporarily installs
an override of the inherited `RegionGeom._init_copy` on the main thread.
Use it with exclusive access and the standard Python copy registry,
unit system, class bindings, descriptors, constructors and reducers.
Do not mutate a graph or its classes during copying. Use a normal Python
recursion limit with sufficient stack and memory for both implementations.

Gammapy walks its constructor arguments in order and calls
`copy.deepcopy` separately for each missing value. Each call gets an
independent memo. The region is first. If the caller supplies it, even
by passing the original region, leave that argument intact. Otherwise
supply an independently cloned region and let the original method
handle the remaining arguments. The energy axis, pixel data, WCS,
metadata outside that region and resulting geometry still follow
Gammapy's code. The scope does not change Python's copy registry.

An unsupported environment, disabled backend, foreign thread, replaced
copy method, changed reducer or registered frame copier can bypass
acceleration. The scope restores only its own binding on exit. The
[tests](../../../tests/test_gammapy_regions.py) cover nested use, error
exits, calls through the reference backend and external replacement.

## Native domain

The root is an exact CircleSkyRegion or CompoundSkyRegion. Its members
can include plain SkyCoord, ICRS, Galactic and UnitSphericalRepresentation
objects, scalar angle arrays with ordinary units, the region metadata
dictionaries, lists, plain dictionaries, empty sets, defaultdict with
dict factory and supported atomic values. Compound operations use
the standard union, intersection and symmetric difference functions.
Immutable tuple leaves contain at most 16 atomic entries. Mutable
containers have at most 64 entries. The traversal allows at most
8,192 mutable objects and at most 128 edges from the root, counting
state dictionaries. These are graph limits, so a branching tree and a
linear chain with the same number of circles can hit different limits.

Validation uses object identity. Encountering a node currently being
visited rejects a cycle. Unsupported leaves or limits also return to
Gammapy before any native reconstruction. In particular, a custom object
can supply a failing copy hook. Only the stock path invokes that hook.
Angle copies still run Astropy's array finalizers. They keep the reference
unit and longitude wrap angle as Astropy does. The mutable angle array
must have independent storage.

## Conditional argument

For a finite admitted graph the Rust traversal numbers a mutable node
only after numbering all its mutable children. Reusing a completed node
returns its earlier number. At reconstruction step n every child index
is less than n. A fresh object at slot n keeps every earlier slot intact.
Assuming identity lookup, standard allocation and pure copy operations,
an induction on these slots gives the same contents and identity
relations as the reference traversal. Python memoizes parents before
children. Acyclicity excludes any reference to an unfinished parent,
so the difference in allocation order does not affect resolved edges.

[Z3](prove.py) checks extension of the identity map, preservation of
alias equivalence, validity of earlier child slots and repeated edge
selection under different numberings. It checks satisfiability of each
premise set before checking the negated conclusion. These are local
mathematical statements. They assume fresh allocations and a correct
postorder. They do not verify the Rust traversal, CPython, PyO3, array
finalization, actual class behavior or all exception paths.

The differential suite enumerates all 617 ordered two-child list graphs
of one to four allocated nodes in a region tag. Each edge selects the
immutable sentinel or a previously allocated node. Every node is also
reachable from the tag's outer list. Tests compare serialization and
the identity of every edge, plus distinctness from source lists.
Other cases include shared centers, equal independent circles, retained
metadata, changed arrays, ICRS and Galactic frames, unknown types,
custom reducers, cyclic graphs and depth fallback.

## Observation boundaries

The [untimed observer](audit.py) runs the original tutorial twice,
enabling only the region option on the second pass. CPython monitoring
records constructor arguments at entry and checks results at return.
For each omitted circle or compound region it compares protocol 5
serializations of the source, the returned region and both together
between runs. The combined stream checks references that pickle encodes
across source and result. For explicit overrides the observer checks
identity with the argument. It also compares warnings. No archive is
deserialized. The [summary](audit.json) retains digests and counts.

The [timed comparison](METHOD.md) covers the same checkpoints as the
[previous study](../development337/PROOF.md). Timed observations, the
audit and tests are empirical. They cannot establish every hidden cache,
allocation, object identity or warning on every supported input. Other
versions, monkeypatches before import, callbacks, side effects of
inspection, traceback frames, resource exhaustion, thread interference,
original FITS checksums and cross-platform equality remain unresolved.

## Recheck the region audit

Both runs agreed on all **1,281 copies**. These include 953 single
circles and 328 compound regions with 12, 36 or 41 circles. The
reference and candidate each kept the exact supplied object in all
39,818 calls with an explicit region. Each of those arguments was
the original region. The differential tests additionally supply a
different object. The two warning lists agreed.

Use the implementation at the [measured revision](https://github.com/BowangLan/rastropy/tree/ac9a58a940c556db3e96fbe32cff12f6eca15f32)
with this observer. Start at the repository root. The input helper
verifies the [public files](../development292/inputs.json) before use.
The tutorial writes files, so each arm needs a separate directory.

```sh
root=$PWD
study=$root/docs/benchmarks/development338
consumer=$root/docs/benchmarks/development292/consumer
py=$consumer/.venv/bin/python
out=$(mktemp -d)
export GAMMAPY_DATA="$out/data"
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg PYTHONPATH=
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv sync --locked --python 3.12.16
uv run --locked --no-sync maturin develop --release --locked
uv sync --locked --project "$consumer" --python "$root/.venv/bin/python"
"$py" -sB -c 'from pathlib import Path
from docs.benchmarks.development320.run import download
import os
download(Path(os.environ["GAMMAPY_DATA"]))'
for arm in stock current; do
    mkdir "$out/$arm"
    (cd "$out/$arm" && "$py" -sB "$study/audit.py" "$arm")
done
"$py" -sB "$study/audit.py" compare "$out"
```

Compare the two arms on the same machine. The stored hashes document
one run and can vary across environments.
