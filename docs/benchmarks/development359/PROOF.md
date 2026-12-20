# What the parallel variance calculation preserves

The [jackknife contract](../development309/PROOF.md) still applies.
Only the second pass for admitted `np.std` and `np.var` samples changes.
There is no change to the 65,536-row limit, eligibility, scope restoration,
nonfinite fallback, public call signature or resampling API. All arguments
outside those guards reach the same original Astropy routine. That path
can still allocate a large matrix or raise its original exceptions.

## Algorithm

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/jackknife.py)
builds the full delete-one array. The prior [Rust version](https://github.com/BowangLan/rastropy/blob/3101479c3d841a9a0bc617160906099b3e6989fa/rust/src/jackknife.rs)
stores just one shortened row and a buffer of squared differences.
Both compute variance in two passes with a separate mean per omission.

The [new loop](../../../rust/src/jackknife/lanes.rs) groups consecutive
deletions into a CPU register. It still performs n(n − 1) squared
differences. It visits each source slot in the same position in its row's
reduction tree and keeps each row in its own lane. It never subtracts
a squared mean from a mean square. That shortcut would change the
rounding, especially when most measurements are close to a large offset.

The default minimum is 512 input elements. AVX handles four rows at
a time. AVX-512F handles eight if supported at runtime and compiled
with Rust 1.89 or newer. CPU feature detection includes operating system
support. The original single-row implementation covers smaller samples
and machines lacking both instructions on the eligible runtime. Linear
auxiliary space and quadratic arithmetic bounds are unchanged.

## Proved in a model

[prove.py](prove.py) checks 11 arithmetic claims for each width and
one binary64 identity. Each Z3 query first requires satisfiable premises,
then requires an unsatisfiable negation. Unknown and timeout are failures.

* For m shortened slots and m + 1 source values, every deletion belongs
  to one group with start i divisible by width w and lane k in [0, w).
  Only lanes where i + k ≤ m can be copied back from the final group.
  Slot j reads j + 1 if j ≥ i + k, and j otherwise. This is in bounds
  even in the padding. It excludes the omitted item for each live lane.
  All lanes read j for j < i and j + 1 for j ≥ i + w − 1.
* Splitting a shortened row at 8 floor(m / 16) matches the original
  tree. The split is a multiple of both widths. The deletion group
  lies entirely to one side. When left, the right input starts one
  slot after the split. When right, the left prefix is unshifted and
  the new group start is i minus the split. Both children shrink.
  For m ≤ 128, full blocks of eight and the tail partition the leaf.
* Adding +0 to a finite binary64 value of positive sign, including +0,
  leaves its bit pattern unchanged under round-to-nearest ties-to-even.
  Each squared difference satisfies the sign condition, even if a
  negative difference underflows to zero when squared.

## Conditional equivalence argument

Assume the [original numerical contract](../development309/PROOF.md),
including the stock reduction tree, normal floating-point controls,
immutable valid input, enough memory for the reference and ordinary
unmodified dependencies. The original row sums and divisors determine
the mean in each lane. With at most 65,536 inputs of magnitude ≤ 10⁷⁰
the sum is far below overflow. Even a conservative bound of 10⁷⁶ on
the mean keeps every difference below 10⁷⁷ and every sum of squares
below 10¹⁶⁰. The measured builds use separate rounded subtractions,
multiplications and additions, with no reassociation or fast math.

For a leaf, the slot identities, sign lemma, eight ordered accumulators,
fixed pairwise additions and ordered scalar tail give exactly the same
binary64 values in each live lane as a materialized row. For larger m,
apply the split and the induction hypothesis to the two children. Add
their results in the original order. The division by m is unchanged.
No lane feeds any other lane. Register loads and stores take the exact
width of a local array even when the final output slice is shorter.
NumPy performs the final square root for standard deviation. The full
sample statistic, bias, error and interval calculation use unchanged code.

## Empirical checks and gaps

* [Rust tests](../../../rust/src/jackknife/lanes.rs) exercise each
  available ISA directly, including AVX on AVX-512 hosts, and compare
  all omission indices to materialized rows. Tests include split and
  tail boundaries, cancellation, large offsets and subnormal squares.
* [Python tests](../../../tests/test_jackknife.py) check byte order,
  striding, read-only input, thresholds, failure types and arguments,
  warnings, callbacks, input state and restoration. At 65,536 they check
  selected NumPy rows to avoid a dense 32 GiB allocation. Every deletion
  in the [survey protocol](METHOD.md) gets an independent NumPy check.
* The model establishes indexing and one arithmetic identity. The
  induction relies on matching NumPy's reduction implementation and
  strict IEEE instructions. These checks do not verify the compiler,
  all possible arrays, altered hardware controls, external mutation,
  allocation failures, timing of exceptions or floating-point status
  flags left behind for foreign code. Smaller resource use can avoid
  a memory failure that the reference would encounter.

Run the model with
`PYTHONPATH=. uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B docs/benchmarks/development359/prove.py`.
