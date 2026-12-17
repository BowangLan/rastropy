# What the ensemble checks establish

The comparison boundary is the stock `emcee.EnsembleSampler.compute_log_prob`
call and the sampler that consumes it. The [Python adapter](../../../src/rastropy/_lens_ensembles.py)
replaces this method within a scope. It returns a new float64 score
vector in input order and `None` for blobs. Proposals, the move algorithm,
accepted flags and the backend still use emcee. The
[Rust code](../../../rust/src/lens_ensemble.rs) has no RNG.

## Admission and assumptions

* The tested platform is Linux x86-64 and CPython 3.12 with Astropy
  7.2.4, emcee 3.1.6, hierArc 1.1.2 and lenstronomy 1.14.0.
  The NumPy/SciPy pairs tested are 2.4.6/1.17.1 and 2.5.5/1.18.1.
  The timed study uses the first pair. Assume standard package builds,
  binary64 round to nearest, masked exceptions, gradual underflow,
  standard NumPy error handling and default units.
* Use the synchronous main thread, the standard sampler and its
  unnamed map interface with no external pool, vectorization, extra
  arguments or keyword options. The callback must be the ordinary
  bound hierArc FLCDM likelihood. Assume valid, unmodified instances,
  methods and module bindings from the pinned packages. Identity and
  source checks guard common overrides. They cannot certify all
  changes to Python objects, private dictionaries or native libraries.
* The proposals are a C-contiguous, aligned, native float64 ndarray
  of shape `(n, 2)` with 1 ≤ n ≤ 1024 and finite entries. Bounds
  are two plain lists of two ordinary numbers within ±10⁹.
  Membership is inclusive. Out-of-bounds rows get −∞. A batch
  with no in-bounds rows is delegated. For Rust, each in-bounds
  H₀ is in [1, 200] and each Ωₘ in [0, 1].
* Use 1–32 independent non-interpolated `DdtDdKDE` likelihoods,
  no priors, extra likelihoods, nuisance sampling or fixed parameter
  overrides. The cosmology itself uses 16–4095 **interpolation**
  intervals. The positive source redshift exceeds the positive
  deflector redshift. Both and the positive magnitude anchor lie
  in the grid ending at z ≤ 12. Rounded gaps must be in [10⁻⁹, 0.25].
  The [distance conditions](../development295/PROOF.md) apply as well.
* Use standard SciPy Gaussian KDEs with writable aligned binary64
  arrays in their original layouts. Each has 128 through 2²²
  samples and at most 2²⁸ sample–proposal pairs after filtering.
  Sample magnitudes are at most 10¹². The Cholesky diagonal lies
  within [10⁻¹², 10¹²], with lower off-diagonal magnitude at most
  10¹² and zero upper entry. Live weights lie in [0, 1].
  Whitened magnitudes must be at most 10⁶⁰. Every returned density
  must be positive and normal. A zero or subnormal density sends
  the complete batch to the original method.
* Assume exclusive use during a call. No concurrent writes, callbacks,
  competing global RNG draws or changes of floating-point environment.
  The native kernel retains the GIL through worker joins. The GIL
  cannot prevent another native thread from writing an array.

## Conditional proofs

The [executable model](prove.py) enumerates every legal batch length
and worker count. It checks that the concatenation of all row ranges
is exactly `range(n)` and that the number of chunks fits the completion
array. The last range may be short. The Rust implementation uses
`chunks_mut` to obtain disjoint slices, runs the first on the caller,
and joins the others before checking all completion flags. No lens
sum or individual density reduction is split across threads.

Z3 first requires satisfiable assumptions for each obligation. It then
requires the negation of the conclusion to be unsatisfiable.

1. Grid width is at most 4096 + 4 × 32 doubles. All live grid,
   proposal and redshift offsets are in bounds. The product used
   before checking the work cap can reach 2³², hence the explicit
   64-bit platform assumption. At most 65,536 scalar draws are needed.
2. With unit post-Newtonian parameter and mass sheet, zero convergence
   and unit anisotropy, the distance corrections multiply and divide
   by one or double then halve. The [distance range argument](../development295/prove.py)
   and the 10⁻⁵ clamp put both positive values safely inside
   [10⁻⁶, 10³²]. Their biased exponents are in 2–2044.
   The bit-vector checks split each binary64 operation into a lemma
   over all fractions and the allowed exponents. Multiplication or
   division by one preserves all bits. Doubling adds one to the
   exponent and halving subtracts one with unchanged fraction.
3. At the start of a proposal with `r` earlier in-bounds rows and
   `m` lenses, the reference has made `2*r*m` normal calls, starting
   from zero. The prefix lemma advances this count by `2*m` exactly
   when the row is in bounds. Boolean indexing preserves relative
   order. At lens `j` in packed row `r` the pair starts at
   `2*(r*m+j)`. The two scalar calls use the original RNG, argument
   values and order, including when the normal cache is populated.
   Under the assumptions above nothing else reads this state between
   calls. Applying the same deterministic transitions after the
   numerical work therefore gives the same terminal state. The proof
   counts calls. It does not model the generator internally.
4. Start each sum at zero. Given identical inputs to a pure
   per-lens score function and identical partial sum bits, applying
   the same binary64 addition yields equal next bits. This induction
   uses no associativity. Each column is added in the original lens
   order. The maximum magnitude of the logarithm of a positive
   normal double is below 710, so 32 additions cannot overflow.

## What still rests on implementation behavior

The numerical proof assumes equality of grid, prediction and density
words. The code uses the earlier [integral and interpolation](../development281/PROOF.md),
[prediction](../development295/PROOF.md) and [ordered density](../development289/PROOF.md)
kernels. It solves each two-component query separately with the same
LAPACK routine and calls `np.log` on one element at a time. A batched
LAPACK solve or longer logarithm loop could change rounding. The
four-slot cache stores only transformed sample sets of at most 65,536
rows. The identity is a lookup hint. Both the factor and every sample
byte must still match. Each evaluation reads the live weights again.

The stock implementation constructs transient Astropy models and
calculates a magnitude that this likelihood ignores. The accelerated
path omits those objects and the unused scalar logarithms. The audit
recomputes that magnitude from the two native luminosities. This
checks the arguments to the physical prediction without claiming
that an unused operation took place during timing.

The [tests](../../../tests/test_lens_ensembles.py) compare bytes,
layout, writable flags, exceptions, warnings, draw state, a resumed
chain and method restoration. They cover cached Gaussian state,
live aliases, eviction, overrides, rejected bounds, singular factors,
density underflow, thread contexts and both sides of several limits.
The 1,024-row repeated fixture uses eight direct stock scores plus
an independent replay of the remaining scalar draws. Other differential
fixtures call stock on the entire input. The [protocol](METHOD.md)
separates full numerical and move traces in audit visits from the
observations checked in every timed process.

Every ordinary decline occurs before the first RNG mutation. The
original method then owns the result, warnings and failures. Invalid
worker counts raise `ValueError` on scope entry. Exit restores the
binding unless a different owner replaced it. References acquired
before scope entry can bypass the acceleration.

No result here proves machine-code equivalence, exhaustive detection
of altered dependencies, identical rounding across CPU libraries,
or equality of hidden cache state and transient allocations. Method
identity during the scope, profiling hooks, traceback line numbers,
CPU status flags, resource failures, concurrent use, signals and
asynchronous interrupts are outside the claim.
