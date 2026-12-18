# When do the grouped extrema agree?

The claim concerns default `np.nanmin` and `np.nanmax` callbacks on
Astropy 7.2.4 with NumPy 2.5.5, a buffer size of 8,192 and ordinary error
handling. Compare [NumPy's subclass reduction](https://github.com/numpy/numpy/blob/v2.5.5/numpy/lib/_nanfunctions_impl.py)
and [Astropy's group assembly](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/groups.py)
with [the adapter](../../../src/rastropy/table/grouped.py) and
[the native fold](../../../rust/src/nan_segmented.rs).

## Sufficient conditions

* Use an exact one-dimensional floating Column. Table and QTable may
  contain other columns. An unsupported value column delegates separately.
  Direct column scope also accepts a grouped standalone Column. Use a
  complete partition of 128 to 4,000,000 nonempty groups, each of size
  at most 4,096 and at most 32,000,000 rows overall. The Rust snapshot
  accepts up to 10,000,000 rows and 1,000,000 groups. Larger inputs split
  at whole-group boundaries.
* Each group has a finite observation. Each value is zero, a quiet NaN,
  or has absolute value between the dtype-rounded inclusive limits of
  1e-30 and 1e30 (float32) or 1e-100 and 1e100 (float64).
  A tie between opposite zero signs at the running extremum delegates.
  This can reject even a tie that a later observation would resolve.
* Assume unmodified Python, NumPy and Astropy internals, ordinary public
  tables and metadata, valid buffers, stable inputs, sufficient memory,
  the supported floating environment and no concurrent edits or observers
  of transient bindings. The guard checks callback identity, a custom
  reduceat, the NumPy reducer binding, indexed columns and supported metadata.
  Arbitrary code modifications and forged array descriptors remain outside
  the claim. Packed input also requires distinct IDs for the fast path.

## Algebraic argument

For minimum, replacing each NaN by positive infinity and taking the minimum
gives the least observed value. The replacement cannot win because the
group contains a finite value. Negative infinity has the analogous property
for maximum. In the native fold the first finite observation is the
extremum of the first observed prefix. For each next observation, ignoring
a NaN leaves that set unchanged. A strictly better finite observation
replaces the incumbent, otherwise the incumbent remains an extremum.
Induction proves that the final value is the extremum of all observations.

For the same dtype two equal finite numbers have identical IEEE words
except at signed zero. If both signs of zero attain the final extremum,
the first such zero is already the running extremum when the opposite
sign is seen. That comparison rejects the native result. Every returned
extremum is thus independent of reduction order down to its bit pattern.
The reducer performs no rounding sum or division. Converting byte order
while preserving those finite words and concatenating whole groups in
the original order preserve this argument. This proof covers the pure
operation under these premises. It assumes the relevant NumPy subclass
reduction implements the stated semantics.

[The Z3 model](invariant.py) checks the singleton case and inductive
step for minimum and maximum over both IEEE binary formats. For an
arbitrary previously seen finite sample, the incumbent bounds that
sample and agrees bit for bit on a tie. The solver proves both conditions
still hold for that sample and for the new observation after any accepted
step. It also checks the candidate is an input word and the distinct
equal words are opposite zero signs. All ten queries had satisfiable
premises and unsatisfiable negations. This is a proof about the model.
The correspondence between the compiled fold and the model, the NaN
classification and NumPy semantics remain separate obligations.

## What still needs observation

The tests compare actual stock and scoped outputs, including bytes,
pickle, dtype, flags, metadata, group state, input state, binding
restoration, warning categories and messages and recorded exception
details. They exercise endian conversion, singleton and 4,096-row groups,
both precisions, direct columns, QTable, local classes, packed data,
late all-NaN groups, infinities, signaling NaN, signed zero, custom
reduceat and warnings as errors. A rejected group discards the column's
native output before calling Astropy. That gives Astropy responsibility
for warning order and failures. No Rust result is returned for all-NaN
extrema even if the private binding receives allow_all_nan=True.

[The finite sweep](prove.py) enumerates every length from one through
seven over two five-value alphabets, one per zero sign. It compares
the release extension with NumPy replacement and reduction and checks
adjacent values at both magnitude bounds. The real survey workers
independently check all source IDs, extrema and ranges with a vectorized
offset calculation. These are empirical checks. They do not prove
all Python-level behavior, warning source locations, all combinations
of metadata and dtypes, resource failures, every CPU, or other releases.


## Checks on the measured implementation

The release sweep passed 390,592 nonempty extrema at each precision.
An independent check read the ZTF lists by Parquet row group and
compared each width with NumPy reductions on rectangular arrays. See
[the check](check_sources.py) and [its exact digests](audit.json).
The scoped path reported a Rust call for both extrema at every size.

Astropy's 52 original table grouping tests passed in both fresh
interpreters, with identical ordered setup, call and teardown outcomes.
Those small fixtures exercised fallback in the scope. The 196 grouped
scatter and extrema tests include explicit Rust dispatch assertions.
The latter also passed after rebuilding from a public checkout.
