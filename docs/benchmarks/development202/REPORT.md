# Development 202: original-import Lightkurve binning

The working tree now reaches genuine released Lightkurve 2.6.0 default binning
through aliases imported before scope entry. The experimental public context
`rastropy.accelerate_binning_pipeline()` owns the existing Astropy aggregate
function's code and supported original index relabeling. Original classes,
mission time, bin construction, default `nanmean_reduceat` and Lightkurve
`rmse.reduceat`/`nanstd.reduceat` remain reference operations. No new Rust
numerical algorithm or wheel release is introduced by this bridge.

The selected engineering denominator remains the ten projects in the existing
workflow mix. The two unfolded observed cases here are adjacent Lightkurve
operations, not completion of the selected Kepler-69 search/fold/transit recipe.
They add **zero project votes**. The 100×/90% objective remains unmet.

## Closed correctness evidence

The final core cohort passed **457 checks** and the isolated optional-dependency
profile passed **106**, including observed Kepler tests. These cohorts precede
the CLI source-root integration patch. Its separate **11 focused checks** passed,
including both complete observed cases. Earlier
failed cohorts and source variants remain historical evidence retained
in the final evidence archive. Prior 201 Rust results belong to that
source boundary; they are not a newly executed 202 Rust cohort.

The final preparation-cache source completed six fresh whole roles: A1/A2/R for
each recipe. Independent stdlib readers checked all saved NPY headers and full
payloads, **462 typed array references per recipe, 924 total**. Input state,
complete outputs and matched import/read/bin warning observations were retained.
Live class/alias/native-dispatch/restoration facts are source-bound producer
observations, not independently reconstructed Python object graphs.

| Complete recipe | Input | Output | Candidate reach |
| --- | --- | --- | --- |
| Genuine held `curve.bin()` | 14,242 rows, all 25 reader columns | Original `KeplerLightCurve`, 20 rows, all 27 columns | Four native indexed gathers; two literal no-gap decisions |
| Genuine held `curve.bin(time_bin_size=20*u.min)` | Identical complete input | Original `KeplerLightCurve`, 701 rows, all 27 columns | Four native indexed gathers; two native gap blocks, each processing 96 gaps |

The unchanged physical input is 1,457,280 bytes, SHA-256
`b648bf31893ab3eca26260d6c3077ac0e650b712823ae1134381d356fdf64cba`.
The original Lightkurve default reader quality policy selects 14,242 of 14,280
rows. No candidate-side data trimming or missing-value removal occurs. BKJD/TDB,
all columns, full quality-mask metadata, aliases and FITS header/Undefined values
remain in the observations. Binning warnings were empty; the same upstream
optional-tpfmodel import warning is retained for all roles.

Closed reader locators before publication:
`benchmark-results/development202/wholecache-unfolded_default_bin-readback.json`
and
`benchmark-results/development202/wholecache-unfolded_documented20min_default_bin-readback.json`.
The archive preserves these bodies under the same relative names in `raw/`.
Its internal manifest maps every original locator to complete CAS bytes.

## Source argument and limitations

The function object's identity, defaults and original globals remain unchanged.
Only the gap loop's AST statement is replaced; all 30 other statement ASTs and
source locations are checked unchanged. The helper is a constant in temporary
code, holds a weak owner, and retains literal-loop forwarding for inactive or
foreign frames. No helper global is injected or deleted. Foreign code drift is
preserved on exit, marked unresolved restoration and reported without replacing
a body exception. Explicit scope lifetime remains observable by reflection.

Unsupported runtime/source/numerical policies enter passively. Unknown reducers
use the literal gap at its original workpoint, although earlier index work may
have accelerated. Scope records count reached workpoints only. A private
source-certified capability extends index support only to genuine already-loaded
Lightkurve BKJD/BTJD classes; default index admission is not replaced by a broad
mission-format allowlist.

Immutable preparation caches hold authenticated source/configuration/templates;
each owner retains fresh helper/code/counters. Current source identities and
bindings are rechecked. They store no user arrays or scientific bin outputs.
The production contract remains conditional on stable ordinary runtime/input
state, default qualified numeric controls and finite helper resource bounds.

Finite empirical comparisons and source arguments do not prove universal
floating-point equivalence, full FENV/errno or hidden state, allocation/GC/refcount
timing, signals/traps, reflection, arbitrary mutable-private-object graphs or
all supported failures. Folded TimeDelta, TESS, multi-product collections and the
missing-error nanstd branch still require complete workflow gates. Public usage
in documentation establishes a concrete API route, not frequency among
astronomers. [Official Lightkurve API](https://lightkurve.github.io/lightkurve/reference/api/lightkurve.LightCurve.bin.html),
[pinned 2.6.0 implementation](https://github.com/lightkurve/lightkurve/blob/v2.6.0/src/lightkurve/lightcurve.py).

## Closed fixed benchmark results

The optional `benchmarks.lightkurve` CLI measures the two genuine resident-input
operators above. Original read/import/source observation work stays outside
clocks; every R call includes fresh owner construction, entry and exit. Three
preflight calls and one warmup per role precede twelve balanced rounds, yielding
42 retained outputs and 36 timed samples per case. The two cases retained
84 complete calls and 72 primary timing samples. All six orders appear twice,
seed 20261209; there are no outlier removals or automatic retries. Input/output
observations, actual counter baselines and external resource closure are checked
before qualification. GC controls are matched across roles.

| Case | Wall ratio | Paired 95% speed interval | A/A 95% interval | Verdict |
| --- | --- | --- | --- | --- |
| All-default unfolded bin | 1.72380× | [1.39870, 1.95514] | [0.85746, 1.18074] | inconclusive_AA |
| 20-minute default-mean unfolded bin | 1.92788× | [1.59218, 2.32153] | [0.84041, 1.23477] | inconclusive_AA |

Both external trees closed without resource violations or retries, in
73.69735 and 77.22837 seconds, at peak sampled owned RSS 289,894,400 and
293,797,888 bytes. A separate standard-library reader reproduced every
42-call matrix, every exact selected output and 84 input snapshots, all raw
clock fields and statistics: **6,517 typed array references each, 13,034 total**.
The observed ratios are descriptive; neither run qualifies a performance claim. The entire A/A interval must
lie inside [0.95, 1.05], and a 100× local threshold additionally requires the
speed interval's lower bound to reach 100. Resource policy is CPU1/thread1,
384 MiB sampled owned RSS, 512 MiB entry reserve, 1,200 seconds, 512 MiB artifacts.
A source-root checkout overlay is explicit and checked; it performs no install
or environment-file changes. The 11 passed benchmark CLI checks remain a
separate cohort from the closed core/profile/whole-role observations.

No speed, release, full-suite, full-state or population-coverage qualification
is claimed. Both original-original screens failed without adjustment or retry.


## Retained development failures

The first optional-profile QA attempt stopped with five collection errors because
the dependency-only uv profile did not contain Rastropy on its Python path.
No assertions ran in that cohort. The next source-path cohort had 18 failures
and 68 passes: sixteen failures exposed the genuine Time class ABCMeta guard
mismatch, and two tests overcounted native replace_rows calls for an explicitly
gapped sliced index. The mission guard and those expectations were corrected
before the passing 86, 106 and 457-check cohorts and final six-role gates.
All original plans, stdout, sources, exact statuses and diagnostics remain
retained. They are not counted as passing parity evidence.

The separate explicit-source CLI patch then passed 11 checks, including both
full observed recipes, before either measurement began. It adds checked
`--source-root` origins to the dependency-only profile without editing `.pth`
files or requiring Rastropy distribution metadata. The same release native
binary is used throughout (SHA-256
`b3b9e3f4ccc964e806738fab16e6b40c51e787ce256daa6e93d9fbea33cce0f2`).
The earlier 109 Rust tests remain attributed to development201, not a new build.

## Replay and evidence boundary

`MANIFEST.json` pins the deterministic `evidence.tar.gz`. The archive contains
all actual science/QA/measurement controller directories, failed and corrected
source variants, all raw cases, native source/binary, uv/Cargo metadata, optional
profile lock and selected distribution receipts. It includes the exact original
observed FITS file as a producer-source input; full external Python environments
are hashed locators rather than copies. Prior development201 archive and
manifest hashes are checked unchanged. `verification.json` records the separate
offline verification outcome; `VERIFY.md` gives the standalone command.

Offline replay uses only archived bytes and trusted, hash-pinned standard-library
reader/contract/statistics sources. It rechecks full typed NPY bytes, complete
selected descriptors, both three-role cases and both 42-call matrices, including
wall/process/thread statistics. It does not import Astropy or reconstruct a
live runtime. Class identity, execution, warning behavior, ownership and
restoration therefore remain source-bound producer observations; dependency
metadata records do not prove an installed Rastropy wheel.
