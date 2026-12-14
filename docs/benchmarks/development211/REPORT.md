# Kepler-69 transit searches with the original Astropy classes

Both searches in [Lightkurve's Kepler-69 tutorial](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
ran in Rust. The recorded state and outputs matched Astropy across all **17 code
cells** in the [development run](raw/comparison-fixed.json) and a
[separate installed-wheel run](raw/wheel-comparison.json). The
[ten-project benchmark](../../workflow-mix.md) still has **0 of 10 projects**
with a qualified 100× end-to-end result. Its target is nine. Equal project
weights provide a reproducible engineering test. Population coverage is unknown.

The [working wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
targets CPython 3.12 on Linux x86-64 with glibc 2.38 or later. It uses the
existing 0.13.0 development version. Use the SHA-256 below to distinguish it
from previous builds. Nothing was published to a package registry.
The [source distribution](rastropy-0.13.0.tar.gz) supports builds with uv,
Rust and a C linker. The packaged source build reproduced all 47 files in
the wheel's `rastropy/` directory, including the extension.
The [API and numerical domain](../../transit-search.md) describe how to enter
the opt-in scope, use original classes and select the reference backend.

## What the notebook covers

The earlier [384 MiB runs](../development209/REPORT.md) stopped during cell 11.
A separate 1 GiB run completed the original notebook and the candidate. Sampled
peak process-group RSS was 424,734,720 and 426,987,520 bytes respectively.
The original launch first rejected changed host libraries. The host-specific
run recorded those changes and rechecked the pinned inputs. No earlier result
was overwritten. The portable wheel replay uses ordinary subprocesses with
no RSS cap.

Both roles use the [saved search result](../development209/raw/kepler69-query209/search-table.ecsv)
and [17 MAST products](../development209/raw/kepler69-acquisition209/result.json).
The replay returns the pinned table through Lightkurve's SearchResult, uses
the actual cache and FITS readers and rejects unexpected Requests calls. The
cells stitch and flatten the light curves, remove outliers, run two searches,
mask the first signal, build transit models, fold, bin and plot. The two
10,000-period grids peak at **13.721772177217725** and **242.46664666466646**
days. These are grid maxima.

At each cell the reader checks the raw code, scientific namespace snapshot,
warnings, errors, standard streams and display data. Each role records
15,836 numeric array references, 539 distinct NPY files, 17 object arrays
represented by typed values and nine inline PNGs. The scope accepted two
calls, declined zero and restored the binding. IPython ran the original
inline magic. Process startup warnings are retained separately in the logs.
The clock fields are intentionally excluded from equality.

This is empirical validation. The observer records selected live types,
units, layouts, flags and aliases. Reloading arrays verifies numerical bytes
and shapes. It cannot reconstruct historical alias graphs. Live service
behavior, arbitrary frontend interactions, memory addresses, all hidden
state and floating-point status equivalence remain open. The first reference
run spent 38.348 s of 64.158 s of cell wall time in the two search-and-plot
cells. Even eliminating both cells would bound speedup at about 2.49×
**if all remaining costs stayed fixed**. These single-run clocks are diagnostic.

## Generated grid results

The synthetic light curves use irregular sampling, heteroscedastic noise and
an injected dip. The [audit](AUDIT.json) reopens every saved grid, checks the
ordered output mapping including all eight arrays, compares binary payload
identifiers, and independently recomputes medians and paired bootstrap intervals.
All three corrected grids returned the injected period at maximum power.

| Input | Samples | Periods | Sample-period pairs | Result |
| --- | ---: | ---: | ---: | --- |
| [Medium](raw/fixed-medium.json) | 100,000 | 256 | 25,600,000 | Exact outputs, 12 timed rounds |
| [Large](raw/fixed-large.json) | 1,000,000 | 1,024 | 1,024,000,000 | Exact outputs, validation only |
| [Super](raw/fixed-super.json) | 2,000,000 | 4,096 | 8,192,000,000 | Exact outputs, validation only |

The [medium measurements](timings.html) include candidate scope construction,
entry, the public call and exit. They exclude fixture creation. Linux x86-64,
CPU 1, one numeric thread, Python 3.12.16, NumPy 2.5.5, Astropy 7.2.4,
seed 20261206, one warmup and 12 shuffled rounds were used. Each round
included two calls to the same original implementation and one candidate call.
The observed medians were 771.35 ms for Astropy and 274.26 ms for Rastropy.
The ratio was **2.81×**, with a paired bootstrap 95% interval of 2.39–3.30×.
The original/original ratio of 1.0423 passed the runner's ±5% point screen.
Its interval of 0.9147–1.1928 extends outside that band. Treat the magnitude
as provisional. The larger tiers have no timing claim. The launch script
misread the large gate's successful `validated` status as an error. A separate
command completed the outstanding super gate without repeating the medium run.

### Boundary counterexample

The [original regression](raw/wrap-regression.log) sets the trial period to
the next binary64 number above 0.007 with oversampling three. The quotient by
the bin width rounds to exactly three. The final wrap read then aliases the
first wrap write. Bulk copying produced a different transit time. The current
kernel performs the writes in the reference order. The original
[notebook run](raw/comparison.json) and [medium run](raw/medium.json) happened
to agree on values despite this defect. That earlier speed ratio also failed
the A/A point screen. All corrected grid results were obtained after rebuilding.
The [reasoning about tie order](../../transit-search.md#correctness-argument-and-limits)
is conditional on the stated arithmetic assumptions.

## Which APIs recur in public projects?

The [scanner](../../../benchmarks/downstream_imports.py) verifies three
[source archives](../../workflow-evidence/source-index.json), parses the
selected projects' Python files and checks original and prefix-replaced import
targets in the same process. It does not execute downstream source. The
[base environment](downstream-imports.json) had 256 literal sites in 49 files
with 141 distinct module/member forms. Of these, 137 resolved in Astropy,
and all 137 resolved in Rastropy. 116 were shared objects and 21 were distinct.
In the [Lightkurve profile](downstream-imports-lk.json), Matplotlib made two
additional WCSAxes imports available. Two conditional legacy cosmology imports
were unavailable in both libraries.

Both import forms for the same dotted path count once per project. All ten
projects import `astropy.units`. Four each import `SkyCoord`, `Time`, `WCS`
and `astropy.io.fits`. Files per project vary. Conditional and private imports
are included. Dynamic imports, method calls, notebooks and RST files are
outside these counts. The retained Specutils excerpt ends inside a docstring,
so the scanner parses through its last complete top-level definition at line
160. The [full upstream file](https://github.com/astropy/specutils/blob/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/specutils/fitting/fitmodels.py)
matched the retained prefix and has all four Astropy import statements on lines
6–9. Its SHA-256 is `c45d44b850af417921454920a61fc696057393d91b3d3f7cff756742d9220afd`.

Import resolution, object identity, behavior and acceleration are separate.
The [API inventory](../../api-inventory.md) classifies 25 of 103 selected
entries as directly guarded and 15 as partial or derived. The remaining
63 use Astropy. Neither list measures the fraction of astronomers served.

## Reproduce the checks

Run from the repository root with Python 3.12. The [portable verifier](verify.py)
extracts the hash-pinned [archive](observations.tar.gz) to temporary storage.
It checks three comparison pairs, six grid records, 98 source hashes per
measured revision, notebook sources, all NPY payloads and the wheel's native
and Python files. The archive contains historical host paths as provenance.
The reader uses relative paths and never imports archived binaries.

```sh
uv sync --locked --python 3.12 --extra benchmark-data \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
D=docs/benchmarks/development211
uv run --locked --no-sync python -B "$D/verify.py"
uv run --locked --no-sync python -m benchmarks.downstream_imports \
  --output benchmark-results/imports.json
uv run --locked --no-sync pytest -q tests/test_transit_search.py \
  tests/test_transit_replay.py tests/test_downstream_imports.py
```

For a fresh notebook comparison, use the separate [uv profile](notebook/uv.lock)
and a fresh output directory. The profile installs the wheel into an isolated
target used only by the candidate. This example uses the retained development
wheel. To test a new release build, supply the corresponding wheel path.
The second command is optional and expensive.

```sh
D=docs/benchmarks/development211
W="$D/rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl"
uv run --locked --project "$D/notebook" --python 3.12 python -B \
  "$D/notebook/replay.py" --wheel "$W" --output benchmark-results/kepler-pair
uv run --locked --project "$D/notebook" --python 3.12 python -B \
  "$D/notebook/measure.py" --wheel "$W" --rounds 7 --warmups 1 \
  --output benchmark-results/kepler-timed
```

The [notebook timing command](notebook/measure.py) starts three fresh
interpreters per round in seeded random order. Each original is independently
compared with the candidate before the round is accepted. It includes process
startup, cached input checks, scope costs, all cells, display production,
snapshot serialization and shutdown. Parent comparison and environment
installation are outside the clock. These times include measurement overhead.
Allow roughly 60 MiB per role on this profile. Fewer than five rounds yield
no speed ratio. Longer runs retain all samples and resample paired rounds.
The command grants no automatic project vote.

The [recorded protocol check](raw/wheel-timings.json) ran one round without
warmup on CPU 1 while tests used other cores. The original, wheel and second
original completed in that order. Each original matched the wheel at all
17 cells. This checks the measurement path only. The [timing records](raw/timing-records.tar.gz)
share the 539 identical NPY files already present in the primary archive.
The reader rechecks every role against its own manifest.

The [grid instructions](../../transit-search.md#reproducing-the-generated-searches)
use the ordinary benchmark runner. Its memory estimate and expensive-case
switches are separate from the historical notebook memory limit.

## Verification and remaining failures

The [integrated run](raw/full-integrated.log) passed 8,879 tests and 389
subtests with 11 warnings. It used the locked base environment with the
Lightkurve profile appended and the checksum-verified 14,280-row Kepler input
for the separate binning tests. The [transit and import tests](raw/transit-complete.log)
passed 171 checks, including 86 added after collection of the integrated run.
Counting unique test identifiers across those two XML files gives 8,965.
The [installed wheel checks](raw/wheel-qa.log) passed 115 tests. Rust passed
[125 unit tests](raw/rust-tests-linked.log), strict Clippy and formatting.
Maturin still enables PyO3's extension-module feature, while ordinary Cargo
tests now link to Python.

The [earlier broad run](raw/full-tests-lk.log) had three failures and two
missing-data skips. The new BLS binding needed to join the alignment and
read-only buffer inventory. The photometry worker test still assumed four
trailing arguments after a ZTF batch-size parameter was added. Both checks
were corrected. The optional Lightkurve tests now collect separately when
the dependency is absent and run in a locked Python 3.12 CI step. The
[observed Lightkurve run](raw/mission-observed.log) passed all 33 checks.

**The x87 metadata discrepancy is unresolved.** A strict legacy guard check
failed at byte 22 of the saved environment key. A separate pipeline run
failed to establish a nonzero seed before calling the guard. The final
integrated pass does not erase either observation. In the additional
[controlled probe](guard_witness.py), 4 of 384 guard observations changed
opaque x87 metadata. The 384 adjacent captures and 384 direct restores each
matched. The four guard differences occurred without a counted switch.
The [raw images and counters](raw/guard-witness.json) also include zero
seeds and sleep controls. They establish neither causation nor a general
state-preservation guarantee. No bytes were masked in the strict tests.

The global MAD guard originally rejected this build and the updated system
math library. Before extending the allowed binary pairs, isolated tests
passed [346 scalar checks](raw/mad-staged.log) and
[377 multidimensional checks](raw/mad-staged-nd2.log). The guard still
rejects untested combinations. Other compiled binaries may use the Astropy
fallback. A different native build must be measured separately.

The first repository-wide source build was stopped during Cargo's file
enumeration. The [source packager](../../../scripts/build_sdist.py) stages
only the 84 library inputs, checks the resulting archive against the source
tree, and permits Maturin to supply the README path in Cargo metadata. The
[payload check](raw/wheel-payloads.json) compares package files, excluding
wheel tags and distribution metadata. Rebuild from the repository root with

```sh
uv run --locked --no-sync python scripts/build_sdist.py
uv build --wheel dist/rastropy-0.13.0.tar.gz
```

## Build identities

- Wheel SHA-256 `08652e2eca4ade1be303ab583d50ca0ab95e7e0379831057cba58b9bee5505bb`
- Source distribution SHA-256 `f80ec73cb75c14aa2b75625b76a7b2e5172d91bd99a3939b7a9fd2727c7274a4`
- Native SHA-256 `ba52132a3b62187ce745d10fe830df986cda58732a7988554e1c952574c35617`
- Grid source SHA-256 `1c6abe8cd7a5167c5c5ae1d85810adbc027bc0ded04a2546a9898753ae71d1aa`
- Observation archive SHA-256 `777154b0655b683b2ae6c3840b958b5d9f58821fe52e7cfb1d097f2ab4b5ea98`

The corrected development replay predates the separate MAD runtime guard update.
The ordinary wheel includes that update and carries the same Rust extension.
The grid source digest predates the portable reader additions and downstream
scanner. The source archive retains the measured revisions.
