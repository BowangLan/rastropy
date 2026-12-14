# What the stacking checks establish

## Observable behavior and assumptions

The reference was Astropy 7.2.4 on little-endian Linux x86-64 with
CPython 3.12.16 and NumPy 2.5.5. Gammapy 2.2 exercises an original
alias imported before entering the context. See the
[eligibility criteria](../../stacking.md). Assume standard unmodified
classes, strategies and allocators, valid arrays and private time storage,
enough memory, and stable inputs throughout the call. This includes
objects shared with other threads or external FITS mappings. The context
temporarily replaces one internal Astropy function. That binding is
visible to introspection. The public wrapper preserves its signature
and has a separate identity for import and pickle.

Astropy validates public arguments, returns a lone input unchanged,
prepares the tables, merges table metadata and supplies the failure
behavior for declined cases. Compare the type and message of supported
failures as well as the types of the cause and context. On success,
require column ordering, shape, type character, strides, flags, data
bytes, units, names, descriptions, metadata, parent links and selected
cache state to match. Check source state and the effect of subsequent
edits. Capture warning category, message and source location in the
[differential tests](../../../tests/test_vstack.py).

## Proven index properties

Let each piece of a column contain n bytes following p bytes already
copied. A checked sum bounds the contribution of all pieces by 2²⁹
bytes. Starting at zero, each copy writes [p, p+n) and advances the
offset to p+n. This gives contiguous, disjoint coverage by induction,
including empty pieces. The same argument applied to row counts
establishes that input row i follows all rows of earlier pieces, in
input order. Zero-width cells do not contribute bytes. Their row
count is supplied separately.

For a native chunk, local byte offset i maps to i. For a reversed
chunk with component width w the destination within that chunk is
`w * floor(i / w) + w - 1 - (i mod w)`. This is its own inverse.
It preserves the quotient by w, hence the real and imaginary lanes
stay separate for complex numbers. Each source chunk is checked for
complete elements, including both lanes. The sign, exponent, fraction
and NaN payload bits require no floating-point arithmetic. The same
prefix argument holds independently for each part of a Julian date.

The [Z3 model](proof.py) checks domain satisfiability and the negation
of [45 obligations](raw/proof.json). All negations are unsatisfiable
in the model. Twelve queries added here cover chunk separation, lane
identity and bounds when the order is chosen independently on each
side of a boundary, for widths 1, 2, 4 and 8. These are theorems about
integer index arithmetic. There is no machine-checked refinement from
the model to compiled Rust, ndarray layout or Python semantics.

## Storage and state checks

* The [Rust binding](../../../rust/src/stack.rs) accepts only numeric
  type codes, verifies shape products and byte counts, allocates a
  NumPy owner and fills its temporary byte view. It borrows the source
  and destination only after the NumPy calls, checks the live slice
  lengths again and never accepts a caller-provided destination. Rust
  tests check an independent XOR formula and adjacent sentinel bytes
  for each aligned cut in a 256-byte input.
* The [adapter](../../../src/rastropy/table/_stack.py) hands a fresh
  owning array to the table for ordinary metadata. Unit labels on plain
  Tables are attached after insertion. This avoids both a payload copy
  and an extra view in the output's base chain. Tests capture the actual
  ndarray returned by Rust and require identity with the column's base.
  The metadata shortcut materializes each input's metadata and requires
  an identical unit object, empty ordinary dictionaries, no display
  format or description, and standard enabled merge strategies. Richer
  cases use the upstream attribute merge. Nonempty metadata and
  descriptions retain the Column copying step. QTable Quantity values
  delegate. A unit label alone does not numerically convert data.
* For times, a zero-length Astropy template establishes metadata and
  display settings. Reading each input at its own scale reproduces the
  reference scale cache. The two packed arrays replace the template's
  private storage before the table copies it. Tests cover cache entries,
  mutations after stacking, leap seconds, incompatible locations,
  invalid options and conflicts under each policy.
* The [encoding check](word_patterns.py) enumerates every legal boolean,
  every signed and unsigned 8- and 16-bit pattern, and every binary16
  pattern, with both input orders and read-only buffers. It compares
  both APIs to a byte sequence built with Python integer encodings.
  The [record](raw/encodings.json) is checked independently using
  NumPy integer sequences. This covers those scalar encodings in a
  particular layout. Larger formats use deterministic samples. There
  is no exhaustive claim for combinations of layouts and arguments.
* [Fermi](../../../benchmarks/fermi_stack.py) checks every timed and
  warmup result against an independent stock process, including input
  hashes, output layout, flags, warning records, log messages, selected
  rows and both time components. An [independent check](oracle.py)
  reads FITS offsets directly and selects by energy in MeV, using a
  separate TimeDelta construction and an elapsed-time calculation.
  [H.E.S.S.](hess.py) checks successive table replacement, preservation
  of event metadata, angular separations, selections and later changes
  to a position and time. The [ZTF study](survey.py) hashes input
  chunks and checks the entire output against those hashes. These
  comparisons assume SHA-256 collision resistance.
* [Boundary checks](raw/boundaries.json) exercise each inclusive limit
  independently. Declined cases and malformed buffer arguments are
  exercised by the Python and Rust suites. The [journal tests](test_verify.py)
  deliberately change trial order, metadata, one output digest bit,
  dispatch, identity, timing and completion markers.

## Open obligations

No whole-API equivalence proof follows from these checks. Unobserved
warning ordering, custom metadata callbacks, unusual units, concurrent
mutation, invalid private state, resource exhaustion and changes to
dependency internals can invalidate assumptions. Stack frames, object
identities and temporary allocations can differ. Static import coverage,
observed dispatch and end-to-end project speed are separate quantities.

## Open failure in the time-series guard

The [full suite](raw/complete.log) reports a real failed assertion in
`test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno[pipeline]`.
The first differing byte was offset 22 of the native state key, in the
x87 history region. The test is unchanged and calls the time-series
guard. It does not stack tables. All 19 [isolated tests](raw/ambient.log)
passed before the full run finished. The earlier
[guard-cleanup case](../development238/REPORT.md) involved a different
assertion in the same test module.

We repeated the [Python experiment](ambient.py) used in the
[earlier study](../development229/PROOF.md). Of 1,536 observations in
each arm, [state images](raw/ambient.json) differed in five guard calls,
two empty calls, 85 empty loops and zero loops with explicit restoration.
None of the five guard differences coincided with a switch reported by
`getrusage`. The independent [C control](../development229/sleep_control.c)
loads neither Python nor the extension. The [record](raw/control.csv)
shows differences after 934 of 1,024 sleeps. Each of the three remaining
arms had zero differences, including sleep followed by restoration.
All changed byte positions in the controls lie within the x87 history
region. This demonstrates that these bytes can change outside Rastropy.
It does not explain any particular mismatch or exclude a defect.
Full state preservation remains unresolved.
