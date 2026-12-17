# What the WCS checks establish

The reference is the installed Astropy 7.2.4
[initializer and SIP reader](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/wcs.py).
The accelerated [wrapper](../../../src/rastropy/wcs/_header.py) replaces
preparation of private headers with a [Rust scanner](../../../rust/src/wcs_header.rs).
It still calls WCSLIB twice. Each result gets a fresh core and, where
applicable, an Astropy `Sip` object. Mutable state is never cached.

## Domain and assumptions

* Use an ordinary, uninitialized local WCS or the exact upstream WCS
  inside `accelerate_wcs_headers()` on the main thread. Use one positional
  header or `header=`. Optional `fix`, `_do_set` and `preserve_units`
  must be booleans and `fobj` must be absent, None or an ordinary
  `HDUList`. Other call shapes delegate.
* Supported inputs are exact Astropy Headers with ordinary cards, or
  serialized ASCII strings and bytes which are not paths. A Header first
  goes through its own `tostring().rstrip()` as in Astropy. This preserves
  lazy verification on the original cards. A private Header adapter replays
  those bytes if the scanner declines, avoiding a second verification.
* At most 327,680 bytes. Full 80-byte printable cards end with either a
  short `END` or a complete padded `END`. The recognized grammar requires
  ordinary uppercase keywords and single-card strings, booleans or finite
  decimal numbers with optional uppercase E. Comments and history may
  repeat. The scanner checks an explicit set of field names, types and
  telescope metadata patterns. An unrecognized field delegates the whole
  constructor. `TIMEPIXR` must be in [0, 1]. Alternate P names require
  `WCSAXESP=2`. Deprecated spellings and malformed auxiliary fields can
  produce module-sensitive warnings and stay with Astropy.
* Require CRPIX1 and CRPIX2 and a two-axis RA/DEC TAN, SIN or TAN-SIP
  solution. NAXIS and WCSAXES, when present, must be 2. Dimensions are
  both positive signed 32-bit integers or both absent with no NAXIS.
  The preliminary WCSLIB result must have two axes.
* For TAN-SIP the paired A and B orders range independently from 2 to 9.
  AP and BP are optional as a pair. Every coefficient has canonical
  single-digit indices within its own triangular domain. Missing terms
  are positive zero. Integral coefficient and center spellings must
  have absolute value at most 2⁵³. No PV/PS, table distortions, alternate
  SIP suffixes, or mixed CTYPE declarations are handled in Rust. In
  particular, [inconsistent SIP metadata can change the transformation](https://docs.astropy.org/en/latest/wcs/note_sip.html).
  Astropy owns the corresponding logs, repairs and errors.
* Assume an unchanged installed Astropy and native extension, default
  FITS settings, ordinary floating-point rounding, valid object internals
  and no concurrent modifications, callbacks changing bindings or racing
  file creation. The wrapper checks important bindings, versions and
  thread ownership. It cannot detect every modification made before import.
  The scoped initializer is temporarily visible to introspection in other
  contexts. Calls outside the owning context use the original constructor.

## Proved in an arithmetic model

[prove.py](prove.py) asks Z3 to reject counterexamples to eleven claims.
It first checks that each domain has a satisfying assignment.

1. Let `k` be the count of surviving non-END cards and `e` be 1 for a
   complete END and 2 for a short END. Padding to a 36-card block before
   removing complete END cards leaves exactly
   `80 * (k + (-(k + e) mod 36))` bytes. The block may cross a
   boundary even when no other keyword changes.
2. The preliminary pass keeps the order cards and strips the trailing
   padding. Its card and byte counts fit the declared bounds.
3. Stable compaction preserves strict order of two retained cards,
   assuming deletion counts satisfy the prefix-count invariant.
4. For each order from 2 to 9, `0 ≤ i, j` and `i + j ≤ m` select a cell
   visited by the reference loops. The offset `i * (m + 1) + j` is
   in bounds and injective on that domain.

These proofs concern the integer expressions. They assume correct
classification, slicing and prefix counts. They do not establish Rust
program correctness, decimal rounding, or the behavior of the external
libraries.

## Empirical evidence

The [differential suite](../../../tests/test_wcs_headers.py) exercises the
two byte streams independently of the final scientific result. It checks
padding boundaries, shuffled sparse polynomials, CRPIX, absent dimensions,
both class routes, warnings promoted to exceptions, bound signatures,
copying, independent mutation, disabled paths, restoration, errors and
coordinate round trips. The singular and inconsistent headers exercise
distinct failure paths. Rust unit tests also check capacity and rejection.

[qualify.py](qualify.py) compares 16,384 decimal spellings with Astropy
Card values at the binary64 byte level, including negative zero,
subnormals and halfway rounding. A separate pass checks two WCSLIB byte
streams and each SIP matrix on 135 forms of 45 observed headers.
[keywords.py](keywords.py) probes 177 named fields with 14 values each.
The 2,053 accepted combinations had no rejected-card warnings in that
fixture. The other 425 delegated. This sweep does not cover every
combination of fields or every metadata pattern.

[upstream.py](upstream.py) runs installed WCS tests in two fresh
interpreters with network access disabled. Both had 485 passes, one
expected failure and two remote tests deselected. The outcome comparison
covers setup, call and teardown. Nine constructor calls used Rust, seven
image and two SIP. The rest serve as compatibility checks.

## Open obligations

No exhaustive proof covers interaction between WCSLIB versions, every
warning location, obscure FITS record layouts, all floating-point strings,
or dependency and interpreter changes. Differential outcomes can miss
hidden extension state and behavior after arbitrary future mutations.
The local subclass differs in exact identity, traceback and pickle bytes.
The original-class scope preserves class identity. Patching is observable
and scopes should be used in controlled code. The existing
[large TAN transform](../../wcs.md) has a separate numerical contract.
The measured guide and footprint outputs are exact for the recorded
inputs and environments. The evidence cannot establish population
coverage or a general 100× speedup.
