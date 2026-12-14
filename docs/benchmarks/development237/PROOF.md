# What has been established for Lomb–Scargle searches

## Contract

The oracle is unmodified Astropy 7.2.4, NumPy 2.5.5 and CPython
3.12.16 on this little-endian x86-64 Linux runtime. Lightkurve 2.6.0
is the downstream consumer. See [eligibility](../../lomb-scargle.md)
and the [Python](../../../src/rastropy/_lomb_scargle.py) and
[Rust](../../../rust/src/lomb_scargle.rs) implementations.

For admitted calls require the same visible frequency, period and
power values, shapes, quantity units, input state, warnings, exceptions
and subsequent model results. The public frequency check, shape
restoration, units, time origin, automatic method choice and construction
of scientific objects stay in Astropy. Only two internal calls can
change during a scope. Ineligible work delegates. Matching the
chosen FFT algorithm is a different obligation from solving its
underlying least squares problem exactly.

## Mathematical obligations

The [solver](proof.py) verifies satisfiable premises and then asks
for counterexamples. All [37 checks](raw/proof.json) returned unsat.

1. For k harmonics the weight rows are C₀, S₁, C₁ through S₂ₖ, C₂ₖ.
   The signal-weighted rows start at 4k + 1 and end at 6k + 1.
   Omitting the bias skips C₀ in each basis. For k from 1 through 8,
   the row expressions are in range, the right-hand side selects
   the final fit-width rows and interchanging the two factors leaves
   the signed sine difference index unchanged.
2. Every valid frequency index has the modeled quotient and remainder
   for its block. Matrix element counts meet the native and adapter
   limits for every admitted width. The largest allocation includes
   scratch space for more than just these matrices.
3. The four-point stencil starts at the clipped integer part minus
   two. For every in-range noninteger coordinate the four cells are
   in bounds and denominators are nonzero. In real arithmetic the
   factored form equals the Lagrange basis at nodes 0, 1, 2 and 3.
   Its zeroth through third moments reproduce the corresponding
   powers of the coordinate.

The normal equations use the trigonometric product identities.
Twice the product of two cosines equals the cosine of their
difference plus the cosine of their sum. The sine-sine product
uses the same terms with subtraction. Twice sine times cosine equals
the sine of the sum plus the sine of the signed difference, with
the sine index first. Summing these identities with the same weights
gives the matrix entries. Symmetry allows one triangle to be copied.
This argument and the solver results concern expressions and layout.
No solver checks the compiler, NumPy complex arithmetic, floating-point
associativity, FFT, LAPACK, Python dispatch or exception equivalence.

## Empirical evidence

* [Rust tests](raw/rust.log) compare the assembled products with
  trigonometric evaluations, check split batches and verify repeated
  grid hits. The grid scatters integer hits first, then applies offsets
  3, 2, 1, 0 in input order, matching repeated-index additions. For
  complex128 the scaled numerator multiplies by a reciprocal. This
  operation order matters for byte parity.
* [Differential tests](../../../tests/test_lomb_scargle.py) compare
  every returned byte and relevant state before and after public
  calls. They exercise explicit and automatic methods, unitful and
  absolute times, normalization, all eight matrix orders, fitted and
  fixed means, model parameters, duplicate and adjacent times, signed
  zero, irregular grids, empty and invalid inputs, disabled backends,
  worker threads, nested scopes and exceptions. The
  [first routing assertions](raw/focus-initial.log) assumed three grid
  calls in every single-harmonic fit. Without a fitted mean Astropy
  uses two. Adjusting that assertion left the numerical checks unchanged.
* The [stress run](raw/stress.json) includes 80 searches with
  nearly singular, nonfinite, extreme and duplicated inputs. Eight
  exceptions and 18 warning-producing cases matched. The maximum
  8,388,608-cell complex grid was compared bytewise using 1,048,576
  samples. The eight upper bounds on solve sizes were checked using
  admission and a final single-bin matrix, without claiming exhaustive
  periodograms at every limit.
* The [two modes](raw/upstream.log) ran the same Astropy tests including
  statistical routines. The [Kepler reference](raw/reference.jsonl)
  was produced in a process where Rastropy was never imported. The
  [wheel comparison](raw/gate.jsonl) and [timing records](raw/measure.jsonl)
  check the same saved observations. Complete array comparisons in
  these journals assume SHA-256 collision resistance. Route counts
  are captured in warmups, outside the timed samples.
* The [ZTF check](survey.py) compares both modes in the same interpreter.
  The two-harmonic fit must run natively for each object. The longer
  curves must also route six grid constructions to Rust. Power,
  selected index, subsequent model values and parameters, warning
  records and input bytes are compared directly. The [saved rows](raw/survey.json)
  contain object row, object ID, retained epochs, peak index, warning
  count, input hash and combined output hash.

## Independent numerical check

[Direct fits](direct.py) rebuild the observed frequency grids from the
time spans and check for masked samples. At each reported peak and
its two adjacent bins, solve a sine/cosine model with a constant by
SVD using double precision. Compare explained weighted residual power
for Astropy and the corresponding unweighted amplitude for Lightkurve.
All 12 peak indices were local maxima of those three direct fits.
The largest [relative difference](raw/direct.json) at the peak was
3.735 × 10⁻⁵. The FFT approximation and single-precision input
operations can both contribute. This check does not bound error
elsewhere or establish global maxima, periods of astrophysical origin
or false-alarm significance.

## Unresolved gaps

The scalar and batched NumPy solve and dot-product paths matched on
the tested builds. A different BLAS, instruction set or rounding mode
could change the final bits. The complex division path also depends
on NumPy's arithmetic. Results for all nearly singular systems, NaN
payloads, callback behavior, concurrent writers and numerical warning
environments have no universal proof. Require valid arrays, unchanged
third-party bindings, ordinary floating environment and sufficient
memory. Temporary patch identity, memory allocation, traceback frames
and performance are outside the value contract. A caller retaining an
internal wrapper after exit will delegate to its original implementation.
