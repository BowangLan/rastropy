# Short light curves and behavioral parity

[Caller contract](../../robust-statistics.md#bayesian-blocks-contract) ·
[Python admission](../../../src/rastropy/stats/_events.py) ·
[Rust implementation](../../../rust/src/measure_blocks.rs) ·
[Tests](../../../tests/test_sparse_measures.py)

## Claim

For an admitted call with `fitness="measures"`, compare against
[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/bayesian_blocks.py).
Preserve the partition, returned bytes, shape, type, strides, ownership,
writeability, input contents including signed zero, and ordinary warnings
and errors. The only intentional extra observations are the optional
dispatch report and the temporary scope bindings. A result can agree
with Astropy and still fail a recovery test on injected signals.

## Which path runs

The measurements path now accepts **2 to 2,000,000** samples. For 0
and 1 it still uses the reference, as does the event path below 32.
The usual route validates, sorts, constructs edges and computes weights
using the original Python and NumPy operations. The reference validator
adds zero to x before checking repeated times. It sorts the measurements
but leaves individual uncertainties in their original order. We retain
both behaviors, also for descending times and duplicate-time errors.
Chronological input is preferable for interpretation.

Only the following subset may bypass that preparation.

* 2 to 256 samples, strictly increasing finite times of magnitude at
  most 10¹⁰⁰. One measurement per time of magnitude at most 10¹² and
  one finite positive standard error per sample in [10⁻¹², 10¹²].
* Three exact, one-dimensional, C-contiguous, aligned NumPy arrays
  with the canonical native float64 dtype. The measurement array must
  be writable, with a byte range disjoint from both read-only borrows.
* The standard mode and library checks must pass. The exact Astropy
  model selects the prior by the usual precedence. A finite computed
  prior in [0, 1000] is required. An explicit zero prior takes the
  Astropy route. Bounds on `p0` and `gamma` prevent warnings from
  computing a candidate prior before falling back.

The native function holds the GIL, checks the memory ranges before
forming slices and completes all rejection checks before modifying x.
It can decline to the usual preparation path. That path can still use
the same Rust solver.

## Argument under stated assumptions

1. Strictly increasing binary64 times are already unique in the order
   returned by `np.unique` with index and inverse requested. There is
   no sorting permutation to apply. With these shapes, the reference
   converts neither x nor the error array to a different dtype.
2. The only visible data write in validation is `x += zeros_like(t)`.
   Under round-to-nearest, finite x is unchanged except for −0 becoming
   +0. The Rust loop performs this addition before weighting. It never
   writes through either read-only input.
3. For each positive error s, use the same rounded product s × s
   and **two separate divisions**, 1 / (s × s) and x / (s × s).
   The admitted real weights lie in [10⁻²⁴, 10²⁴] and the absolute
   weighted values are at most 10³⁶. Ordinary rounding is well inside
   the solver limits. Tiny weighted values may underflow. Both paths
   assume gradual underflow and the default NumPy error policy. No
   reciprocal multiplication or fused operation is used.
4. The [Gaussian score argument](../development293/PROOF.md)
   applies to the resulting binary64 inputs. Both routes keep
   right-to-left sums and the earliest tied winner. Its rounding bound
   uses n ≤ 2,000,000 and does not require n ≥ 32. For an all-singleton
   partition, Astropy's N-slot buffer loses the first internal edge.
   Preserve this, even for n = 2.
5. Materialize only selected endpoints and adjacent midpoints.
   The operation order is `0.5 * (t[i] + t[i-1])`, with magnitudes
   safely below overflow. Omitted midpoints cannot change a fit with
   Gaussian point fitness. This argument would not apply to exposure
   lengths in an event fit. Copy selected values to a new, writable,
   NumPy-owned vector as with reference advanced indexing.

## What was checked

[Five machine-checked lemmas](prove.py) concern finite binary64
addition of +0, byte-range separation, midpoint indices, the backtrack
slot count and real coefficient bounds. Each first checks for satisfiable
assumptions. Separately replay the [pruning inequalities](../development293/prove.py).

```sh
for f in variability development293; do
    uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 \
        python -B "docs/benchmarks/$f/prove.py"
done
uv run --locked -m pytest -q tests/test_sparse_measures.py tests/test_measure_blocks.py \
    tests/test_native_buffers.py tests/test_event_blocks.py
```

The independent finite check enumerates every contiguous partition of
each of 252 binary-valued inputs of lengths 2 through 7 at unit
uncertainty and prior 1/8. Exact rational scores determine all optima.
The returned edges must agree with an optimum under the N-slot rule
and match stock Astropy exactly. Other tests compare calls made through
the direct function, pre-imported Astropy alias and original model.
They cover every length from 2 through 33, the 256/257 boundary, tie
neighborhoods, random signals, extreme exponents, strides, byte order,
read-only arrays, overlapping buffers, prior precedence and failures.

The lemmas do not verify the entire implementation. The reasoning
assumes valid buffers and ordinary memory availability, stable library
bindings, no concurrent mutation, IEEE binary64 round-to-nearest with
gradual underflow, equivalent scalar and vector operations, and
unchanged reference behavior. The tests provide empirical evidence
on tested builds. Arbitrary callbacks, diagnostics in other threads,
custom allocation handlers, tracebacks, timing, refcounts, interpreter
tracing, floating-point status flags and other platforms are outside
the equivalence claim.
