# Building catalogs from coordinates in degrees

[Using SkyCoord](../../coordinate-batches.md#numeric-columns) ·
[Final timings](final/METRICS.md) · [Earlier timings](METRICS.md) ·
[Repeatability](REPEAT.md) · [Interactive comparison](timings.html) ·
[Parity and open obligations](PROOF.md) · [Final audit](final/AUDIT.json)

## Results

**The strongest repeated result was ranking an existing target list.**
For 972 high-redshift quasars, the corrected wheel took 6.97 ms against
589.0 ms with Astropy. The ratio was 84.54× with a paired 95% interval
of 76.56–90.65×. The earlier wheel measured 76.49×. The vectorized
control took 10.81 ms on the corrected run, narrowing the advantage to
1.55×. The rank order was identical. An independent calculation differed
by at most 1.60 × 10⁻¹⁴ degrees.

**Reading the catalog gives a different result.** With Table.read,
the earlier estimate was 14.94×. The corrected run took 0.439 s against
6.722 s, a 15.32× point estimate. Its duplicate reference medians
differed by 7.1%, making the corrected result inconclusive. Peak RSS
was 204 MiB with Rastropy and 543 MiB with Astropy. This measurement
combines table reading and coordinate construction. It cannot assign
the entire gain to the new constructor.

Eight of 16 corrected cases cleared the faster screen, seven were
inconclusive, and one had known CPU contention. Two cleared the screen
in both builds. None met the 100× requirement. In particular, the
4,194,304-row float64 measurements disagree materially across runs
(2.61× and 12.54×, with disjoint intervals). Do not use one run as a
general throughput estimate.

When starting with degree columns, use one vectorized constructor if
the analysis permits it. At 100,000 rows the direct control was around
30 times quicker than constructing a list of 400 small SkyCoords through
the accelerated scope. When the caller already holds separate SkyCoords,
the list constructor avoids re-parsing every target. The
[example](../../../examples/sdss_quasars.py) reads the original file and
keeps the catalog vectorized throughout. This is an untimed correctness
example, separate from the grouped measurements.


## What changed

A [profile](raw/profile.log) of the [preceding build](../development223/REPORT.md)
showed that collecting 512 input blocks with 4,194,304 positions took
about 76 ms. Reparsing an already packed list took about 700 ms in a
separate probe. The probes overlap and have very few samples. They
identify where to investigate and do not enter the timing verdicts.
This follows the [fast-anything approach](https://github.com/EL4CTEO/fast-anything)
of profiling, replacing a hot operation and checking it against the
original behavior.

The new [Rust code](../../../rust/src/sky_batch.rs) checks degree pairs
and the bounds of every component in a homogeneous list. The
[frame builder](../../../src/rastropy/coordinates/_batch.py)
copies validated arrays into the proper angle classes, installs a fresh
representation and uses Astropy's single-frame initializer. Existing
column inputs avoid both the list assembly and the general parser.
Unsupported values and signatures still go to Astropy.

The first wheel's import populated a private angle cache before the
first scoped call. The [corrected build](final/) eliminates the unused
eager matrix calculations. The Rust extension is byte-identical.
The source comparison allows two changed Python modules, including
a public docstring, plus two new fresh-interpreter tests. Both sets of
timings are preserved. Use the wheel inside `final/` for this revision.

## Why these workflows

The [official SkyCoord guide](https://docs.astropy.org/en/stable/coordinates/skycoord.html)
describes scalar, array and frame inputs. The [Astropy project paper](https://arxiv.org/abs/2206.14220)
and [public project evidence](../../workflow-mix.md) motivate a balanced
engineering test across ten independent projects. To pass, nine must each
meet the correctness and 100× requirements for the complete recipe.
These catalog studies contribute no project votes. The
[ledger](../../workflow-replay/execution-status.json) remains at 0/10.
The [API inventory](../../api-inventory.md) has 32 guarded, 17 partial and
54 reference entries out of 103. This change expands the domain of
entry 11. Neither inventory establishes the share of astronomers' time
or the requested 80–90% coverage of common functions.

We inspected all 22 direct SkyCoord calls found across four projects
in the [49-file sample](../development218/DIRECT.md). The
[classifier](call_forms.py) checks the retained source digests and
examines the exact syntax tree at each [call site](forms.json).
There are two literal degree pairs, six degree pairs with run-time
arguments, four pairs without explicit units, four single arguments,
five other bindings and one unpacked call. Syntax alone cannot
establish shapes, metadata, eligibility or call frequency.

Both literal calls in [Gammapy's spectral analysis tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py#L156-L176)
match the new route. We also checked [Gammapy event access](https://docs.gammapy.org/2.0/user-guide/dl3.html)
on four [H.E.S.S. Crab observations](../../data-discovery/gammapy-input146/README.md).
The installed implementations of [EventList](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/data/event_list.py#L258-L281)
and [DataStoreMaker](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/data/data_store.py#L711-L740)
match the retained source hashes. The [downstream check](gammapy_calls.py)
uses the original classes and methods, including imports made before
entering the scope.

| Operation | Numeric Rust calls per observation | Compared outputs |
| --- | ---: | --- |
| EventList.pointing_radec | 1 | Pointing components and frame |
| EventList.radec | 0 | Event positions, types and metadata |
| EventList.offset | 1 | Offset array, with one accelerated pointing |
| EventList.galactic_median | 0 | Median direction |
| DataStoreMaker.read_events_info | 1 | Four pointing fields in two frames |

The [observations](final/calls.json) include all 30,129 events. In a
separate [selection test](hess.py), a strict 0.2° cone about ICRS
(83.63°, 22.01°) retained 1,131 events. FITS Columns use big-endian
float32 and carry names, so event construction delegates to Astropy.
A separate plain float32 representation uses Rust, loses the column
metadata and changes byte order. A semantically equivalent dtype
descriptor obtained by `newbyteorder` can also miss the exact native
descriptor check. These are untimed checks. No spectrum fit, background
estimate, exposure or full Gammapy analysis is claimed here.

## Measurements

We used all 105,783 rows of the [SDSS DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
described by [Schneider et al.](https://doi.org/10.1088/0004-6256/139/6/2360).
The [standard driver](../../../benchmarks/sky_batch.py) preserves input
order and splits at each change of the 0.25° right ascension bin, giving
1,191 consecutive groups. A strict 10° cut about ICRS (180°, 30°)
selects 3,985 objects. An additional redshift cut z > 2 selects 972.

| Case | Where the clock starts and stops |
| --- | --- |
| SDSS · Table.read | Read gzip in fixed-width format with three of 74 fields, find boundaries, construct and combine groups, calculate separations and both masks. The candidate uses the local Table reader and original scoped SkyCoord. |
| SDSS · loadtxt | Read two columns using NumPy in both arms, group, construct and combine, calculate separations and the angular mask. |
| SDSS · prepared | Start with existing groups, combine and calculate the angular mask. |
| SDSS · rank | Start with 972 individual high-redshift SkyCoords already selected. Assemble the list, calculate distances and return a stable ordering. No file or group preparation in this timing. |
| Float64, Float32 | Construct one SkyCoord from two existing degree arrays. |
| List | Assemble existing SkyCoord blocks. |
| Build list | Split the existing arrays at fixed boundaries, construct every block and assemble the list. |

Simulations draw centers and Gaussian offsets using seed 20261216.
Medium, large and super use 400 × 250, 500 × 2,000 and 512 × 8,192
positions respectively. A float32 value rounded to 360 is reduced
modulo 360 before all four implementations see it. The simulations
model grouped catalogs and do not represent additional observed surveys.

The vectorized control reads numerical columns, gathers components
directly when supplied objects and builds one coordinate array. For
the direct-column cases it uses the public ICRS constructor followed
by a SkyCoord with `copy=False`. In both file cases it uses NumPy
loadtxt. All implementations return the same checked outputs in each
case. File cases include local parsing with the schema prepared and
the file already available in the OS cache. They exclude download,
schema discovery, Python startup and package import. The candidate's
coordinate scope entry and exit are timed.

## Measurement design

The [campaign](campaign.py) runs under uv with locked dependencies,
CPython 3.12, Astropy 7.2.4 and NumPy 2.5.5. Each role runs with
one logical CPU and numerical thread limits set to one. The first
campaign ran list and survey cases on CPU 0 and direct arrays on CPU 1.
The [replication](final_campaign.py) ran survey cases on CPU 0 and
simulations on CPU 1. Other tests and builds ran concurrently on the
same host. Affinity does not isolate memory bandwidth, caches, frequency
scaling or scheduler pressure. A [known CPU overlap](final/CONTENTION.md)
excludes one prepared result.

Each standard timing round shuffles two unmodified Astropy calls,
Rastropy and the vectorized control. There is one warmup and 19, 15 or
11 measured rounds per simulated size. SDSS prepared, loadtxt and Table.read
use 15, 13 and 11 rounds. The [ranking driver](targets.py) uses two
independently shuffled blocks of all 24 permutations of the four roles,
with a separate gate and warmup. It hashes every measured output outside
the clock. The standard cases retain complete gate arrays and metadata,
dispatch counts, ordered timing journals and separate peak RSS workers.
The rank case has no RSS worker.

Ratios divide median reference seconds by median candidate seconds. The
95% intervals come from 2,000 paired resamples of whole rounds. The
faster screen requires at least five rounds, duplicate Astropy median
ratio within 5% of one, gain greater than both 5% and twice the observed
baseline drift, and an interval wholly above one. The 100× threshold
additionally requires a lower bound of at least 100. These are
per-case comparisons with no multiple-testing correction. Wide
intervals, disagreement across runs and unstable controls limit the
claims. A separate two-process [previous-wheel diagnostic](METRICS.md#previous-wheel-diagnostic)
had a baseline ratio of 0.718 and was inconclusive.

The development preflights retain a harness variable collision and a
control ownership mismatch. The fixes used distinct variables for
dispatch and output expectations and made the control return contiguous
column views. The [final preflight](raw/survey-third.json) passed the
same ownership check. No preflight contributes timing samples.

## Reproduce

The [corrected wheel](final/rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
passed [11,743 repository tests](final/raw/full.log) plus 389 subtests
with 11 warnings. The [earlier wheel](raw/full.log) passed 11,741 tests
and 389 subtests. The unchanged Rust code passed [151 tests](raw/rust.log).
The [selected Astropy tests](upstream.py) passed in both the original
and alternate import environments, 51 in each with 426 deselected and
a marker warning. This subset includes reference fallbacks. Both source
archives rebuilt to the same 54 installed package files as their
corresponding wheels. The [77 evidence checks](reaudit.log) exercise
corrupted timings, ordering, gates, arrays, masks, state and input
identities separately from the library suite. The checked code passed
Ruff lint and the modified files passed formatting checks. An unrelated
workspace-wide formatting scan also identified ten pre-existing files
outside this change.


Run from the repository root. The recorded wheels are CPython 3.12,
Linux x86-64, manylinux 2.38 release builds. Use the pinned versions to
exercise the same guard. Installing the project on a new system requires
a Rust toolchain and access to packages or a populated cache.

```sh
uv sync --python 3.12 --locked --extra benchmark-data
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -m pytest -q tests/test_sky_degree_columns.py \
    tests/test_sky_batch.py tests/test_sky_batch_benchmarks.py
uv run --locked --no-sync python -m examples.sdss_quasars
uv run --locked --no-sync python -m examples.sdss_quasars --astropy
```

The [example checker](check_example.py) compares row indices, all
separations, positions, redshifts and units. The [first check](final/raw/example.log)
attempted to call `tobytes()` directly on an Astropy Angle, which is
unsupported. The [corrected check](final/raw/example-fixed.log) compares
the units and the underlying numeric bytes separately.

To inspect the evidence without rerunning timed computations, keep
the two archived builds, original survey files and the retained public
source archives in place. The audit scripts require assertions enabled.
They check saved data, gate results, event order, intervals, software
identities, XML counts and the source distribution rebuild. The
[additional verifier](verify_final.py) also compares saved arrays and
test names across builds.

```sh
study=docs/benchmarks/development224
(cd "$study" && sha256sum --check --quiet SHA256SUMS)
uv run --locked --no-sync python -B "$study/verify.py" --require-green
uv run --locked --no-sync python -B "$study/verify_final.py" --require-green
uv run --locked --no-sync python -B -m pytest -q "$study/test_verify.py" "$study/test_extra.py"
```

The [replay runner](replay.py) installs the chosen local wheel with
`uv pip` into a fresh folder and checks the archived harness source
digest before use. Each command requires a new destination. The original
hardware profile used CPUs 0 and 1. The launcher relies on Linux
`taskset` and on those CPU numbers being available. Use a quiet machine
with ample memory and run the groups serially. The original host was
shared, so identical timings are unlikely.

```sh
study=docs/benchmarks/development224
for group in survey rank columns lists check
do
    uv run --locked --no-sync python -B "$study/replay.py" "$group" "benchmark-results/new224-$group"
done
```

Use `--earlier` for the first build. The additional `paired` case
requires that flag and the preceding study's wheel. The developer
suite [launcher](final/full.sh) includes local paths for an optional
Lightkurve environment and a Kepler input. The Gammapy probes used the
separate [Gammapy 2.2 environment](../../data-discovery/gammapy-input146/README.md)
with this wheel on the Python path. Neither optional project is required
to verify the archived results. The [source snapshots](final/sources.tar.gz)
and [tests](final/tests.tar.gz) are separate from the wheel. Checksums
are local integrity records and are not signed attestations.
