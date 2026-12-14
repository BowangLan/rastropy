# Original-object cosmology scope

The working tree provides an explicit scope for calls on original Astropy
`FlatLambdaCDM` objects, including previously imported `Planck18` objects and
prebound public methods:

```python
from astropy.cosmology import Planck18
from astropy.table import Table
import numpy as np
from rastropy import accelerate_cosmology

catalog = Table({"Z": np.linspace(0.02, 0.98, 4096)})
distance = Planck18.comoving_distance
with accelerate_cosmology() as scope:
    result = distance(catalog["Z"])
    counts = scope.snapshot()
assert scope.restored
```

This is an opt-in working-tree API. Construction installs no wrappers. Entry
temporarily wraps three inherited private integral methods on the original
class; exit restores inheritance. Models, public descriptors, realization
identities and registries remain original. Use one single-use scope in one
main-thread Context. Other threads and Contexts retain original calls. Prebound
private integral methods bypass the scope. Reflection can observe the wrappers.

The audited runtime is CPython 3.12 on Linux with Astropy 7.2.4, NumPy 2.5.5 and
SciPy 1.18.1. Unsupported entry refuses; some unsupported private Astropy layouts
can refuse during construction import. These fences are deliberately narrower
than the package's installation requirements.

For the repository's locked environment, select the audited interpreter with
`uv sync --locked --python 3.12.16`. The default interpreter selected by uv may
otherwise differ. A newly built wheel needs its own binary/runtime validation;
the working-tree measurements do not certify that wheel automatically.

The existing bounded native integral engine accepts eligible numeric vectors
with at least 32 elements, ordinarily redshifts in `[0,4]`, subject to its
[physics, warning-policy and canonical-realization guards](cosmology.md).
Scalar and unsupported calls use Astropy. Canonical realization extensions have
their existing additional size/domain guards. Ages use an original scalar
anchor only for the eight admitted realization tuples; general ages remain
original. No persistent model/result cache is added.

Source validation now keeps a bounded memo of immutable compiled source and
default metadata. Every entry still rereads each source file and checks live
code, defaults and bindings. The first entry compiles; later entries can reuse
facts for identical bytes and paths. The memo holds at most 16 files of up to
1 MiB each; Python code/fact overhead and whole-process memory are additional.
This changes allocation lifetimes and warm compilation activity. Auditing,
warnings, tracing and other observers of compilation are outside the declared
ordinary silent-compiler equivalence premise. Cold and warm timings require
separate evidence. [Development210 evidence](benchmarks/development210/REPORT.md)
records validation and measurements; historical ratios supply no new speed claim.

Exact ordinary unitless `Column` inputs can accelerate **distance only**.
The certificate checks numeric contiguous aligned storage, genuine class and
descriptor bindings, empty existing metadata/index state and callback-free
existing weakrefs/info. Unknown state, unitful/masked/custom/indexed Columns and
strided storage decline. The scope does not rewrite the caller's argument.
Column age/lookback calls retain Astropy's literal carriers and arithmetic.

Numerical parity is empirical, with public Mpc/Gyr tolerances `rtol=2e-11` and
`atol=2e-8`; it is neither bitwise quadrature equivalence nor a uniform error
proof. Tests check public carriers, units, flags, warnings/errors, selected input
state, actual native dispatch, fallback callbacks, descriptor drift and cleanup.
Private ndarray age/lookback ownership, complete FENV/errno, temporary/weakref
counts, allocator/GC/OOM behavior, asynchronous interruption and arbitrary
concurrent mutation remain unresolved. No full-state equivalence is claimed.

The current source cache passed 23 focused checks within a 669-test regression
run. A clean CPython 3.12 wheel installed with uv passed 187 selected checks.
The [wheel and SDSS report](benchmarks/development210/REPORT.md) includes
the original audit failures, fixes, and the complete catalog comparison.
The timing baseline failed the stability requirement on every clock.

The earlier source proposal passed 154 candidate tests. A separate uv devprofile
closed four fresh-child import-origin failures with five passing checks.
Working-tree validation then passed all 158 scope/Column cases and 480 other
checks in a 639-case run. Its one failure was an older blanket `timeseries`
module-alias assertion; correcting it to the existing facade contract produced
36 passing compatibility/facade checks, including public class/function/shim
identities. The first corrective test's absent-`__all__` assumption and its
failure are retained too. Ruff passed. Native arithmetic and the native binary
are unchanged. These are selected finite checks, separate from complete suite
or wheel acceptance. They establish no complete public GraphWeb
workflow, speedup, population frequency or additional vote in the fixed ten
project denominator.

## Benchmark entry points

The standard runner exposes `cosmology_original_column_distance` and
`cosmology_original_age_distance`. Both roles use the same prebound original
methods and resident inputs. The candidate clock includes construction, entry,
all public calls and exit. The second case calls original ndarray `age` then
`comoving_distance`; the first constructs an ordinary Column during fixture
setup. Setup and I/O are excluded.

```sh
uv run --locked --no-sync python -m benchmarks.run --tier medium \
  --cases cosmology_original_column_distance cosmology_original_age_distance \
  --output benchmark-results/original-cosmology.json
```

Use `--tier large` or `--tier super` for the predefined larger fixtures. A
`--catalog-fits /path/catalog.fits` supplies every scalar numeric `z` row in
HDU1; `--rows` never truncates that file. Nonfinite redshifts reject fixture
preparation. File format alone does not verify observational provenance, and
these resident-input adapters do not replay the complete source project.

The separate development209 frozen matrix provides a fresh correctness gate,
complete typed artifacts, seven paired rounds, all three clocks, an exact
bootstrap reader and a named NumPy49 algorithm control. Its 100k and 1m cases
passed saved-output checks but failed the A/A stability screen; its 10m case
refused resource preflight before fixture generation. No accepted speedup or
100× claim follows. The six standard-runner adapter checks passed separately;
their initial empty-Counter/list assertion error is retained as test history.
