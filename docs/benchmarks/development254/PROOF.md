# What reusing an observer position establishes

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
and the calculated offset. The three outputs restore the original order
and shape. No memory is shared with a compact scratch result.

The [solver](proof.py) checks 105 propositions, first testing that
the assumptions are satisfiable and then proving the negation
unsatisfiable. They cover key representation, index bounds, insertion
and hit steps with arbitrary prior slots and rows, and congruence for
three outputs on 16 TDB/TCB paths and six UT1 paths. The repeated congruence
checks instantiate one general argument. The mapping uses −1 to
model absence. The proof assumes a correct exact-key map, sufficient
memory and faithful implementations of the model. It does not
verify the compiled code, numerical algorithms, Python object
semantics or the scientific accuracy of the time model.

The first 59 obligations concern the map and congruence. Six more
cover the fast lookup, the two-byte label and gather bounds. On a
miss in the 8,192-slot table the canonical map still decides the
label. On a hit both 64-bit words must match a previously validated
pair. Slots start with a zero sentinel, explicitly excluded on lookup.
The table stores the complete key even when two pairs hash to the
same slot. Replacement affects cost alone. The largest label is 65,535
since insertion tests the cap before converting the index to u16.
On a 64-bit build labels take 2n bytes instead of 8n. This comparison
excludes map storage and output arrays.

## Additional inputs and projection

A common timestamp is insufficient when a cached time scale has
been modified. Let q be the representative of row p. The
[additional check](../../../rust/src/time_scale.rs) rejects a missing
or out-of-bounds representative, a label that does not point back to
its own slot, a non-ordinary split, or any differing pair of bits
in **any row** of the additional time scale. Consequently each
successful scale projection has the same two words at p and q.
The comparison uses the actual cached words. The implementation
does not infer this property from the original timestamp.

For GST94 and GST00B the first pair is UT1. GST00A and GST06A also
need the TT pair, checked independently. Assume the ERFA routines
return the same bits when called on compact versus full arrays with
these same arguments. The full original sequence of scale lookups
and longitude handling stays in Astropy. The lifted angle is then
the angle of the original row.

For [observer corrections](../../../src/rastropy/time/_observer.py),
assume one fixed site and an ordinary stable coordinate graph with
the built-in ephemeris. The transformed Cartesian components are
deterministic functions of the row's UTC, TT, UT1 and TDB pairs and
the fixed parameters. A self scale uses the input pair. Other
scales have been checked as above. Thus the vector evaluated at q
can be used at p. Reuse stops before the dot product. The target
direction is still that of row p, including when it differs from q.
The numerical order of the dot product, division by the speed of
light and TimeDelta construction is left to Astropy.

The 32 additional queries cover the six UT1 paths with three fields
each, bounds and a contradictory cache check, four sidereal models,
six Cartesian components and two projections with unequal directions.
These are logical consequences of the model. In particular, Z3
treats the numerical maps as deterministic functions. It does not
prove the assumptions of row independence, deterministic rounding
across vector lengths, or completeness of the runtime guards.

## From MJD to Julian-date words

Eight queries in [proof.py](proof.py) concern ideal
normalization. For one finite binary64 input x between 1 and 2³⁰
inclusive, set k = floor(x). Take n = k + 1 if x differs from k or
k is odd. Otherwise take n = k. The direct result is

```text
jd1 = 2400000 + n
jd2 = x - (n - 0.5)
```

This gives the unique integer and centered residual for x + 2400000.5
with ties resolved toward even integers. All the integers and the
half-integer operand fit exactly in binary64. The operand and x are
within a factor of two, so Sterbenz's lemma gives exact subtraction.
Converting x to u32 truncates without saturation. For output the Rust
loop preserves Astropy's order of floating operations, first subtracting
2400000.5 from the day and then adding the fraction. A single float
cannot generally retain all the information in two independent words.

### Relating the formula to the two reference splits

[rounding.py](rounding.py) adds 15 independent obligations in integer
arithmetic for the pinned Astropy 7.2.4 algorithms in `TimeMJD.set_jds`
and `time.utils.day_frac`. Each solver test checks satisfiability of
the hypotheses, then excludes a counterexample. A tick is 2⁻⁵² day.
Every candidate input is on this grid. The proof includes even grid
points that cannot be represented as binary64 at larger magnitudes.
Assume IEEE binary64 with nearest-even rounding, a correctly rounded
integer rounding function, no reassociation, and the exact sum and
residual identity for Astropy's `two_sum`. The reference code cites
[Shewchuk's arithmetic](https://www.cs.cmu.edu/~quake/robust.html).
The model uses the identity as a premise.

1. The first split sums x with zero and picks its nearest even-tied
   day. Subtraction is exact and the remainder lies within half a day.
   The excess rounds to zero. The day plus the MJD origin is exactly
   representable as a half-integer with fewer than 53 significant bits.
2. The exact second sum is in [2²¹, 2³¹) days. Any rounded result s
   is on the same grid with absolute rounding error at most 2⁻²³ day,
   or 2²⁹ ticks. At integers and half-integers it must be exact.
   The solver allows any s satisfying these conditions. The error
   carried by `two_sum` equals the exact sum minus s.
3. Subtracting the provisional rounded day from s is exact by
   Sterbenz's lemma. Adding the carried error gives a residual of
   magnitude below one day. This is a grid point with fewer than
   2⁵² ticks of magnitude, hence representable. The second `two_sum`
   for this residual has zero error, so the excess selection uses the
   ordinary rounded residual. At a half-day tie the provisional day
   was already even.
4. The adjusted day remains in range. Repeating the subtraction and
   adding the carry again gives an exact residual. Both results
   equal the direct pair. If the residual is zero then s is exactly
   the chosen day, with zero carry. Under nearest-even arithmetic
   the subtraction of identical positive operands yields +0. The
   model identifies the zero case. Sign and bit layout are also
   checked on actual arrays.

These arguments are conditional mathematical proofs. No part of
this study verifies compilation of Rust, Python or NumPy against
that model. Native admission and object semantics remain empirical.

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

[MJD tests](../../../tests/test_mjd_batch.py) cover the direct domain
by sampling significands in all thirty exponent bands and checking
powers of two, neighboring values, integral ties and the upper
endpoint. They check the individual input and output words, relative
storage and mutability, shape, observer state, mocks, alternate
subformats and configuration keys, assignment, views, disabled
execution, error arguments, mask behavior, repeated cache hits and
collisions. Standard replicas can share date storage while the
parent retains a cached format result after replica assignment.
Slices have different invalidation behavior. The tests follow the
observed reference transitions in both cases. For delegated x87
extended precision we compare the meaningful 80 bits, excluding
uninitialized storage padding. The ordinary accelerated float64
comparisons include every bit.

[Exposure tests](../../../tests/test_exposure_time.py) cover the
scale chains, leap boundaries, unsupported input and thread isolation.
The [capacity check](stress.py) uses 262,144 entries, six dimensions,
one site and all 65,536 labels. It compares UT1 and apparent sidereal
time with original Astropy. Buffer tests check invalid layouts
independently of public fallback handling.

[Observer tests](../../../tests/test_observer_time.py) include both
correction kinds, four input scales, all apparent models, UT1 in both
directions, a leap boundary, repeated calls, supplied offsets, edited
cached scale words, single and varying sites, IERS-B, masks, reversed
views, missing location, invalid options, context changes and scope
restoration. The public ITRS time descriptor makes the input read-only.
The fast path invokes it too. It populates the original scale caches
in reference order and keeps compact dates private. The UT1 path
uses the reference setter for cache invalidation on the output replica.
The [extra site tests](test_sky.py) compare results for randomized
directions including poles and wraparound, source distances, local
sidereal time, times with precomputed scales and up to six dimensions.
See the [upstream and integration checks](INTEGRATION.md).

The survey-file comparisons check the three input columns and the bytes of
sixteen complete arrays against the [independent composition](oracle.py)
and unpatched Astropy. The independent calculation shares ERFA,
Astropy's split function and some constructors. It detects misplaced
rows, lost bits and changed corrections, and cannot independently
certify those shared implementations. In the geocenter calculation
the vector passes through the same spherical representation round trip
as Astropy. Skipping it is mathematically attractive and changes rounding. The [experiment](experiment.py)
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
