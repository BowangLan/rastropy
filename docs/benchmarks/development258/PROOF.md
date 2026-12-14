# Integer batches on existing Astropy table indices

```python
import numpy as np
from astropy.table import Table
from rastropy import accelerate_index_lookup, capture_dispatch

catalog = Table({"objectid": np.arange(1000, dtype=np.int64)})
catalog.add_index("objectid")
requested = np.arange(900, 500, -1, dtype=np.int64)
with accelerate_index_lookup(), capture_dispatch() as calls:
    rows = catalog.loc_indices[requested]
    selected = catalog.loc.with_index("objectid")[requested]
print(calls)
```

This context keeps the original Table, QTable and lookup proxy classes.
The local `rastropy.table.Table` and `QTable` also support this path directly.
Their `loc` and `loc_indices` properties return subclasses of Astropy's proxies,
so exact proxy type and pickle identity can differ. Use the context with original
imports when this matters. The context temporarily installs a method on
`TableLoc`. Use synchronously on the main thread. Direct attribute inspection can
see that replacement. An inactive, foreign or disabled context delegates. Exit
restores the saved method unless another writer has replaced it.

## Admission

* The guard targets Astropy 7.2.4 on 64-bit little-endian hosts with the native
  module present. It operates on the live full, unfrozen `SlicedIndex` and
  `SortedArray`. It accepts one to four ordinary aligned contiguous integer
  key columns, with empty metadata and no units, and native int64 row labels.
  Hash tables, sorted trees, view coordinates, masked data, mixins and custom
  column classes are outside this path. Eligibility is rechecked on each call.
* Send a list of matching NumPy scalars, or a list of Python ints in range
  (except uint64). Composite requests use a list of tuples, homogeneous per
  field. For one column, a 1-D aligned ndarray or simple Column matching the
  key scalar type is also supported. Strided arrays and swapped byte order
  are normalized. Python integers against uint64 are delegated, since mixed
  comparisons can lose precision above 2⁵³.
* Requests must number 32 through 2,000,000. The index has at most 32 million
  key cells and no more rows than `max(65536, 512 * request_count)`. Rust
  declines above four million returned labels or on a failed ordering check.
  These limits bound temporary buffers and the cost of scanning the index.
  Every decline returns control to Astropy for the entire original call.

## Conditional equivalence

Assume stable, valid index storage for the duration of a call, ordinary
unmodified bindings, enough memory, exact integer comparison for the admitted
scalar pairs and an ordinary synchronous interpreter. Let `n` be the row count.
The Rust ordering check compares neighbors at their first unequal field.
If it accepts, transitivity implies nondecreasing lexicographic order.
Signed integers and unsigned widths through 32 bits widen exactly to int64.
Flipping bit 63 of uint64 and reading the result as signed implements the
strictly increasing map `x ↦ x − 2⁶³`. This argument also covers both endpoints.

Initially the candidate interval is `[0, n)`. After any matching prefix it
contains exactly the rows with that prefix, in stored order. The next field
is sorted within it, so lower-bound search excludes exactly the smaller
values. If the next value is equal, the run of equals is contiguous and ends
at the next larger value or the previous interval end. Rust checks for a
singleton first and searches the tail only for a repeated value. This proves
the invariant by induction over fields. After the last field, emitting the
corresponding row labels gives the same slice as `SortedArray.find`. Appending
the slices in request order preserves all repetitions and tie order. The
width, cell, request and match guards bound all offsets. The routine holds
the GIL and returns fresh storage. No table pointer or answer is cached.

For one field, complete groups of eight probes share a search depth on one
thread. Each private lower bound `p` starts in the inclusive interval
`[base, base + length] = [0, n]`. Put `m = floor(length / 2)`. A smaller
value at `base + m` implies `p > base + m` and the new base is that probe.
Otherwise `p ≤ base + m` and the base stays put. Both branches can keep
`length − m` as the new length since `m ≤ length − m`. The upper endpoint
never increases, and each probe is in bounds. At length one a final comparison
selects the base or its successor. This includes a past-end miss. Each lane
therefore gives the ordinary lower bound. A scalar search handles the tail
and composite prefixes. Rows are still emitted in request order.

On a missing prefix, Rust returns no output and Python replays the original
batch, including all earlier successes. Astropy determines the first exception
and lazy metadata effects. On success the adapter triggers ordinary slicing
on each key and label Column lacking lazy metadata in first-use order. It
returns a fresh list of NumPy int64 scalars. Astropy retains index selection,
legacy warnings, scalar versus sequence handling, row gathering, index
relabeling and the result class. The implementation never rebuilds a table
from just the visible values.

## Evidence and remaining obligations

This is a proof about integer intervals under stated assumptions. It does
not prove that every Python dispatch, metadata effect, or version of NumPy
satisfies them. The Rust tests enumerate all length 1–6 arrays over three
values with all pairs of requests over five values. The eight-probe tests
cover lengths 1 through 257 on a duplicate-key pattern, each missing lane and
tail lengths. Other tests probe composite prefix boundaries, malformed arrays
and budgets. [Python tests](../../../tests/test_index_lookup.py)
compare actual inputs and outputs against stock Astropy, including dtype
limits, mixed widths, lazy attributes, index updates, freeze, sort, rename,
removal, views, stale proxies, warning categories and messages, exceptions,
binding changes and context restoration. They are finite empirical checks.
The upstream replay records node outcomes. It does not imply those small
upstream fixtures exercised Rust.

Concurrency with native writers, reentrant mutation, allocation failures,
adversarial replacement of private internals, tracing and warning stack
locations are unverified. Guards catch selected binding changes but cannot
certify arbitrary monkeypatches. Arbitrary proxy introspection, timing,
allocation counts and object addresses are outside the equivalence claim.
For a reference comparison use `with rastropy.use_backend("astropy"):`.

## Downstream check

[Astropy's indexing guide](https://docs.astropy.org/en/stable/table/indexing.html)
describes lookup semantics. [Gammapy 2.2](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/data/obs_table.py)
uses `self.loc.with_index("OBS_ID")[obs_id]` in `select_obs_id`.
[The source scan](sites.py) finds nine `add_index`, five `loc`, one
`with_index` and zero `loc_indices` attribute occurrences in the
[ten pinned releases](../development229/releases.json). [These sites](sites.json)
include definitions on unrelated objects. Counts have neither receiver-type
resolution nor runtime weights. They do not measure adoption.

Run [gammapy_case.py](gammapy_case.py) in separate processes with Gammapy
2.2, Astropy 7.2.4 and NumPy 2.5.5, passing `A` or `C` and the
[H.E.S.S. observation index](https://raw.githubusercontent.com/gammapy/gammapy-data/ee0df6ec99ae854b4f6ced884574782103e0d7b5/hess-dl3-dr1/obs-index.fits.gz).
Compare both JSON outputs to [the common record](hess.json).
The cases cover 105 reversed IDs, 89 IDs including repeats, and a late
failure after 56 hits. Two successful calls dispatch to Rust. Three
deprecation warnings occur in each process. This checks one actual downstream
method, with no timing or whole-project performance claim.

For [upstream.py](upstream.py), run `uv run --locked --no-sync python
docs/benchmarks/development258/upstream.py A /tmp/index-A.json` and repeat
with `C` and a fresh output. The [matching outcome record](upstream.json)
covers index, binary tree, item access, row and subclass tests. To rerun
the scan, place the ten listed source archives under one directory and pass
its path to `sites.py`.
