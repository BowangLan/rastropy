# Coordinate assembly parity

## Contract

The comparison uses the unmodified Astropy 7.2.4 methods with NumPy 2.5.5.
See the [exact type, shape and value requirements](../../coordinate-batches.md#when-rust-is-used),
[Python admission code](../../../src/rastropy/coordinates/_batch.py),
[Rust collector](../../../rust/src/sky_batch.rs) and
[local class](../../../src/rastropy/coordinates/__init__.py). For the
original-class scope, type identity is part of the comparison. For the
alternate import, substitute the local SkyCoord subclass when comparing
constructors and NumPy results. The legacy helper produces an original
SkyCoord. Exact class names, module identity, import introspection and
pickle byte identity cannot be equated across these two interfaces.

Assume ordinary Astropy-constructed objects and fresh instances, valid
array storage with no concurrent writes, standard descriptors, units,
representations, coordinate graph and NumPy internals. Assume adequate
memory, no asynchronous exceptions, trace hooks, concurrent class editing
or overlapping independent scopes. The checks for changed methods and
unexpected attributes are defensive. They cannot authenticate every
private implementation detail. Forged dictionaries, private caches
inconsistent with their values, extension subclasses and unchecked
foreign pointers are outside the argument.

## What follows from the algorithm

The following is a conditional mathematical argument about the columns,
given successful extraction and the stated contract. No proof assistant
or exhaustive verifier has established equivalence of the Python programs.

Let the input sizes be n₀ through nₘ₋₁, counting a scalar as one. Let
sᵢ be the sum of sizes preceding item i. The loop begins with two empty
vectors. At step i the guard establishes that both component buffers have
length nᵢ, rank zero or one matching the frame, and the supported storage
and degree units. It checks nᵢ ≤ 16,000,000 − sᵢ before extending the
vectors. The accumulated length is therefore bounded and the next
subtraction is safe. On success each append copies the original float64
slice in order, without arithmetic. Induction gives exactly nᵢ consecutive
original bit patterns starting at sᵢ in each column. A failed check,
including rejection of the second component, discards the private prefix.
There is no partially populated public result. The GIL stays held during
collection. Rust uses checked PyO3 access and read-only NumPy borrows.

For an axis-zero concatenation those offsets are the defining index map.
For stack all input dimensions and lengths match. The C-order reshape
maps item i, position j to i × n₀ + j. Stacking scalars yields shape (m,).
This establishes index order and bitwise copy for the extracted arrays.
The output frame factory and Astropy's original constructors are separate
obligations. In particular, equality of the copied columns alone does
not imply identical metadata, flags, warning behavior or cache state.

## Obligations delegated to Astropy

* The ordinary [list parser](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sky_coordinate_parsers.py)
  constructs intermediate SkyCoords, checks frame equivalence and combines
  components. In the admitted ICRS and Galactic batches the frame classes
  are identical and have no frame attributes. There are no extra attributes,
  velocities, distances or conversions. Every stored direction already
  satisfies the default wrap and latitude constraints. The replacement
  feeds a single assembled frame through the original list parser. It
  reads each input SkyCoord's lazy info descriptor in order, including
  repeated objects. Correctness relies on discarded intermediates having
  no additional visible effects.
* The local deprecated helper invokes the pending-deprecation decorator
  before examining inputs. On success it passes two nonempty slices to
  the original helper body, preserving the multiple-input convention
  and representation-concatenation warning. Astropy owns the resulting
  representation and dimensionless distance. Warning categories, messages
  and order are tested. Call-site filenames and line numbers can differ.
* For [stack and concatenate](https://github.com/astropy/astropy/blob/v7.2.4/astropy/utils/shapes.py),
  the first object's shape factory creates the output. The replacement
  writes the two complete arrays and clears the frame cache. It assumes
  no externally visible side effects of per-item assignment beyond the
  copied values and final cache state. Both component units are degrees.
  Admission rejects negative zero longitudes on these paths.
* For ineligible input the original operation owns validation and errors.
  The guard checks types and inspects stored state before routing. Evidence
  covers selected exceptions, messages, warnings, input mutations and
  unsupported combinations. Error precedence under memory exhaustion or
  arbitrary Python callbacks remains unproven.
* The scope installs wrappers only when the expected class bindings are
  available. The context token, main-thread identity and current bindings
  must agree to accelerate an original object. Finalization restores
  methods still owned by the scope, including deletion of the temporary
  class attribute for the inherited NumPy handler. A foreign edit remains
  in place. Background threads can observe temporary method identities.
  A copied active context on the same thread can inherit scope access.

## Independent evidence

| Check | Observation and scope |
| --- | --- |
| [Live objects](../../../tests/test_sky_batch.py) and [workload smoke tests](../../../tests/test_sky_batch_benchmarks.py) | 112 tests passed. Cases include repeated objects, both frames, read-only storage, unequal blocks, poles, signed zeros, 31/32 boundary, malformed elements, hooks, metadata, disabled acceleration, nested and foreign scopes. Comparisons include input dictionaries, cache keys, type, unit, strides, base classes, flags, bytes, aliasing, mutation and selected pickle and text operations. |
| [Upstream driver](upstream.py) | 51 selected upstream tests passed in each interpreter. The same test names ran with coordinate imports substituted in the candidate copy. Each run deselected 426 and emitted an unknown marker warning. Some tests stay on Astropy. These are compatibility checks, with no native coverage inference. |
| [Randomized runner](differential.py) | 120 independent seeds, 221,378 positions, 40 cases per operation and both frames. Original class on both sides, one Rust dispatch required per candidate. Tested mixed cold and accessed info, read-only longitudes, subnormal values and boundaries. Method calls were warning-free. [The log](raw/differential.log) also records NumPy formatting warnings outside the measured calls while inspecting wrap angles. |
| [Rust suite](raw/rust.log) | 149 tests passed, including boundary and invalid-slice checks. |
| [Independent auditor](verify.py) | Reconstructs positions, field membership and target ranking. Checks producer-reported layouts, timing events, route evidence, identity digests, package bytes and results. It does not import the benchmark harness or Rastropy. [50 challenges](test_verify.py) exercise altered metadata, ownership, bytes, order, selected rows, roles, warnings and thresholds. |
| [Whole wheel suite](raw/full.log) | 11,510 passed, 389 subtests passed, one failed. Strict verification reports failure. |

The [initial tests](raw/initial.log) exposed a real negative-zero mismatch
and mistakes in the test observer and distance fixture. The [second run](raw/second.log)
expected acceleration on a now excluded negative-zero input. The corrected
thread test uses positive zero, with separate negative-zero delegation cases.
A [benchmark test](raw/batch.log) supplied an unknown tier and failed before
reaching the domain check. The final test uses a valid, unsupported tier.
The [final run](raw/batchfinal.log) includes these corrections. The earlier
probe and cost logs are exploratory and supply no performance verdicts.

## Unresolved observations

**Partly initialized output.** Astropy initializes empty result storage and
assigns one input at a time. Longitude assignment can call
[wrap logic](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/core.py)
on the *entire* buffer. A remaining out-of-range value can trigger arithmetic
on an already assigned −0.0, changing its sign. The [controlled test](scratch.py)
passes explicit output arrays to unmodified Astropy. With zero-filled storage
the sign survives. With a tail of −1 it changes. An infinite tail can warn
during floor division and can raise when warnings are promoted. The
[24 observations](raw/scratch.json) demonstrate dependence on unused storage.
Explicit output arrays always delegate. These tests illustrate a mechanism.
They do not identify the actual memory contents of the failed ZTF run.

The [ZTF NumPy gate](raw/ztf-file.jsonl) saw two invalid-subtraction
warnings in the first reference call and none in the second. All four
numeric outputs agreed. Time samples were never collected. Native bulk
copies can avoid such warnings. Complete warning, warning-as-error and
floating-point status equivalence for these NumPy operations remains open.
Use the reference backend when those observables matter.

**Ambient state.** The [pipeline test](../../../tests/test_guard_ambient.py)
failed at line 91 comparing complete state images. The first difference was
byte 22. [Additional trials](ambient.py) used the same fixture and installed
wheel. Across 768 attempts per mode, 5 guard calls, 2 empty controls and 73
integer loops changed the stored x87 history fields. One loop trial also
failed to seed the required initial state. All 768 explicit restoration
controls agreed. The [raw records](raw/ambient.json) retain every
observation including setup failure. The [prior C experiment](../development222/fenv_control.c)
also observed changes without Python. These controls do not rule out a
library contribution. No byte was masked in the failing test. The test
belongs to the time-series pipeline, outside the new coordinate route.

The checks establish evidence for specific pinned inputs and binaries.
Timing files preserve flattened numeric results and layout observations.
Reloading them cannot reconstruct live aliasing, process state or every
object in a user program. General equivalence and full workflow coverage
remain unproven.
