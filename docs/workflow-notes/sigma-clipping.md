# Stateful SigmaClip admission design, frozen 0.6 investigation

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

This directory contains source inspection and tiny empirical probes for a future
implementation. It does not implement acceleration, execute a downstream science
recipe, measure performance, or establish downstream coverage. All numerical
probes ran on CPU0 with at most 256 input values. The checkout, frozen binary,
locks, and existing prototypes were not changed.

Astropy 7.2.4 / NumPy 2.5.5 / SciPy 1.18.1 / PyERFA 2.0.1.5 were used;
Bottleneck is absent. The loaded Rastropy 0.6.0 native SHA256 before and after was
`714a38aa07d3b710e44f2860bcfa4c1f097947598ec65cad17adcd0d61533ff5`.
`sources/` retains the exact installed/reference and wrapper/kernel source bytes,
plus the original Astropy/Photutils/CCDProc license notices. `evidence.json`
contains their hashes, method line ranges, typed raw states and output bytes,
warning/error text, callback traces, constructor defaults, copy relationships,
and 83 successful assertions across 39 original calls. Process object identities
are diagnostic and are not portable equality criteria.

## Exact state machine visible in the retained source

The relevant installed `astropy_sigma_clipping.py` SHA256 is
`b28e9fc31ff04dc1a9657ffe11ea1c5f1187dc056e83a83266a732a6a84bed21`.
Its class matches the previously retained pinned Astropy guide oracle commit
`8b9b5cb9eefc8b6f3821fa09189eadeb5e749947`.

| Trigger | Stored bounds | `_niterations` | Other behavior |
|---|---|---|---|
| Constructor (lines169–197) | Python `float` NaNs | `0` | Parses center/std callables once; `sigma_lower or sigma`, `sigma_upper or sigma`, `maxiters or np.inf`; caches `_binary_dilation` only if grow truthy. |
| Empty input (`__call__`, lines626ff) | Retained | Retained | Returns empty input shape, not necessarily flattened; no reducer calls. |
| Fully masked input (`__call__`, lines638ff) | Retained | Retained | Masked result is the same input even with `copy=True`; unmasked result is full-shape float64 NaNs. |
| Axis-fast standard-string path (lines265–375) | Retained | Retained | Returned bounds are newly computed local variables; not persistent fields. Uses public reducer strings, not parsed caches. |
| Ordinary noaxis successful loop (lines377–433) | Each completed bounds computation replaces lower then upper | Replaced only after loop ends | Counts bound-computation passes, including final stable pass; last bounds precede final filtering. |
| All invalid noaxis input | NumPy float64 NaNs | `1` | One invalid-input AstropyUserWarning; empty-reducer RuntimeWarnings suppressed. |
| All values rejected, then empty pass | NumPy float64 NaNs | `2` in the retained example | `masked=False` returns empty. `masked=True` rebuilds mask from NaN comparisons and retains the original finite values. Preserve this observable behavior via fallback. |
| Mutated maxiters `0` or `-1` | Retained | Becomes `0` | Loop skipped, masked result applies previous bounds. This differs from constructor maxiters0, which becomes infinity. |
| Center or std reducer raises | Bounds from last completed iteration, if any | Retained from previous call | No unconditional reset/transactional rollback. Custom callbacks can observe prior state. |
| Lower arithmetic raises | Bounds unchanged for this pass | Retained | Center and std callbacks already ran. |
| Upper arithmetic raises | New lower, old upper | Retained | Sequential partial assignment is observable; example sets sigma_upper=None. |
| Truthy grow assigned after grow=False construction | Bounds may already change | Retained if failure interrupts loop | Missing cached `_binary_dilation` raises AttributeError. Keep reference path. |

`_compute_bounds` invokes cached center then cached std, both with `axis=...`,
inside a context suppressing RuntimeWarning. Other warning categories are not
suppressed. The probe emitted one UserWarning per center invocation and verified
that the corresponding RuntimeWarning disappeared. An exception on a second std
call retained the first iteration's bounds but the previous call's iteration
count. Instance and class `_compute_bounds` replacements were demonstrably
invoked; the temporary class replacement was restored in the probe process.

Public mutations are not a reinitialization API. Changing `.sigma` does not
change `.sigma_lower/.sigma_upper`. Changing `.cenfunc` or `.stdfunc` does not
refresh `_cenfunc_parsed/_stdfunc_parsed`. Consequently a noaxis call can use an old
median cache while the next axis-fast call uses a new public `'mean'` label. In
the probe, that changed the output mask while leaving prior stored bounds and
iterations unchanged. Do not route by public labels alone and silently reparse.

The class has ordinary mutable `__dict__` attributes, not a generic hidden
result cache. The parsed reducer callables and optional dilation callable are
the relevant constructor caches inspected here. Preserve representation,
shallow copy/deepcopy/pickle behavior and extra user attributes; constructor
side effects should remain owned by original `__init__`.

## Minimal future native result change

Current `rust_lib.rs` SHA256 is
`967f83168135d678bb85a01529f53b852b10d2d2a0359bb6bf0ce3f2d8830fcf`.
`Clipped` stores mask/lower/upper/accepted, not an iteration count.
`clip_iterative` runs `for _ in 0..maxiters`, computes bounds, retains accepted
values in original order, then breaks on unchanged count. The public
`sigma_clip_mean` returns `None` or `(mask, lower, upper)`.

The minimal additional datum is the **number of executed bounds passes**:

1. Add `iterations: usize` to `Clipped`.
2. Increment at the beginning of each nonempty bounds pass, including the stable
   final pass, and return that count with the successful result.
3. Prefer a new private binding such as `sigma_clip_stateful(values, lower,
   upper, limit, median_center, mad_scale) -> None | (mask, low, high, iterations)`;
   retain the existing three-item binding for current callers. A coordinated
   internal ABI change is also possible after enumerating all callers.
4. Keep current safety guards and `None` for empty acceptance, ambiguous
   thresholds, nonfinite bounds, or inconsistent final masks. The old noaxis
   method must run from untouched state on `None`. There is no need to emulate
   empty-pass NaN state in Rust for the first implementation.

An unlimited original loop with finite N loses at least one retained item on
any changing pass and includes a final stable/empty pass, so N+1 is a sufficient
integer cap. This is a source-level termination argument, not a proof of
floating-point equivalence. Native acceptance still requires matching branch
choices, bounds and errors with the pinned reducer implementation.

The tiny contract probe tried 16 seeded 256-value combinations across mean/
median center, std/MAD scale and caps1/2/5/257. Fifteen native results were
accepted: all masks and both bound bits matched this oracle exactly. One result
was `None`; that is a fallback, not an equivalence failure. This does **not**
prove exact bound or state equality over the guarded domain. The current
functional wrapper advertises only empirical 2e-12 relative/absolute bound
agreement. A stateful implementation must either establish a stricter exact
contract for a restricted domain or explicitly retain that unresolved bound
parity gap. `_niterations`, dtype, shape, masks, warnings, errors, input mutations
and callback dispatch must have exact comparisons, not approximate comparisons.

## Conservative eligibility and commit design

Keep the original constructor and `__call__` dispatcher, overriding only
`_sigmaclip_noaxis` for an explicitly opted-in class. This naturally retains
early-return state and leaves existing compiled axis-fast behavior alone. Do
not reset state on entry or catch arbitrary reference exceptions.

Initial proposed eligibility (not implemented or exhaustively validated):

- Known exact class with ordinary attributes and known original constructor,
  dispatcher and bounds implementation; no arbitrary subclasses, descriptors,
  instance `_compute_bounds`, method overrides or replaced class method/code.
  A deliberately approved local subclass can be the one exact admitted type.
- Original parsed center/std callables, matching the corresponding public string
  settings; unknown/cached custom functions, mutated label/cache combinations
  and Bottleneck dispatch objects fall back. Comparing labels alone is unsafe.
- No custom parser/reducer/dilation callbacks. Snapshot identities **and code**
  at trusted import, and decline when recognized dependencies change. Calling
  `_parse_*` merely to test eligibility can itself execute user code; avoid it.
- Exact plain ndarray, finite float64, at least256 elements, C contiguous,
  normalized endian/alignment without changing caller bytes; no MaskedArray,
  Quantity, float32, ndarray subclass, NaN/Inf or excessive magnitude. Reuse
  current finite bounded input guards before considering domain expansion.
- `grow is False`; exact builtin bool `masked`, `copy`, `return_bounds`.
- Use stored effective sigma_lower/sigma_upper, not `.sigma`; only known
  primitive finite positive thresholds and a supported exact positive-int cap
  or known positive-infinity stored default. Mutated zero/negative/float caps,
  malformed limits and unusual scalar subclasses fall back without coercion.
- Known NumPy backend/version and error policy compatible with the kernel;
  current wrapper checks underflow-ignore. Broader error/warning modes need
  explicit admission, not silent suppression. The CPU0 evidence records actual
  NumPy error policy and buffer size.

Evaluate guards without invoking user callbacks. Snapshot input and eligible
configuration before releasing the GIL, and assume no concurrent mutation of
that object/input/global numerical implementation during the call. Runtime
function identity checks do not prove arbitrary transitive NumPy globals or C
code have never been monkeypatched. That is an explicit unresolved ambient
mutation boundary; preserve detected overrides with fallback and state the
assumption instead of claiming universal callback equivalence.

On accepted native success, convert bounds to the original NumPy float64 type,
commit `_min_value`, then `_max_value`, then `_niterations` in that order, and
build output with original copy/shape/mask semantics. In the admitted domain no
custom observer can see intermediate loop commits, so final commits suffice
under the no-concurrent-access assumption. Preserve the original post-loop
state commit if output construction subsequently raises; prepare allocations
carefully and define MemoryError/resource behavior separately. `None` must not
leave any persistent state, warning, callback, input write or new cache behind.
Record native/reference dispatch and reason only as explicit instrumentation.

## Reachability and identity: choose integration deliberately

A noaxis subclass **cannot accelerate already-existing original SigmaClip
instances without adapting those objects or their original class**. The probe
created an original instance first and a subclass later: only the subclass's
noaxis call was intercepted; even its axis-fast call bypassed that override.
Reexporting a subclass affects future explicit constructors only. Exact class,
defining module, repr/pickle tags and import identity are observable gaps even
if `isinstance(subclass_instance, original_class)` is true.

Options for a future benchmark must be named separately:

1. Explicit subclass injection via a downstream `sigma_clip=` parameter uses
   supported dependency injection and preserves original base `isinstance`.
   It changes the supplied object identity/type and may be bypassed by fused
   downstream kernels. Copies ordinarily retain that subclass, but must be
   validated in the actual pinned project.
2. A scoped patch of the original class method can reach already-created
   instances and preserve their class identity, but changes global method
   semantics/metadata. It requires explicit adapter scope/restoration tests,
   not silent library installation or a claim of transparent unchanged state.
3. Per-instance method replacement changes `__dict__`, method identity/copy and
   serialization behavior; it is another explicit adaptation, not the proposed
   initial public API.

Exact pinned downstream sources retained here show why this change alone does
not establish useful reach:

| Project/source pin | Actual call path | Consequence for noaxis-only plain-f64 work |
|---|---|---|
| Photutils3.1.1 `08f0104dacaf205a85692ec64367ff4b861e9981`, background/core.py95–149 | Standard string settings and no grow force raveled input to `axis=0` for Astropy's existing C path. | Standard background defaults bypass noaxis. |
| Same pin, aperture/stats.py1548–1595,1023 | Standard parameter specifications are passed to Photutils's own compiled batched center/sum clipping kernels. | Subclass override may never be called. Do not disable compiled alternatives to manufacture benefit. |
| Same pin, aperture/stats.py1851–1857,1961–1964 | Generic fallback copies SigmaClip and calls it on a MaskedArray. | Fresh subclass can survive copy; proposed plain-array eligibility still falls back. |
| Same pin, background/background_2d.py514ff,734–746,846ff | Standard estimator configuration builds fused box-statistics specification; generic calls use `axis`, normally -1, with per-thread copies. | Fused/axis paths need separate integration and parity work. |
| CCDProc2.5.1 `f078a443076ad87ba4bf9250d525f0c9ff68c3cf`, combiner.py17,371–383 | Imports functional `astropy.stats.sigma_clip`; default axis=0, copy=False,maxiters1. | Stateful subclass does not hook this function import; current global-only native functional guard also declines axis0. |

Primary pinned URLs:

- https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/photutils/background/core.py#L95-L149
- https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/photutils/aperture/stats.py#L1548-L1595
- https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/photutils/aperture/stats.py#L1851-L1964
- https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/photutils/background/background_2d.py#L514-L552
- https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/ccdproc/combiner.py#L371-L383

These are previously acquired exact source snapshots, inspected locally in this
task; projects were not installed or executed. Source path reachability is not
measured runtime dispatch, a workload-frequency estimate, or proof that a
particular selected science recipe accelerates.

## Future differential test and admission plan

1. Clone each source object's full `__dict__` into independent oracle/candidate
   instances before each sequence. Compare public attributes, parsed callable
   identity/behavior, scalar type/bits, `_niterations`, data/mask/fill value,
   returned-bound vs stored-bound aliasing, warnings/errors and copy mutation.
2. Replay every retained case from `evidence.json`, including noaxis→axis→empty,
   allmasked identity, allinvalid, allclipped NaN sign/bytes, cached-label
   divergence, malformed caps/sigma, partial lower assignment and grow cache.
   Unsupported branches must visibly dispatch to the original method.
3. Property-test finite eligible arrays and asymmetric thresholds around
   iteration caps, array sizes255/256/257, 1D/2D/empty, order sensitivity,
   byteorder/alignment/read-only, near-threshold points, constant/singleton/
   subnormal/cancellation/large values and NumPy error policies. Preserve exact
   iteration count and masks; separately report unresolved bound-bit failures.
4. Callback tests must cover callable objects, closures, functions that mutate
   clip configuration/state, custom warnings, exception at each pass, instance
   and class method replacement, replaced reducer code and restored dispatch.
   Never speculatively call a custom callback during native eligibility.
5. Test repeated calls, shallow/deep copy, pickle in a clean process, subclass
   extensions and explicit dependency injection. Keep original class identity
   gaps visible. Test backend-disable routing and native `None` state purity.
6. After benchmarking freeze ends, add the result field/binding and unit tests
   including known stable-pass counts and capped changing-pass counts. A Rust
   result count cannot be reconstructed from the final mask/bounds alone.
7. Admit a complete pinned Photutils/CCDProc recipe only after actual dispatch
   traces establish which constructors/callbacks/fused kernels run, with their
   existing compiled alternatives enabled. Keep unchanged and explicitly
   adapted variants separate. Measure only after correctness/resource gates;
   no speed or coverage target is inferred from these tiny probes.

Source inspection establishes the described assignment/dispatch structure for
the retained bytes. The tiny probes empirically validate the listed examples.
No general floating-point equivalence proof, stateful implementation, science
recipe replay, performance result, or population coverage claim is supplied.

## Reproduce

From `.` using the existing frozen environment:

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
PYTHONDONTWRITEBYTECODE=1 taskset -c 0 .venv/bin/python -B \
  $ARCHIVE/probe_sigmaclip.py
```

The script checks the oracle version/native hash, caps input sizes, asserts CPU0,
retains sources and writes strict JSON. It overwrites its own evidence and
retained snapshots in this dedicated directory only. File hashing and numerical
probe setup are not benchmark timing. Native/source before/after checks exclude
persistent file changes; they do not exclude an adversarial transient ABA
change during a call or all ambient monkeypatch effects.
