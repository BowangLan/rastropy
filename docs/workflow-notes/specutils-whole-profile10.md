# Complete Specutils recipe: diagnostic work attribution

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

Revision2 completed the original 24-unit recipe twice: an uninstrumented output
gate, then one instrumented reference call. Both preserved the observed SDSS FITS
input, all original source/imports/continuum fitting/normalization/equivalent-width
computation and both PNG100 saves per call. The independent artifact audit
recomputed the same selected components, input signatures, stdout/stderr/warnings
and four physical PNG hashes against the retained A1 correctness gold. No
candidate hook or Rastropy module ran.

The revision2 raw profile passes its declared necessary accounting checks:
2,057 distinct code entries, unique original recipe root once, all 24 compiled
source units once, finite times and reconciled root/self/outer clock boundaries.
Raw self sum and root-inclusive time are both 0.6950274820000001s; outer elapsed is
0.695292174s, leaving signed +0.000264692s. Nothing is rescaled. These are
**instrumented diagnostic elapsed times**, not benchmark samples, CPU-only times,
pure-Python costs, speed/Amdahl bounds or project coverage votes.

| Emitting owner context | Exclusive diagnostic seconds |
| --- | ---: |
| Matplotlib | 0.302253427 |
| Other installed dependencies | 0.141500884 |
| Astropy, excluding astropy.io | 0.098466154 |
| NumPy | 0.080872459 |
| Standard library | 0.031276021 |
| SciPy | 0.016986689 |
| Astropy I/O context | 0.012396344 |
| Unknown generated source | 0.007266385 |
| Specutils | 0.002919134 |
| Recipe/harness | 0.001089985 |

Builtin/C-call events are disabled, so native and operator work without nested
Python events stays charged to its emitting Python frame. These buckets therefore
cannot establish how much work a Python rewrite or Rust kernel would remove.
`dependent_other` is principally Pyparsing 0.101306291s and Pillow 0.037911399s;
GWCS 0.001740690s, NDCube 0.000315958s and Cycler 0.000226546s are smaller recorded
contexts. The Pillow `_encode_tile` frame includes opaque image encoding; the
Pyparsing parser/cache frames are retained rather than relabelled as NumPy or
spectral science.

The source-backed Astropy target remains the existing constrained-Jacobian wrapper
path: `_wrap_deriv` ran 5 times, recording 0.064566107s exclusive context and
0.105114721s inclusive context. In the selected unconstrained branch it wraps the
original model derivative using array construction, weighting, per-row ravel and
array reconstruction. `fit_generic_continuum` inclusive 0.142922253s,
Astropy's fitter unit-support wrapper 0.137052253s and `_run_fitter` 0.135195758s
are **nested, nonadditive** details. This points to the existing guarded assembly
prototype rather than proving a need to replace the optimizer or general Quantity
machinery. Its previous complete-recipe paired timing (archive file `../specutils-whole09/README.md`)
remains inconclusive; this profile supplies no new speed qualification.

## Why the first profile is rejected

Original preparation 4aaa/profile01 passed both complete selected-output gates but
its accounting failed materially: self sum 0.847994187s exceeded outer 0.759161447s,
and the uniquely named recipe root was missing. Its raw report/pstats and original
source/review are sealed in this bundle. Owner totals merely summing those same
numbers did not prove nonoverlap; no rank or fraction from that run is accepted.

One separately authorized tiny installed-font experiment compared 8 variants of
bound/unbound FT2Font calls, default/nanosecond timers and builtin events on/off.
Bound methods with builtin events enabled lost the Python root under both clocks;
unbound calls and all builtin-events-disabled variants retained it. All 8 actual
font outputs matched, with no astronomical input, network or Astropy/Rastropy
import. This verifies a narrow instrumentation mechanism/remedy consistent with
[pybind11 issue5600](https://github.com/pybind/pybind11/issues/5600), not a complete
reconstruction of the first run's 88 ms excess. No old numbers were repaired.

Revision2 changes only the diagnostic: `builtins=False`, identity-preserving raw
`getstats` entries/child links before optional lossy pstats export, and root/source
counts plus 1 microsecond reconciliation admission. Distinct code objects sharing
(filename,line,name) labels remain separate. It passed 19 bounded stdlib/source
checks before the actual full reference gate. Frozen original recipe/setup and
1024MiB sampled-RSS/768MiB remaining/1792MiB entry/.25s polling policy remained.
The actual monitor recorded 89 samples,212418560B sampled peak and no cleanup error.
Soft polling is not a hard RAM bound.

## Evidence and limits

Machine summary (archive file `summary.json`), source/origin index (archive file `source-index.json`),
exact evidence archive (archive file `evidence.tar.gz`), builder byte proof (archive file `builder-verification.json`)
and checksums (archive file `SHA256SUMS`) retain invalidR1, its stdlib investigation, the tiny
font proof, R2source/review, actual raw reports/profiles, outputs, commands and
monitor logs. The selected original docs/source, input FITS, locked profile metadata,
original callable/comparator and exact dependency source examples are included.
Installed environments, wheels, bytecode/cache trees and old entire correctness
archives are excluded; their precise inventories/pins and existing durable links
remain. The private prototype (archive file `../../prototypes/specutils-jacobian09/README.md`)
is matched preloaded state only in this reference diagnostic.

Source: Specutils 2.5.0 commit 83e8b94eb3c46e16ad62c856470b90d8cd374bcc,
[original tutorial](https://github.com/astropy/specutils/blob/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/docs/index.rst#L83).
Source/output/storage comparison is the inherited **selected final component**
contract. Raw graph differences, diagnostic addresses, omitted intermediate state
and discarded final equivalent-width return remain visible. The original scalar
is computed/discarded, not recomputed for this observer. Equal omissions remain
unknown; no full-state equivalence claim follows. The same warmed imports/default
fitter/global caches are shared across these two fresh-namespace calls. Profiling
is perturbative and builtin-disabled ownership is coarser than native-call
attribution. There is no paired-noise qualification, new speed claim or 90% coverage
claim in this publication.
