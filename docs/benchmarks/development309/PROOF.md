# Jackknife parity and open obligations

## Contract

Compare [Astropy's routine](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/jackknife.py)
with the [Rastropy wrapper](../../../src/rastropy/stats/jackknife.py) and
[Rust row reductions](../../../rust/src/jackknife.rs). Keep the inputs,
the ordering of omissions, the original statistic and the public result
type, value, bias, standard error and confidence interval. No output
tolerance is used. `jackknife_resampling` itself still constructs the
actual table on request.

Assume a stock Linux x86-64 build of Astropy 7.2.4 and NumPy 2.5.5,
normal floating-point controls (nearest rounding with gradual underflow),
NumPy's default error policy and buffer size, ordinary valid storage, no
concurrent mutation, standard unmodified dependencies and enough memory.
The measured environment uses Python 3.12.16 and SciPy 1.18.1.
The comparison assumes the reference could allocate its resampling table.
Avoiding out-of-memory failures is an intentional resource difference.

* Exact 1D ndarray, two or more real measurements, standard integer
  dtypes through 64 bits or float32/float64, no dtype metadata. Strides,
  read-only storage, byte order and alignment can differ. The full
  statistic sees the original array. The temporary values have native
  float64 dtype, as in the reference resamples. The input is never written.
* Exact `np.sum`, `np.mean`, `np.average` or `np.median` up to 2²⁴ rows.
  Magnitudes must be finite and at most 10¹⁰⁰, or 10²⁹ for float32.
  For `np.var` and `np.std` use at most 65,536 rows and bounds of 10⁷⁰
  or 10¹⁴ for float32. These conservative caps keep the row reductions
  and subsequent squares in range. The original integer sum retains
  NumPy's possible integer wraparound.
* Confidence level is a Python float, NumPy float32 or float64 strictly
  between zero and one. Other arguments pass through the original
  routine. A callback can observe row views, call order and exceptions
  and therefore always receives the original Astropy matrix.
* The standard imports `rastropy.stats` and `rastropy.stats.jackknife`
  expose the same wrapper. The scoped interface temporarily changes
  both Astropy module bindings in a synchronous main-thread region.
  Saved original references remain original. Captured scoped wrappers
  delegate after exit or in another thread. Nested scopes retain their
  outer owner, and cleanup restores only bindings it still owns.

Delegation can still allocate 8 n (n − 1) bytes before evaluating a
statistic. In particular, do not try an unqualified large call to
discover which path runs. Masked arrays and subclasses retain the
installed reference behavior, including any issues with lost masks.

## Proved model properties

[prove.py](prove.py) asks Z3 to prove 16 integer or real arithmetic
lemmas. Each requires satisfiable premises and an unsatisfiable negated
claim. These are facts about indices and sorted ranks. The following
induction connects the model to the code under additional assumptions.

**Deletion.** Let n be the input length and m = n − 1. The jth slot
of row i comes from j when j < i and j + 1 otherwise. This stays in
bounds and never references i. Moving from omission i to i + 1 changes
only slot i, which is overwritten with x[i]. This constructs every leaf
and every second-pass variance row from the same invariant.

**Sums.** Consider a reduction of m slots backed by m + 1 consecutive
input values. Compute the first m omissions. When m ≤ 128, start with
the shifted suffix and advance the omission as above. Otherwise split
at l = 8 floor(m/16), the [NumPy pairwise split](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/loops_utils.h.src).
For i < l, the left subtree has omission i in its first l + 1 source
values and the right subtree is always x[l + 1:]. For i ≥ l, the left
subtree is always x[:l] and the right subtree omits i − l from x[l:].
Each child is shorter, the two ranges cover all m requested deletions
exactly once and their input windows overlap at l. Thus recursively
adding each fixed sibling gives the same reduction tree for each
deletion. The last omission n − 1 is the plain prefix x[:m].

The numerical conclusion assumes the actual NumPy reduction uses that
tree, including its eight accumulators and tail in small leaves, that
both builds round each operation identically, and that finite addition
is commutative. The outer positive zero is retained. For the mean and
unweighted average, divide the resulting float64 sums by m. Computing
a whole-array sum and subtracting x[i] could reorder cancellation.

**Medians.** Choose any sorted rank for an omitted tied value. If equal
to the central element, choose rank k = floor(n/2). In an even sample
of length 2k, the remaining median is original rank k after a deletion
below k, and k − 1 otherwise. In an odd sample of length 2k + 1,
the surviving middle ranks are (k, k + 1), (k − 1, k + 1) or
(k − 1, k) for deletions below, at or above k. Selection plus two scans
supplies the required values. NumPy averages one or two elements.
Normalize the sum's signed zero before division, so a very small negative
sum can still round to negative zero on division. Equal signed zeros
are interchangeable for that mean. This reasoning assumes correct
standard-library order selection.

**Variance.** The second pass forms each squared deviation from that
row's rounded mean. It reduces the squares with the same tree and divides
by m, the default population denominator. `np.std` takes the NumPy
square root afterward. This follows [NumPy's two passes](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/_methods.py).
The cost stays quadratic in time. The resample sums need O(n log n)
time, median selection O(n), and all six paths use O(n) temporary space.
The workspace lemma covers only Rust's output and two reusable variance
buffers. Python arrays, NumPy temporaries and allocator overhead are extra.

## Evidence and limitations

* The [differential tests](../../../tests/test_jackknife.py) compare
  original and scoped imports, invalid inputs, warnings, error arguments,
  callback effects, restored bindings, unchanged input, output flags and
  exact bytes. Cases include odd and even lengths, rounding-sensitive
  cancellation, unaligned arrays, integer conversion, signed zeros,
  subnormals and splitting boundaries. [Buffer tests](../../../tests/test_native_buffers.py)
  directly exercise the private rejection of unaligned storage.
* A replay of the [astroML standard deviation example](https://www.astroml.org/astroML-notebooks/chapter4/astroml_chapter4_Confidence_estimates.html)
  uses 1,000 standard normal values from a private legacy NumPy
  generator with seed zero. The published estimate 0.9877692831445253
  matched. The lesson prints a standard error of 0.021862029271295866.
  Both installed Astropy and Rastropy returned 0.02186202927129588,
  four adjacent binary64 steps higher. The reason for the historical
  discrepancy is unknown. Tests compare all outputs to the installed
  reference and check for unchanged measurement bytes and random state.
* [Qualification](qualify.py) enumerates the 3,276 arrays of length 2–7
  over {−1, 0, 1}. Every omission of every array is checked for sum,
  median and variance against a dense Astropy matrix. The [record](qualification.json)
  contains 63,963 such comparisons. This finite enumeration covers
  leaves only. The separate Rust tests exercise recursive splits.
* At 2²⁴ observations, the public mean and median calls use a balanced
  alternating ±1 sample and an analytical oracle. At 65,536, ten
  variance rows are independently recomputed with NumPy. Just above
  each ceiling, check the dispatch predicate and private error instead
  of constructing the dense table. On the unbinned survey check selected
  leave-one-out sums and medians via `np.delete`. Only the [binned
  survey](METHOD.md) runs the complete original reference at each size.

The solver does not verify compiled code, NumPy's machine instructions,
the entire floating-point domain, SciPy's inverse error function or all
exceptions and side effects. The scope is visible through introspection.
Imports, exceptional allocations, logging, tracing, warning locations
and monkeypatches outside the guards can be observable. The pinned
version checks cannot certify an alternative wheel built with different
compiler flags. Full state equivalence remains open.
