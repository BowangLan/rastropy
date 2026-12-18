# Bootstrap parity contract

The baseline is [Astropy 7.2.4 bootstrap](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/funcs.py).
The [Python wrapper](../../../src/rastropy/stats/_bootstrap.py) handles
eligibility, batching and restoration. The [Rust kernel](../../../rust/src/bootstrap.rs)
receives indices from NumPy. No second random generator is involved.

## Supported domain

Use the locked Linux x86-64 build, NumPy 2.5.5 with the legacy MT19937
singleton, round-to-nearest with gradual underflow, default NumPy error
handling and buffer size, and unmodified libraries. A main-thread caller
must have exclusive access to the random stream, input buffers and
bindings for the duration of the call.

* `data` is an ordinary one-dimensional ndarray with 1 to 2²⁴ entries
  and no dtype metadata. Read-only, unaligned, strided, reversed, nonnative
  byte order and broadcast inputs are allowed. Native slices require aligned
  contiguous storage. NumPy can copy to provide that storage.
* `bootnum` is a Python int from 32 through 2²⁴. The width, either a Python
  int `samples` or the input size when omitted, is 1 through 65,536.
* Raw samples accept finite float32 or float64 and signed or unsigned
  integers through 64 bits. At most 2²⁶ elements can be returned on this path.
* For statistics, pass `np.mean`, `np.sum`, `np.std`, `np.var` or `np.median`
  by identity. Float64 values must be finite with magnitude at most 10¹⁰⁰.
  Integers must lie in [−2³¹, 2³²). The [integer extension](https://github.com/BowangLan/rastropy/commit/012afbe944c8d1a49f3dd60661030c72d9ec32cd)
  followed the float64 measurements. The earlier wheel delegated 64-bit
  integer reductions and integer sums.
* The result is a fresh writable C-order float64 array. Its shape is
  `(bootnum, samples)` for raw draws and `(bootnum,)` for reducers.
  Compare the entire byte sequence, including the sign of zero, the
  unmodified input, the generator's complete state and subsequent output.

Other inputs go through the saved Astropy function **before the first draw**.
This includes a custom callable's original shape probe, warnings and
exceptions. Nonpositive counts retain Astropy's `ValueError` and message.
After a successful draw the wrapper never replays a partially consumed
stream. The scope redirects live lookups on `astropy.stats` and
`astropy.stats.funcs`. It restores bindings on exceptional exits and
leaves a later replacement in place. Earlier aliases retain their identity.

## Reasoning and machine checks

1. **Draw order.** With integer scalar bounds, the default Linux dtype in
   [RandomState.randint](https://github.com/numpy/numpy/blob/v2.5.5/numpy/random/mtrand.pyx)
   uses the signed 64-bit [bounded integer fill](https://github.com/numpy/numpy/blob/v2.5.5/numpy/random/_bounded_integers.pyx.in).
   In the [NumPy C implementation](https://github.com/numpy/numpy/blob/v2.5.5/numpy/random/src/distributions/distributions.c)
   `random_bounded_uint64_fill` returns zeros without consuming state for
   a singleton population. Otherwise our range fits in 32 bits and
   `buffered_bounded_masked_uint32` draws until it accepts a masked value.
   This branch has no unused bits carried in a call-local buffer. For a
   fixed bound each accepted index therefore advances the same generator
   from the same state, by induction even with rejections. Consecutive
   blocks split this sequence only at row boundaries. No probe of an
   admitted reducer consumes randomness. This is a source-level argument
   conditional on those NumPy branches and exclusive stream access.
2. **Order statistics.** Sorting the population once assigns each source
   index a rank. Each draw increments that rank's multiplicity. For
   zero-based position `k` the ordered value is the first rank whose
   cumulative frequency exceeds `k`. Duplicate ranks with equal values
   cannot change the value. For at most 16 sources and width at most
   127, the kernel packs cumulative counts into 16 bytes. One draw adds
   a suffix of ones. The high bit of each byte stays free. Setting that
   bit before subtracting `k + 1` prevents borrowing between lanes.
   Consequently the lowest surviving high bit identifies the desired
   rank. The final real lane always qualifies. Larger samples use ordinary
   counters or direct selection when building a histogram costs too much.
3. **Machine-checked subclaims.** [prove.py](prove.py) checks the 16
   packed updates and the threshold test for arbitrary legal counters
   as 128-bit bitvectors. It also verifies the bounds of the middle ranks,
   batch size and the global draw ordinal. It models the arithmetic
   explicitly. It does not verify the compiler, FFI, sort, RNG or the
   floating-point operations.
4. **Reductions.** With at most 2¹⁶ draws and integer magnitudes below
   2³², every partial sum has magnitude below 2⁴⁸ and is exact in binary64
   and the reference integer accumulator. For floating inputs, the total
   and sum of squared deviations stay below overflow even on the full
   input used for Astropy's one-time probe. Under the stated assumptions
   the supported scalar probe has no observable effect and can be omitted.
   Sums use the existing NumPy-style reduction tree in draw order.
   Variance takes a second pass and standard deviation takes its square
   root. Median uses the mean of the middle value or pair, normalizing
   zero before division. Matching NumPy's actual floating-point execution
   across all bit patterns remains an empirical claim.

## Tests and remaining gaps

[Python differential tests](../../../tests/test_bootstrap.py) include
the installed Astropy tests, widths around 8, 128, 8,192 and 65,536,
partial final blocks, ties, subnormals, dtype boundaries, the cached
Gaussian, custom callable failure on draw four, replacement bindings
and thread isolation. The Rust unit test enumerates every draw sequence
of length one through seven over five positions with ties and both signs
of zero. [verify.py](verify.py) replays the published stream endpoints
with an independent partition and checks both output and RNG evidence
for every timed visit. Distribution hashes and passing examples are
finite evidence.

The contract excludes concurrent consumers, tracing hooks, modified
internals, asynchronous interruption, resource exhaustion, hardware
exception flags, traceback frames and warning source locations. Batching
changes lock boundaries and the amount of state consumed before a
possible interruption. No claim is made about independence of individual
spectra or statistical coverage of the percentile intervals.

```sh
uv run --locked --no-sync python -m pytest -q tests/test_bootstrap.py tests/test_native_buffers.py
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked bootstrap
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development319/prove.py
```
