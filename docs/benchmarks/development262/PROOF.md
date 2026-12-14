# Exact rows in an observing run

The supported calculation keeps both words of a two-part date. Each
original ERFA operation has a separate cache. No ephemeris, interpolation
scheme or approximate tolerance is introduced.

## Algorithmic invariants

For each invocation, let P be the ordered, unique list of retained pairs.
The Rust map initially labels these keys by position in P. Inductively,
after i input rows it contains P followed by the previously unseen pairs
of that prefix in first-occurrence order. A hit appends the corresponding
label. A miss inserts exactly one key with the next label, records its input
position and appends that label. The small direct-mapped lookup can only
return the full two-word key previously inserted, because its empty
sentinel has an impossible first word. Collisions fall through to map
equality. Distinct signed zeros therefore remain distinct. The largest
label is 131,071 and all indices fit the chosen types.

Consequently gathering the concatenation of old values and genuine new
results is a permutation with repetition of the correct input rows,
**conditional on** a deterministic, row-independent function of those
two words. Cold batches retain copies. Partial misses retain private
compact outputs. Every expanded output is newly allocated, including
the structured velocity fields which Astropy modifies in place. A full
union above 65,536 keys keeps only the new part for the next invocation.
An oversized previous table may also be ignored for small requests.
Neither choice changes the labels for the table actually used.

## Admission and fallback

* With `accelerate_observing()`, the top-level `erfa.epv00`, `pnm06a` and
  `c2i06a` wrappers admit two positional plain native float64 arrays of equal
  shape, rank 1 through 3, aligned and C contiguous, 3 through 4,194,304
  rows. At most 65,536 new keys per call. More keys or a rejected word
  delegate the complete call. Warm hits still evaluate one real row.
* Integral Julian days 2,415,386 through 2,487,703 have exponent 21.
  Zero low 31 mantissa bits prove integrality in that interval. Fractions
  are signed zeros or finite normal numbers of absolute value at most 0.5.
  The margin keeps EPV00 inside its normal year range. A rejected input
  still goes through ERFA's usual warnings, broadcasting and errors.
* Direct `rastropy.coordinates.get_sun` admits ordinary original or local
  unmasked Time arrays (UTC, TAI, TT, TDB) with 64 or more elements under
  the same upper limits and at most half as many distinct TDB pairs.
  Reading the caller's real TDB before deduplication respects per-row
  corrections and normal cache creation. The scratch Time takes those
  words directly. Astropy evaluates the solar coordinates and constructs
  the expanded GCRS frame with the original observation times.
* Both routes check the selected backend, runtime, floating controls and
  key bindings. The scope requires the main thread and synchronous use,
  and restores owned bindings on normal and exceptional exits. Nested
  entry shares the active scope. Prebound PyERFA aliases bypass wrapping.
  Wrapper identity and imports are visible. Other threads use the original
  implementation. Do not interleave async contexts or modify module
  bindings, arrays or floating-point controls concurrently.

## Evidence and remaining obligations

The induction above covers indexing and reconstruction under its stated
hypotheses. Rust tests enumerate small histories, exercise full-capacity
labels and test word boundaries. `tests/test_observing.py` compares actual
structured and matrix storage, units, frames, cache keys, order, caller
edits, mutation isolation, shape, masks, late imports, callback changes,
warning text and selected exception types/messages. It includes
solar, pressure-bearing AltAz, GCRS and terrestrial site calculations.
The capacity test uses a cheap stand-in for the numerical routine.

These are empirical checks on specific builds. They leave ERFA's
row independence across builds, every possible floating-point rounding
path in the compact solar calculation, sticky flags, errno, trap modes,
tracebacks, private cache graphs, allocation failure and arbitrary
customizations unresolved. No proof of all Astropy observables or all
downstream programs follows. The wrappers assume ordinary unmodified
libraries on import and stable numerical controls throughout use.
