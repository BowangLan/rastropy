# Preserving transit scores and the first maximum

The reference is [Astropy 7.2.4 bls.c](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c).
The [input restrictions](../../transit-search.md#numerical-domain),
[earlier argument](../development272/PROOF.md) for folding, padding,
prefixes and ties, and [implementation](../../../rust/src/bls.rs) fix the
scope. The new work changes how dense bins are filled and which sparse
prefix pairs reach the ordinary scalar score.

## What is proved

Run the integer and real-arithmetic models with

```sh
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development278/prove.py
```

[The checks](prove.py) require satisfiable assumptions and an unsatisfiable
negated conclusion in each case. An unknown solver answer fails the run.
These are lemmas about the model. Mapping the Rust and the reference
machine code to this model is a separate obligation.

### Dense bins

Write a row as `8q + r` with `0 ≤ r < 8`. Z3 checks uniqueness, bounds,
order, and the split into complete blocks and a last partial block.
The two four-lane AVX2 folds inside a block use the same instructions as
before. The final zero to seven rows use the scalar formula. Only the
initialized tail entries are consumed. For equal time and weighted-data
lengths, each bin receives the same sequence of operands as the reference.
Induction over that sequence gives identical rounded accumulators, even
when thousands of rows collide. This assumes identical bin indices,
including scalar versus vector division, floor and conversion at a
bin edge. Under the domain bounds, an index near the last bin fits
in a signed 32-bit integer. The checked addition to a bin declines a
request on an invalid address. No reduction is reassociated.

Dense-only AVX2 searches use eight temporary indices instead of a vector
of length n. This removes `4n` bytes of heap scratch per worker in that
case. Mixed searches keep the vector for sparse periods. The conservative
worker memory limit remains unchanged. Process peak RSS need not fall
by the scratch size.

### Sparse windows

For integer occupied positions `u < a ≤ b < v`, a window `(i,i+k]`
includes the run a through b and excludes its neighbors exactly when
`u ≤ i < a` and `b ≤ i+k < v`. Z3 checks both directions of the
equivalent width test `b−a < k < v−u` and that `max(u,b−k)` is the
first start. The sentinel v may equal the last legal end plus one.

For fixed b, spans b−a increase as the left cursor moves back. Skipped
pairs leave the width cursor untouched. A discarded width stays too
small, and the loop breaks before searching if the largest width is too
small. The model checks these induction steps, cursor bounds and that
all later widths fail if the first sufficiently large width fails the
upper limit. The score is independent of start and width for this
prefix pair. Thus its first feasible occurrence suffices. A strict
rejection must exclude even a tie, since an earlier equal maximum
could replace the incumbent. Survivors retain the same scalar score
and lexicographic tie rule.

For c stored prefix changes and d durations the pair budget is 2cd.
The sparse threshold gives n ≤ 31,250, c ≤ n + 64 + 2 and d ≤ 32.
The product fits in 32 bits. On budget exhaustion `checked_sub` returns
`None`, dropping the local winner. The caller's initially empty peak
then goes to the unchanged two-cursor traversal. This control-flow
argument depends on the two peaks being distinct. Unsorted widths use
that traversal directly. No partial score is returned on fallback.

## Conditional rounding argument

The [earlier dense error budget](../development272/PROOF.md#dense-windows-and-roundoff)
defines W, Y, w, y, m, d, a, b and B. Retain its assumptions of ordinary
binary64 round-to-nearest, ties-to-even, gradual underflow, no reassociation,
correctly rounded operations and a stable floating-point environment.
Here the sparse predicate uses two rounded operations for each
multiply-subtract. In real arithmetic on the rounded inputs define

```text
x = w/W                       T = Bw
M = w |m|                     H = w (1−x) |d|
h = |fl(fl(wm)−y)|            L = fl(h²)
R = fl(w fl(a−fl(wb)))        Z = T(1−2x)
```

The sparse loop skips only when L < R. This bound concerns windows
which could pass both reference weight checks. Windows that fail either
check cannot win. The guard sets B to zero below the cutoff 10⁻¹⁰⁰.
Then a is zero and b is nonnegative, so R cannot be positive. Otherwise
T ≥ 2×10⁻¹¹⁶, and a positive R implies x < 1/2, since the rounded
slope term is at least (2 + 9×10⁻⁷)B/W. Rounding its product with w
cannot consume that margin. The cap on B only relaxes the necessary
condition to win.

The following bounds are analytical premises of the solver. Write
δ = 10⁻¹⁶⁰. Use the domain bounds in the earlier argument, in particular
w < 10³⁷ and |m| ≤ 2×10³⁰. Each rounding error for an exact result t
is bounded by 2⁻⁵³ |t| + 2⁻¹⁰⁷⁴.

1. The additional product rounding in the residual costs at most
   2⁻⁵³ M + 2⁻¹⁰⁷⁴. Hence |y| ≤ (1+10⁻¹⁴)(h+M) + 10⁻²⁰⁰ and
   |wm−y| ≤ (1+10⁻¹⁴)h + 10⁻¹⁴ M + 10⁻²⁰⁰. The two depth divisions
   and subtraction in the original argument still give
   H ≤ (1+10⁻¹²)h + 10⁻¹² M + 10⁻¹⁸⁰. Squaring with
   2uv ≤ 10⁻⁹ u² + 10⁹ v² and allowing for rounding h² gives
   **H² ≤ (1+10⁻⁸)L + 10⁻¹³ M² + δ**.
2. The extra rounding of wb enters with the negative term. Bound the
   positive coefficient of T upward and both subtracted coefficients
   downward by allowing ten relative error units per coefficient,
   including rounded constants. These allowances are smaller than
   half the 10⁻⁷ discount on T, the 10⁻⁶ excess on 2x and half the
   10⁻¹² correction on M². Underflow terms from the mean correction
   grow by at most |m| and two factors of w, still below δ. Thus
   **R ≤ Z − 5×10⁻⁸ T − 5×10⁻¹³ M² + δ**.
3. A winning or tied rounded likelihood or SNR requires
   w d² ≥ (1−10⁻¹²) B − δ by the earlier scalar argument. Multiply
   by w(1−x)². Since δ/B ≤ 10⁻⁶⁰ and (1−x)² ≥ 1−2x, a necessary
   condition is **H² ≥ (1−2×10⁻¹²) Z − δ**.

For 0 ≤ Z ≤ T, Z3 checks that the three bold inequalities and the lower
bound on T force L ≥ R. It also checks the implication starting with a
strict rejection. The proof does not encode IEEE-754 instructions in
Z3 or establish these premises for arbitrary compilers.

## Empirical checks and gaps

[The differential tests](../../../tests/test_transit_sparse.py) compare
all seven kernel outputs byte for byte against the installed C function.
They cover layout, independence, read-only inputs, restoration, collisions
at every tail length, mixed grids, ties, tiny scores, cancellation and
abandoned searches. [The public method tests](../../../tests/test_transit_search.py) cover
validation, errors and delegation. The [replay](METHOD.md) observes
scientific and rendered outputs on real light curves.

Finite tests do not establish equivalence over every float input or
environment. Remaining obligations include instruction lowering and
rounding, floating-point flags, concurrent mutation, exceptional resource
failures, hidden object state and unspecified bytes in a no-model C
result. The wrapper delegates that case, including all other periods
in the same request. No cross-version Astropy claim follows.

## Reproducing the real-array comparisons

[The independent driver](real.py) reconstructs the two prepared
[Kepler searches](kepler-real.json) from the same MAST products and
the [32 ZTF searches](ztf-real.json) from the checksummed parquet
file. It saves the likelihood inputs before masking the first Kepler
signal and repeats the calls with the SNR objective on the same grids.
The second SNR search therefore uses the likelihood mask. Each result
is compared with Astropy in the same process for worker limits one and
three. This experiment has no timing claim.

The following commands use a fresh output directory and the same
[build and data preparation](METHOD.md) as the timed run. After the
ZTF and Kepler replays the source data and locked environments are
available. Change ZTF_FILE if using a separate parquet cache.

```sh
export PYTHONPATH="$out/current:$PWD" PYTHONHASHSEED=0 MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
.venv/bin/python -B "$study/real.py" "$out/ztf-real.json" --ztf "${ZTF_FILE:-$out/ztf.parquet}"
docs/benchmarks/development215/notebook/.venv/bin/python -B "$study/real.py" "$out/kepler-real.json"
```

The recorded local run used the editable release module with the
same native SHA-256 as the independently built local wheel. Astropy
7.2.4 and NumPy 2.5.5 were installed in both environments. It checked
136 calls and 2,395,008 binary64 values, counting repeats of the same
inputs and outputs. The short and long Kepler searches had 64,706 and
63,797 samples, 10,000 periods and six durations each. They used one
and three workers as requested. The ZTF calls stayed at one worker at
both limits because each star had fewer than one million sample-period
pairs. Different hosts can select different worker counts.

In a separate run of the [upstream test driver](../development215/upstream.py)
all 56 installed Astropy BLS tests passed in both modes. The scoped run
accepted 14 likelihood and three SNR calls, delegated 28 calls and
restored the original binding. That count measures invocations during
the tests. It cannot estimate coverage of real workloads.
