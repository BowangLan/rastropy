# What is established for table coordinates

The reference is Astropy 7.2.4 with NumPy 2.5.5 on CPython 3.12.16.
The [public usage guide](../../coordinate-batches.md#table-and-fits-columns)
describes both interfaces. The [constructor](../../../src/rastropy/coordinates/_batch.py)
and [Rust validator](../../../rust/src/sky_batch.rs) retain the genuine
frame, angular classes and representation. The local import returns a
SkyCoord subclass, with different exact class, pickle identity and possible
downstream type dispatch. Use the opt-in scope when the original class matters.

## Machine-checked claims

[prove.py](prove.py) encodes one arbitrary bit vector of width 32 or 64.
It decodes the logical word as an IEEE floating-point value and compares
the range conditions to the unsigned integer predicates in the Rust
implementation. For each width and storage byte order it asks Z3 for a
counterexample to each of three statements.

1. Reading bytes as a host word and swapping once if needed yields the
   original logical bit vector.
2. The integer longitude predicate equals `x >= 0 and x < 360`, including
   negative zero. It accepts encodings below the positive 360 word and
   the isolated sign bit.
3. The integer latitude predicate equals `x >= -90 and x <= 90`. Its
   comparison clears the sign bit and allows the magnitude of 90.

The [solver results](proof.json) record twelve unsatisfiable queries.
There are no constraints on the input bit vector. Infinity and every NaN
payload are outside both ranges. Both endpoints are exactly representable.
Eight control queries obtain counterexamples for losing negative zero,
excluding the pole, including 360 and omitting byte reversal. This proves
the stated formula equivalences in the model. The translation of Rust into
the formulas, NumPy's buffers, the compiled machine code and Astropy's
constructor are outside the solver.

For a correct sequence of reads, a reduction that starts true and ANDs
each check is true exactly when the corresponding predicate holds for
every element. This follows by induction on prefix length. A short-circuit
after a failure has the same Boolean result. The native function never
normalizes, rounds or reorders values.

## Buffer and state obligations

* Two matching float32 or float64 components, with the same byte order,
  have equal shapes of rank at most two and 1 through 16,000,000 elements.
  The descriptors may be distinct equivalent objects. Reject dtype metadata,
  unaligned addresses and unsupported layouts. The packed path requires
  one-dimensional, positive, whole-element strides. As usual, assume valid
  backing stores, truthful strides, sufficient memory and no concurrent
  mutation, including through aliases or external memory maps.
* For a dense buffer, a same-width unsigned view points at exactly the
  original bytes. The native check uses the dtype byte-order flag. For a
  strided column with element size `w` and byte stride `s`, the candidate
  copies the element at `base + i*s` to `owned + i*w` for each index `i`.
  This requires NumPy's same-dtype copy with `casting="no"` to preserve
  every byte. It validates those contiguous owned bytes. Every rejected
  temporary stays private. The original pair, including its units and
  metadata, remains available for the ordinary constructor.
* The original [first wheel](initial/METRICS.md) checked interleaved
  fields in Rust before gathering them. The revised wheel gathers each
  field only once. For a fresh packed longitude, the empty finalizer
  installs a default wrap angle. The builder removes that temporary
  attribute before applying the actual finalizer. This preserves dictionary
  order. Input inspection and rejected packed copies must leave the unit
  normalization cache and lazy descriptors unchanged.
* Both components must be ordinary Astropy Columns. Unitless columns need
  an explicit degree unit. Implicit units require degree columns. No
  indexes, masks, custom subclasses, extra instance state, callbacks or
  changed descriptors are admitted. Optional name, description and format
  values are plain strings. Metadata is a plain dictionary with string
  keys. Allowed leaves are None, str, bytes, bool, int and float. Plain
  dict, list and tuple containers have at most 32 members at each of up to
  four container levels. These guards keep user-defined copy hooks out of
  the optimized sequence.
* Angle prototypes receive the real Column and angular view finalizers.
  These preserve the distinction between a materialized `info` object and
  a name stored on a column without one. Dense output angles get independent
  copies. Packed angles receive the original finalizer with the same
  prototype. The representation owns each angle and has no differentials.
  Frame creation uses Astropy and populates its representation cache. Tests
  compare cache keys, identity, shape, array flags, attribute order, info
  parent links, normalized units and effects on subsequent reads.
* Positional and named components have unambiguous binding. Empty ICRS
  and Galactic instances must have the default representation, no data
  and the shared default representation mapping. Astropy continues to
  resolve table field names and report ambiguous matches. The original
  parser receives rejected values, including wraparound, invalid latitude,
  nonfinite values and mixed units. Unchanged delegation requires the
  preceding guard checks to have no observable side effects.
* Assume standard unmodified classes, descriptors, unit registry, coordinate
  graph, private caches and NumPy error configuration. The scope assumes
  main-thread use with no competing patches, tracing, asynchronous
  interruption or other threads relying on class attributes during entry
  and exit. Guard checks detect specific changes, with no guarantee for
  arbitrarily modified internal state.

## Empirical evidence

| Evidence | Checks | Limits |
| --- | --- | --- |
| [Column cases](../../../tests/test_sky_table_columns.py) | 418 tests covering local and scoped construction, frame selection, values, independent storage, mutation, metadata, signed zero, subnormals, poles, failures, cache state and warnings | Finite combinations of valid and rejected inputs |
| [Randomized comparison](differential.py) | 512 fresh pairs of runs, 1,978,666 coordinate pairs, 384 native cases and 128 delegated cases. Record widths range from 2 to 12 words | Deterministic sampling. Hashes of the observed states are receipts for the live equality assertions |
| [Limits](limits.py) | Big-endian interleaved fields at 16,000,000 rows, one above and an invalid last latitude at the limit. Both precisions agree on bytes or exact exception text and cache counters | Six large cases, plus two empty scope checks |
| [Installed Astropy tests](final_upstream.py) | Same 51 tests pass in both processes. 426 deselected per process. The alternate run rewrites imports in three test modules | This selection tests compatibility. It does not establish that a Rust path ran in each test |
| [Gammapy](hess.py) and [timed driver](observed.py) | Every reference, duplicate and candidate result is checked against its gate. Four public FITS files retain fields, masks and metadata | The independent reader only understands the four pinned EVENTS layouts |
| [Independent audit](verify.py) and [mutation tests](test_verify.py) | Decode fixed columns, recompute sky selections, regenerate fixtures, validate complete output arrays, rederive intervals and reject altered evidence | Stored output bytes cover gate evaluations. The generic timing harness records durations without saving each timed value |

The independent angular calculation uses Cartesian dot products for both
cone tests. Every membership bit agrees. For the pointing offsets it uses
the FITS header and the half-angle formula in float64. Maximum absolute
error versus the common Astropy and Rastropy output is about
3.393 × 10⁻⁶ degrees. The independent cross-check allows 2 × 10⁻⁵ degrees
because native FITS event directions are float32. Direct reference and
candidate comparisons require identical output bytes, including for offsets.

## Open obligations and diagnostic failures

The initial field-name check in the limit driver expected a name to be
transferred from a bare Column before its lazy `info` descriptor existed.
The [first driver](limits-before-info.py.txt) failed on the reference itself.
The corrected named case explicitly accesses `info` on both columns.
The randomized cases cover both lazy states. The first randomized driver
called a disabled Quantity byte method. It now takes bytes from the array
view. These were harness failures before the completed comparisons.
Earlier development also caught a missed default-frame dispatch and a
missing test import. Preliminary logs and the slower initial wheel remain
in [initial/raw](initial/raw) and [raw](raw).

There is no proof of all Python-visible behaviors. In particular, allocation
failure timing, arbitrary callbacks and cycles, instrumented execution,
tracebacks, mutation during calls, concurrent scope changes and power-loss
durability are outside these checks. Platform coverage is Linux x86-64.
The pinned numerical stack and selected downstream release do not validate
other versions. FITS reading, angular cuts, custom frames and the entire
Gammapy analysis each require separate evidence. The narrower claims above
do not establish equivalence of a full science recipe.
