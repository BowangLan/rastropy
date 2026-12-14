# What the TDB results establish

## Exact indexing argument

Let the input be ordinary C-contiguous arrays of two binary64 words
per time. For flat row `i`, `K(i)` is the ordered pair of the
**bit patterns**. Neither the rounded single Julian date nor a
tolerance is a key. In particular, signed zeros and adjacent floats
can receive different labels.

The [Rust index](../../../rust/src/time_scale.rs) keeps a map, a list of
first occurrences and one label per input. Before the loop they are
empty. After any successful prefix the map has one entry for each
distinct key encountered, indexed from zero in order of discovery.
The row stored at each index has that key and is its earliest
occurrence. The label for any earlier row addresses its key in the list.

For a hit, the map already identifies the earliest representative.
Only one label is appended. For a miss, the new slot number equals
the previous list length. The key has no earlier occurrence, so its
first row is exactly the current row. Appending to both lists leaves
all earlier slots unchanged. An invalid key or excess cardinality
discards the entire plan. At success, for every row,

```text
0 ≤ first[label[i]] ≤ i
K(first[label[i]]) = K(i)
```

Fix the scale chain, live leap table, scalar observer location and
numerical environment. Assume that the reference conversion for a
row is a deterministic function of these and the two input words,
independent of its vector position and length. Substitution into this
function yields identical words for both destination components
and the TDB offset. The three gathers restore the original order
and shape. No memory is shared with a compact scratch result.

The [solver](proof.py) checks 59 propositions, first testing that
the assumptions are satisfiable and then proving the negation
unsatisfiable. They cover key representation, index bounds, insertion
and hit steps with arbitrary prior slots and rows, and congruence for
three outputs on 16 directed scale paths. The repeated congruence
checks instantiate one general argument. The mapping uses −1 to
model absence. The proof assumes a correct exact-key map, sufficient
memory and faithful implementations of the model. It does not
verify the compiled code, numerical algorithms, Python object
semantics or the scientific accuracy of the time model.

## Behavioral evidence

[The Python integration](../../../src/rastropy/time/_scales.py)
uses Astropy's scale chain on a private JD object initialized
from the original split, preserving the input words. The ordinary
replica retains the requested format, precision, observer and cache
links. The original caching code marks output dates read-only.
The offset's writeability differs from the date arrays and is
tested separately. Supplied offsets, varying locations and the
direct `delta_tdb_tt` property stay with Astropy. Location-specific
tests use a scalar EarthLocation. An already computed offset on a
reverse transformation precludes grouping.

The local JD and MJD constructor still uses Astropy to coerce inputs
and set the format. It can split a finite unmasked float64 array with
the existing native day splitter. MJD performs the first split, adds
the reference origin to the day part, then splits again. A nonfinite
or out-of-range value returns control to the original validator. The
[tests](../../../tests/test_exposure_time.py) compare split words,
storage flags, ownership, shape, views, mutation, cache identities,
precision, exceptions and warning details. Cases include actual leap
second labels, adjacent values, date cutoffs, changed dependencies,
per-row locations, input masks and thread isolation. The
[capacity check](stress.py) uses 262,144 entries, six dimensions, a
single observer, the precise distinct-key cap of 65,536 and both
ends of the day range. Its nested day splits also reach Rust.

All 16 installed Astropy time test files were collected offline.
The stock and scoped processes retain the original imports. The
third process substitutes the local class in the direct `Time`
bindings of 15 modules **after** collection. Existing default
arguments, instances built while collecting, and indirect imports
may still refer to Astropy. The same 960 names passed in all three
runs, with 23 skips, nine expected failures and six remote cases
deselected. There was no recorded Rust dispatch in these upstream
tests. They check compatibility and fallback behavior. The dedicated
large-array cases and native call traces check acceleration.

The survey-file comparisons check the raw input and the bytes of
six complete arrays against the [independent composition](oracle.py)
and unpatched Astropy. The independent calculation shares ERFA,
Astropy's split function and some constructors. It detects misplaced
rows, lost bits and changed corrections, and cannot independently
certify those shared implementations. The [experiment](experiment.py)
also checks type, scale, format, shape, mask, cache identity, memory
independence, warnings and whether scope restoration succeeds.

## Limits

The observations concern the pinned runtime and measured data.
Assumptions include stable dependencies and leap data during a call,
a supported floating-point environment, a valid fixed observer,
unmodified internal attributes and no concurrent buffer mutation.
Not covered by a universal equivalence argument are warning order
under custom implementations, all leap table mutations, all
possible float patterns and sizes, arbitrary third-party format
subclasses, concurrency, process-level resource failures, and
platform-dependent floating-point state. See the
[execution report](REPORT.md) for the integrated test outcome.
