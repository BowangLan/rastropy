# Development210: guarded source memo and full SDSS cosmology checks

The working library now reuses immutable source-validation facts across
`accelerate_cosmology()` scopes. Every entry still rereads source bytes and
checks live code, defaults and bindings. Native mathematics, accepted numeric
domains and scope restoration are unchanged. The 100×/90% goal remains unmet:
**0/10 complete projects qualify**, and the ten-project engineering corpus is
not an estimate of astronomer population frequency.

## Library change and validation

The content-and-path memo keeps at most 16 files, each at most 1 MiB, in FIFO
order. It caches compiled source/default facts, not models, coefficients or
scientific results. Each entry reconstructs local lookup dictionaries and
checks live functions. Files above the byte threshold use uncached validation.
Code objects and other Python overhead are additional to the source-byte limit.

The source review found that checking captured `collections` and `deque`
identities did not also check the module-map binding used by `ast.walk`.
The final v3 checks `sys.modules` identities for `ast`, `builtins` and
`collections`; six cold/warm negative controls exercise this gap. Earlier
source packets remain unchanged. The 23 new cases include invalidation,
fresh-read, immutable-fact, bounded-memo and callback/refusal controls.

The isolated candidate passed **187 cases**. An independent stdlib readback
rehashed its source/runtime pins, actual interpreter, dependency RECORDs,
controller closure and XML. The merged working tree then passed **669 selected
checks**, including the existing cosmology, scope, Column, realization,
zero-tail, SIMD, import/compatibility and benchmark-adapter cohorts. That
worker completed with code zero, unchanged inputs, an empty owned tree and
275,460,096-byte sampled peak. The external wrapper was collected with code
143 after worker completion and did not write its normal terminal. The
separate recovery receipt retains this uncertainty, rechecks all 5,434 input
pins and XML, and does not invent a successful outer-wrapper exit or rerun
the tests. This is selected regression evidence, not complete-suite acceptance.

The first isolated profile preparation failed because its offline cache lacked
the required wheel. A separately named fresh profile used the existing verified
uv cache. No failed artifact was overwritten. Pure reader tests add eight
passing state-sequence/statistics checks; these are not scientific parity tests.

## Complete observed resident-catalog boundary

The data are all **105,783** redshifts from the public SDSS DR7 quasar catalog,
including **1,248 above z=4**. An independent stdlib derivation streams the
original gzip, skips its 80 header lines, reads zero-based column 3 and rounds
each exact decimal rational to IEEE binary32 using nearest/ties-to-even.
Every saved input word matches. CRC/EOF, complete decoded data hash and input
hashes are retained. No row trimming, selection, padding or generated substitute
is used. This checks the prepared array against the acquired catalog bytes;
hashes alone do not prove the astronomical measurements themselves.

Both roles call prebound original `Planck18.age` followed by
`Planck18.comoving_distance` on the same resident, readonly float32 input.
The candidate clock includes factory construction, scope entry, both public
calls and exit. Importing the scope for the first time is included when it
occurs. Common package/input setup and acquisition/I/O are outside the clock.
It is a two-call catalog component, not a complete selected project's recipe.

Three fresh-role correctness processes retain complete public Gyr/Mpc outputs.
The candidate's first scope call took 0.189702350 seconds; the two reference
calls took 36.936151670 and 36.816391203 seconds. These are single cold-scope
observations, not a qualified speedup or an OS-cache-cold claim. All six public
arrays and selected transitions were checked independently before timing.

The steady process completed **three warmups and 36 timed calls** in 12 paired
rounds: each of the six A1/A2/R permutations occurs twice. The order and seed,
three clocks, exact-Fraction bootstrap and A/A acceptance interval were fixed
before execution. No outliers were removed, no screen was relaxed and no run
was repeated to obtain a favorable A/A result. Every one of the 39 call pairs
retains both complete public Quantity outputs, units, layouts, input and
selected-model state, restoration and dispatch observations.

| Clock | Descriptive reference/candidate ratio, 95% interval | A/A 95% interval | Verdict |
| --- | --- | --- | --- |
| Wall | 1198.129× [854.620, 1296.965] | [0.914361, 1.042604] | Inconclusive A/A |
| Process CPU | 1147.470× [1020.762, 1223.926] | [0.933074, 1.038102] | Inconclusive A/A |
| Thread CPU | 1147.664× [1020.969, 1224.162] | [0.933074, 1.038103] | Inconclusive A/A |

The entire A/A interval must lie inside `[0.95,1.05]`. **All three clocks fail;
none supplies an accepted speedup or a 100× result.** The process closed with
unchanged inputs, no resource violation and an empty owned tree in
1064.987572 seconds; sampled peak owned RSS was 151,375,872 bytes. The fixed
limits were one CPU, one numeric thread, 384 MiB owned RSS, 512 MiB available
reserve and 1,200 seconds. Sampled RSS is not an allocation bound or a proof
that every transient/detached process was observed.

All reference outputs are byte-exact against the independently gated original
arrays. All candidate values satisfy finite/sign checks and the public-unit
tolerance `2e-8 + 2e-11*abs(reference)`. Each R call records two accepted Rust
integral results and the retained original scalar zero-age anchor. These are
live, source-bound producer observations; saved array readback does not itself
independently observe a past descriptor, route counter or restore operation.

## Retained reader failure and correction

The frozen first reader incorrectly required unchanged model state even for
the first reference warmup. Genuine Astropy creates its `hubble_time` and
`hubble_distance` cached properties on that call. The original reader failed
after the completed measurement; that failure and source are retained.

A separately frozen reader changes only this state-sequence assertion. It
requires the first A1 warmup's complete before/after states to equal the
independently checked cold-reference transition, then requires every remaining
warmup/timed state to equal the primed state, with a complete before/after
chain. No field masking, producer change, numerical rerun or timing change is
introduced. The corrected reader checks all 78 public arrays, complete inputs,
clocks, schedule, statistics and selected-state chain on the same saved run.
It preserves the failed A/A verdict and zero project votes.

## Ordinary wheel

The [CPython 3.12 Linux x86-64 wheel](ordinary-wheel/wheels/rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
was built in release mode with Maturin 1.16.0 from a clean Cargo target.
The installed package passed **187 selected tests** with no skips or failures.
The isolated interpreter loaded the Python modules and native library from
the installed wheel. The audit checked archive and installation RECORDs,
source and notices, dependency files, native build attributes and module
origins before and after testing. The extension independently rebuilt to the
same SHA-256 as the development binary. The wheel SHA-256 is
`0c289eaa4e6784f416702e2757dc60a048bdc59e84d077f32b4ab29500f3fcfd`.

The initial preparation selected an incompatible Python 3.15 interpreter.
A fresh environment used the intended Python 3.12.16. All 187 tests passed
in the first installed run, but its post-test check treated two external
`rastropy_*` test helpers as package modules. The corrected audit verifies
those helpers separately against the test manifest and checks the exact
`rastropy` name and dotted namespace against the wheel. An early launch
attempt preceded the completed request file and stopped before starting
tests. The subsequent complete audit used the same wheel and test bodies.
See the [corrected result](ordinary-wheel/installed-QA02/result.json) and
[initial failure](ordinary-wheel/installed-QA01/result.json). The wheel has
only been tested on the specified platform and locked dependency versions.

The [independent audit](sources/sdss-audit210/REVIEW.md) checked 84 public
arrays spanning 8,885,772 scalar output values across cold and steady calls.
It recomputed the 2,000 paired bootstrap samples and confirmed all three
failed stability screens.

## Proof obligations and reproducibility

The source argument assumes exact admitted classes, authentic runtime/source
bindings, stable valid storage, and no concurrent mutation. Memo reuse also
assumes an ordinary silent, read-only compiler/parser: compilation audit hooks,
warning/tracing events, allocation lifetimes and GC/OOM observations can differ
between cold and warm entries. Guards on named module/helper bindings do not
prove the entire transitive runtime graph immutable. These are conditional
source arguments, not machine-checked compiler/interpreter equivalence.

Numerical parity is empirical at the declared public tolerances, not bitwise
quadrature equivalence or a uniform error bound. Full FENV/errno and opaque
x87 metadata, private age/lookback ownership, weakrefs, allocation/GC/OOM,
asynchronous interruption and arbitrary concurrent mutation remain unresolved.
The earlier strict floating-state failure is not waived. Forwarded APIs and
component cases do not establish population coverage or whole-project speed.

All failures, parent source packets, corrected siblings, plans, raw outputs and
hashes are retained. `ORIGINS.json` maps review copies to their original paths;
absolute provenance strings remain unchanged. This is a review archive, not a
portable interpreter/toolchain image. Recreate normal uv environments and new
plans for new paths, and independently admit their source/runtime/binaries.
No historical measurement certifies a new wheel or runtime automatically.

Run `python -B -S verify.py --expected-files-sha256 TRUSTED_SHA` with the
externally supplied FILES digest to verify the published file set.
