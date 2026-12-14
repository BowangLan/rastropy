# Development208: Rust spatial median in the original CCDProc recipe

This isolated prototype adds a Rust implementation of the fixed 11×11 reflected
median used by the selected CCDProc documentation recipe. It retains the original
Astropy and CCDProc classes and SciPy's public normalization, output allocation
and output identity. Production Main is unchanged. **The 100×/90% target remains
unmet and 0/10 selected projects qualify.** The ten-project corpus is an engineering
selection, not a population estimate.

## Implementation and supported domain

The private `spatial_rank60_prepare_words` binding snapshots an exact rank-two,
native C-contiguous float64 ndarray under a genuine cooperative read lease. It
uses integer keys whose order agrees with numerical order for finite nonzero
normal binary64 values. A rolling sorted multiset removes and inserts eleven
samples per window shift, preserving duplicate multiplicities; a fresh-selection
strategy provides an algorithm control. Both use the same period-2L half-sample
reflection and return rank 60 of all 121 neighborhood samples, as exact input words.

The result is a fresh NumPy-owned uint64 word array. The scoped Python adapter
views those words as float64 and copies into SciPy's already supplied output,
then returns literal `None` at the original private C boundary. It never borrows
caller output mutably in Rust or caches scientific results. The public SciPy
wrapper continues to implement supplied-output identity and overlapping-output
temporary/writeback behavior.

The experimental scope requires the pinned CCDProc 2.5.1 module to be imported,
along with its exact runtime/source admission. A plain SciPy-only process stays
on the reference path. This is a scoped CCDProc experiment, not a claim of a new
general-purpose SciPy replacement.

Both zero signs, subnormals, infinities and every NaN decline the native numeric
domain. Unsupported public cases call the saved original C callable; private
binding validation and errors are separately specified. The effective logical
buffer ceiling is8,388,352 pixels from `16*N+4096 <=128MiB`, covering the snapshot
and result, with a separate nominal ten-million-pixel ceiling. This logical bound
does not include the original input/output, Python/runtime memory or allocator
overhead and is not a proof of process RSS.

The binding holds the GIL during snapshotting, releases the input read lease
before integer computation, and keeps its owned snapshot thereafter. Valid
initialized storage, a valid full backing extent, no foreign writes and no
incompatible live Rust aliases during snapshotting remain assumptions. A GIL and
cooperative registry cannot establish those facts for arbitrary foreign exporters.
Whole-call behavioral equivalence additionally requires the declared stable-input
and supported execution-context premises.

## Executed checks and retained failures

The actual v3 native binary is
`31ab3197a87b81d83aba8febacb3fd242bcac3da92b31a923e91de7c17a432a6`.
Main's native remains
`96703fb2d5b7c6090db2e698e595550699109f3b915ca4858b58d744773f4062`.

The new binary passed 150 direct Python cases,135 Rust tests and strict Clippy.
The Rust count includes 124 existing tests and eleven new spatial/strategy model
tests. The Python cohort includes genuine NumPy/SciPy oracles, tiny shapes,
duplicate-heavy neighborhoods, extreme normals, invalid numeric words, layout
and failure checks, output ownership and eight explicitly warm selected-state
observations. These 150 are not150 independent all-domain proofs.

The attached scoped adapter passed 69 original-class and normalized C-contract
cases, including original output identity, exact `None`, unsupported-domain
fallback, public overlap handling, callback traces, restoration and selected
warm FENV/errno observations. Six further tests in a separate libpython-linked
embedding executable exercise the genuine generated PyO3 wrapper: exclusive
borrow conflicts, overlapping same-base aliases, compatible shared references,
cleanup after declines/errors and independent output lifetime. The embedding
executable is test-only and is not the production DSO.

Independent standard-library readback checked four complete new-binding outputs,
92,800 words and all ten saved typed arrays against the actual captured SciPy
outputs. The two captured inputs have identical bytes, so this is one distinct
documentation-fixture payload at two original calls, not two observed-sky data
sets. Live ownership and nonsharing facts are source-bound producer observations;
NPYs do not reconstruct the original input alias graph or allocation lifecycle.

The first build failed with Rust E0716 from a temporary Python string borrow.
A separate corrected source snapshot built and passed its tests, but strict
Clippy found an unused test-only helper. A third snapshot removes only that
test-only method; it was rebuilt and all direct QA was repeated for its actual
new binary. Both original failures are retained without waivers.

The first captured-input reader incorrectly required owning loaded inputs.
NumPy 2.5.5's loader returned reshape views; their before/after descriptors were
unchanged, while all native outputs had the required ownership. A corrected
reader verified the already closed worker's exact saved outputs. No scientific
worker was rerun for that reader correction.

## Conditional argument and limits

The [numeric source argument](sources/numeric-proof-review/REVIEW.md) gives an
inductive theorem for the admitted mathematical operation: the key map is an
order-preserving bijection, reflection gathers the intended121-element multiset,
each movement preserves that multiset with multiplicity, and serpentine traversal
therefore returns the exact median word at every pixel. Equal admitted numerical
values have identical words, so unstable tie selection cannot change output bits.
The fresh-selection control computes the same order statistic.

This is a conditional deductive argument, distinct from the finite model/oracle
tests and the captured-output comparisons. It assumes correct Rust sorting and
selection, compiler behavior, NumPy CAPI ownership/ABI, bit-preserving transfers
and correspondence between pinned reference source and compiled SciPy paths.
It is not a machine-checked proof of the complete compiled implementation.

Cold initialization, argument conversion/return handoff, allocator/OOM and failure
timing, arbitrary callbacks, foreign aliases, signals/scheduling, complete imported
module state and opaque x87 metadata remain unresolved. Existing strict state
failures in earlier developments remain failures. Selected warm observations and
the integer numerical kernel do not prove universal floating-environment or
full-workflow state equivalence.

## Complete recipe comparison and scale measurements

The fixed selection is CCDProc 2.5.1 commit
`f078a443076ad87ba4bf9250d525f0c9ff68c3cf`, `reduction_toolbox.rst` lines39..339,
with 31 literal selected units. These units contain no `Combiner` or `combine`
call. The 100×232 documentation fixture and its later authored100×200 trim remain
intact. The three declared143b PCG64 streams retain rootseed 20261209143 and
spawn keys 0,1,2. This is a controlled documentation-fixture replay, not a new
observed-sky calibration-frame benchmark.

All three first-attempt workers completed31 units and had identical selected
science outputs, with two real Rust accepts in R. The stricter independent
all-array comparison nevertheless failed:25 arrays were byte-identical, while
the 26th was the legacy MT19937 initial state. The reference runs also differed
there. Each role preserved its own before/after state, but their initial states
had not been matched. That failure and all artifacts remain retained.

A **separate** experiment explicitly calls genuine `numpy.random.seed(20261210)`
after matched candidate imports/construction and before the initial snapshots,
outside all 31 scientific exec nodes. It retains the PCG policy and the strict
all 26-array comparison. This experiment passed all 31 units in A1/A2/R, with
exact NPY headers/payloads for26 arrays and 466,227 saved values per role. Full
seeded legacy words, position and Gaussian-cache state match before/after and
across roles; the earlier selected recipe subset still matches143b gold.
Raw stdout is empty and stderr matches as two 64-byte logging segments in each
role. The uncertainty NaNs remain in the reference-defined data flow.

R records two native attempts, two accepts and 46,400 pixels, no fallback or
issue, and genuine C-binding restoration. Class/identity and alias facts remain
source-bound producer observations. This completes the declared selected
observations under two explicit entropy policies; it does not prove natural
unseeded equivalence, full imported state or a qualified whole-project speedup.

The first administrative helper also failed before science because its
`operator.py` filename shadowed the standard module. A fresh renamed helper
continued the still-unlaunched prepared plans. Subsequent benchmark preparation
retains a rejected incomplete identity admission, a prelaunch owned-directory
collision and an unclocked three-output gate whose R role stayed passive because
the harness had not imported CCDProc. All three outputs in that last gate match,
but its zero Rust counter invalidates it as a native benchmark. Corrections use
new plans/source snapshots and preserve the original records.

Eight matched case/strategy gates completed before their corresponding timing
matrices. Their 24 outputs passed independent typed-byte checking. The eight
matrices then retained336 exact outputs, including 288 timed calls and 48 preflight/
warmup calls. Independent standard-library readers checked88 gate and 1,024
matrix typed references, decoded each physical content-addressed NPY once, and
recomputed all three clock summaries from the saved raw samples. Input snapshots,
output nonsharing and original bindings were checked at every call; fresh-owner
restoration was checked at each R call. Live lifecycle/class facts remain
producer observations.

The clock boundary is a genuine public `scipy.ndimage.median_filter` call with
`size=11, mode='reflect', origin=0, output=None`. R also includes a fresh scope's
construction, entry and exit, the owned native snapshot/result and trusted output
copy. Imports, input generation, GC collection, runtime observations, hashing,
verification and artifact writes are outside the operation clocks. GC is disabled
during all roles and restored afterward. These are warm per-call component
measurements, not a clock of the complete31-step recipe or initial import.

Twelve balanced randomized rounds give 12 samples per role. The primary wall
clock uses a predeclared paired 2,000-resample ratio-of-medians bootstrap; process
and thread CPU clocks are retained as diagnostics. An A/A pass requires its
entire95% interval inside 0.95–1.05. No samples or outliers were removed. The
intervals are conditional on that sampling model and do not prove hardware or
scheduler stability.

| Input | Strategy | Observed A1/R | Model 95% CI | A/A stable | Peak MiB |
| --- | --- | ---: | --- | --- | ---: |
| Captured documentation 100×232 | rolling | 1.50× | 1.33–1.77 | no | 112.2 |
| Captured documentation 100×232 | selection | 1.51× | 1.32–1.63 | no | 112.6 |
| Generated 512² | rolling | 2.10× | 1.93–2.21 | no | 118.3 |
| Generated 512² | selection | 1.54× | 1.31–1.73 | no | 119.1 |
| Generated 1024² | rolling | 2.04× | 1.88–2.16 | yes | 142.3 |
| Generated 1024² | selection | 1.65× | 1.56–1.73 | no | 142.8 |
| Private generated 2048² | rolling | 1.97× | 1.81–2.08 | yes | 208.9 |
| Private generated 2048² | selection | 1.55× | 1.48–1.65 | no | 209.0 |

6/8 primary A/A stability screens failed. None met the 100× boundary
threshold, and no result earns a whole-workflow or population-coverage vote.
The table's ratios remain descriptive where A/A is unstable. The generated
cases extend this operation's scale; they are not observed sky frames. The
private 2048² case is4,194,304 pixels. Main's4096² super tier remains unmeasured
for this prototype, and no input was cropped or cap raised to obtain these rows.

All 43 actual controlled phases closed with unchanged declared
inputs, empty observed owned trees/groups and no resource violation. Four
nonzero worker exits are retained: the initial compile error, the test-only
Clippy warning, an incomplete benchmark identity admission and the passive
three-call gate. Independent-reader failures and prelaunch administrative errors
are retained separately and are not fabricated scientific phases. This review
adds no default promotion or release.


## Reproducibility boundary

Locked/offline uv commands build and test the isolated source. Science workers
use the pinned CCDProc 2.5.1 profile with CPython 3.12.16, NumPy 2.5.5, SciPy 1.18.1
and Astropy 7.2.4. Its34 distributions and 6,156 RECORD payloads are revalidated;
a fresh import-only process observed82 mapped files. The dependency supplement
pins all observed maps and the declared static scope. It does not prove the
identity of arbitrary later `dlopen` operations or hardware behavior.

Root serialized science on CPU1 with one numerical thread,384 MiB owned-process
RSS,512 MiB reserve and a 300-second deadline; Rust build/test phases use 768 MiB.
Peak RSS is sampled, and process discovery between samples is not proven complete.
All closed phases retain process cleanup and input-continuity records. Resource
elapsed times include administration and are not scientific speed measurements.

`FILES.json` and `verify.py` check the archived review files. This is a source and
evidence bundle rather than a complete installed runtime or a promoted release.
