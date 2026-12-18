# Which transit results should agree?

The reference is Astropy 7.2.4's [fast box least squares search](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c).
The [Python scope](../../../src/rastropy/_bls_scope.py) still lets Astropy
prepare times, subtract the median, handle units and construct results.
The [new Rust work](../../../rust/src/bls/short.rs) starts after assigning
phase bins. It targets Linux x86-64 with AVX2 and the [existing numerical
domain](../../transit-search.md#numerical-domain), 32–256 samples, a
sparse period, nonzero weighted flux and at least two nondecreasing
rounded widths. Widths may repeat. The worker checks the floating-point
environment. Other cases retain the previous implementation, including
Astropy delegation when inputs fall outside the scope.

## Checked finite models

Run the [model checks](prove.py) with the following command.

```sh
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B docs/benchmarks/development355/prove.py
```

**Ordering.** Let p be the one-based position and i the original row.
Packing 256p + i orders keys by position, then row. The upper limit
1,000,064 leaves every key below the signed 32-bit padding value.
Z3 checks the order, decoding and bound. Input order thus determines
the sum even for ties. Sorting the keys uses pairwise minima and maxima
and fixed permutations. The model checks all 256 binary inputs to the
eight-key sorter and all 22,325 pairs of sorted binary halves in the
five larger merge stages, up to 256 keys. Comparing to the sorted input
also checks multiplicities. A monotone threshold commutes with every
minimum, maximum and permutation. Any numerical inversion would therefore
give a binary inversion. This proves sorting for the **modeled network**
by induction. Intrinsic selection and compiler lowering remain separate
obligations. Rust tests compare the actual network with scalar sorting
for every length 1–256, six position ranges, original and reversed order.

**Prefix sums.** The first addition in each group is to positive zero.
For wrap index W and padding D, the reference replaces positions
W through W+D−1 with the first D bins before taking cumulative sums.
Since W>D, these ranges are disjoint. The new loop emits the occupied
bins below W in order, then copies occupied raw bins p≤D to W+p−1,
then emits W+D if present. It holds copies of the raw sums, so the
padding never subtracts previously rounded prefixes. Empty bins add
positive zero. With round-to-nearest, finite inputs and an initial
positive zero, omitting these additions preserves the prefix values.
At most 256+D occupied entries plus the zero and terminal entries
are needed. Each array has three extra lanes on either side.

**Four lanes.** For a window spanning samples l+1 through r, r starts
at 1. Its unique group begins at b = 1 + 4 floor((r−1)/4). Put
lane = r−b and k = l+3−lane. The group fixes each r and walks k down
from b+2 to 0. The weight and flux loads at k and b+3 give the two
prefixes in that lane. The position load at k+1 gives the first
included sample. The sentinel for invalid starts is −2,000,000.
A separate mask disables lanes past the final sample. A lane can
only contribute while its span is strictly less than the widest
duration. Spans grow or stay unchanged, so once all lanes fail that
test they cannot reenter. Z3 checks visit coverage, uniqueness, address
bounds, the sentinel and the monotone exit. Every solver check requires
a witness to the assumptions and rejects timeouts and unknown results.

**Decisions.** The [prefix-pair argument](../development278/PROOF.md#sparse-windows)
gives the first feasible duration and start for a fixed pair. The
[positive residual bound](../development283/PROOF.md#nonpositive-sparse-residual)
applies lane by lane with separate binary64 multiplications, subtractions
and comparisons. A threshold from an earlier incumbent may let extra
pairs through. Only the scalar objective can update the winner. An
exact tie uses the smaller width and then earlier start. This equals
the first maximum in the original traversal for ordered widths, including
duplicates. On exhausting the vector budget the caller discards the
partial peak and rebuilds from the original indices. No approximation
or partial result is returned.

## How often does the budget apply?

The [work model](work.py) computes the phase positions independently
from the timestamps. For each end position it finds the earliest
occupied sample strictly inside the widest duration by binary search.
The number of candidate starts is the distance to that sample plus
one. Each four-lane block consumes the largest such count in its
lanes, with a minimum of two iterations. Sum those counts and compare
with five times the number of prefix entries including the sentinels.
The [model results](work.json) predict restarts for 10 of 65,536
periods on 32 stars and none of 32,768 periods on 64 candidates.
This is a prediction from bin occupancy. The timing jobs record Rust
dispatch per light curve without instrumenting individual periods.
To repeat the calculation, pass the same two files to `work.py` as
to `oracle.py` below.

## What was observed

* The [Rust tests](../../../rust/src/bls.rs) compare both objectives
  against a literal dense scan for all 4,322 placements of four samples
  across three small grids, including overwritten and final positions.
  Larger tests cover cancellation, padding up to 64, 1,000,000 positions,
  budget exhaustion and invalid indices.
* The [public and prepared-input tests](../../../tests/test_short_transit_windows.py)
  check method reuse, subsequent mutations, exceptions, warnings, binding
  restoration, layouts, input immutability and independent output arrays.
  The 92 new cases and 594 existing transit tests passed with NumPy 2.4.6
  and 2.5.5 on CPython 3.12.16. The [stock](stock.json) and
  [scoped](current.json) upstream runs each passed 56 tests. The scoped
  run logged 17 native calls and 28 fallback calls.
* [Local survey checks](oracle.json) compared all seven prepared result
  arrays byte for byte with Astropy in both objectives across 196,608
  trial and objective combinations. The [independent implementation](oracle.py)
  uses NumPy dense bins and checks every integer start at twelve evenly
  spaced trial indices per target and at the winning indices for both
  objectives, deduplicated. Across 96 light curves it enumerated
  354,646,435 windows, evaluating both objectives, and matched all seven
  fields at all 2,508 selected trial and objective combinations. It
  shares the input preparation conventions and binary64 operations.
  The checks do not establish physical validity of any candidate.
* A [complete offline Kepler-69 replay](kepler.json) with the same wheel
  matched the original on the selected observations from 17 unmodified
  cells, 539 distinct numerical arrays per run and nine inline plots.
  Both dense BLS calls used Rust. This is a regression check, with no
  new timing claim. The [launcher](kepler.py) uses the previous
  [locked Lightkurve environment and observer](../development353/METHOD.md).
  Pass a fresh output directory followed by the path containing an
  installed release wheel.

The survey record uses the local release build. The timing jobs build
their own wheels. To rerun the independent comparison, set PYTHONPATH
to the repository root plus the release installation and pass the two
prepared files from [the measurement commands](METHOD.md) in this order.

```sh
uv run --locked --no-sync python -B docs/benchmarks/development355/oracle.py \
  "$out/field/survey/stars.npz" "$out/candidates/selected.npz"
```

The proof assumes correct phase folding and normal IEEE arithmetic
with gradual underflow, no reassociation, no unexpected contraction
and stable inputs. It does not verify machine instructions, floating-point
flags, memory exhaustion, arbitrary concurrent mutation or every supported
input. Some fields of a failed reference fit are unspecified. Those
cases still delegate. Differences in NumPy CPU dispatch can affect
[even unaccelerated photometry](../development283/PARITY.md). Compare
each Rust result with stock on the same host.
