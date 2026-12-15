# Unit searches in Astropy and Gammapy

Use the [scope guide](../../unit-systems.md) for the supported domain and
proof obligations. See the [timing table](REPORT.md), [interactive chart](results.html) and
[per-round data](measurements.json). Open the chart from a local checkout.
These are additional engineering cases. They add no votes to the
[ten-project study](../../workflow-mix.md).

## Results

All 12 output gates passed. Seven measurements cleared the timing checks.
At 100,000 evaluations, the density calculation took 656 ms in Astropy
and 72 ms in the scope (9.16×). The nebula tracks took 573 ms and 322 ms
(1.78×). Both larger sizes of each application had excessive stock drift.
The super cases establish matching outputs on more than ten million
densities and ten million model-age pairs.

For 1,024 CGS unit lookups, the measured ratio was 319.37×. A developer
who can move the fixed unit outside the loop can do even better here.
The hoisted Astropy control took 16.76 ms against 79.56 ms for the scope.
The scope helps with repeated expressions inside existing third-party code.

## Workloads

* **SI and CGS searches** construct `u.solMass / u.kpc**3` inside a loop
  and read the scale of the selected representation. There are 64, 256
  or 1,024 lookups per timed call. The third algorithm constructs the unit
  outside the loop so Astropy can reuse its existing instance cache.
  Prefer that approach when the calling code controls the unit's lifetime.
* **Critical density** instantiates 32, 64 or 96 fresh
  [evolving dark-energy models](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/base.py)
  and calls `critical_density(z)` on the first 3,125, first 15,625 or
  all 105,783 [SDSS DR7 quasar redshifts](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
  in catalog order. The input is the [Schneider et al. catalog](https://arxiv.org/abs/1004.1167).
  The existing bounded parser reads the redshift column as float32. The
  benchmark widens it to float64 before timing. Model parameters are generated
  independently of the data. This is a parameter sweep without a fitted
  likelihood. Catalog decompression and parsing occur outside the clock.
* **Pulsar wind nebulae** use the original [Gammapy 2.2 PWN model](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/astro/source/pwn.py)
  with new pulsar and supernova-remnant objects on every track. Explosion
  energies are drawn uniformly from 0.85 to 1.15 times 10⁵¹ erg. Each
  calculation solves for the reverse-shock collision and evaluates the
  radius and magnetic field across a geometric grid from 1 to 100,000 years.
  The sizes are 8 × 12,500, 16 × 62,500 and 32 × 312,500 model-age pairs.
  These tracks are simulated. They exercise stellar evolution code in
  Gammapy, separately from its spectral-analysis recipe in the project study.

## Method

The [workload](../../../benchmarks/unit_system.py) uses the
[paired runner](../../../benchmarks/run.py) with seven randomized rounds
after a warmup. Each round includes two calls to the stock implementation,
the candidate and the applicable hoisted control. The candidate enters
and exits a new scope each time. In the computation cases the clock includes
object construction, unit arithmetic, output materialization and sanity
checks. The scope is cold, while the Python process and libraries are warm.
Each gate compares every output byte and captured warning before timing.
The model gates include all densities or all collision times, radii and
fields. Expected search and reuse counts are checked on every candidate call.

The reported ratio divides the median stock time by the median scoped time.
Intervals use 2,000 paired bootstrap samples. A difference over 5% between
stock medians makes a measurement inconclusive. The runner also checks a
noise floor and the interval relative to one. This modest sample on a
shared host cannot establish independence across rounds. The process used
one logical CPU, with library thread limits of one. Separate tests ran on
other logical CPUs. Treat all numbers as host-specific. The extreme
profiles exercised the memory or compute guards. Skips carry no timing.

The public records contain the full result rows and common environment
fields, omitting local installation paths. They retain the SHA-256 hashes
of the original reports and per-file Git revisions. A test-only inventory
change landed during the series. The runner verified the same measured
source digest and release binary in every timed case. The consumer
dependencies are pinned in the [consumer lock](consumer/uv.lock).
`report.py` recomputes the verdicts, ratios, intervals, counts and table.
It checks internal consistency. Reproducing the measurements requires
running the workloads.

## Reproduction

From the root of a clean checkout, use a Linux system with a Rust toolchain
and Python 3.12. The measured build used CPython 3.12.16. Supply an available
CPU number for `cpu`. Use a fresh output directory.

```bash
set -e
study=docs/benchmarks/development265
mkdir -p benchmark-results
out=$(mktemp -d "$PWD/benchmark-results/units-XXXXXXXX")
cpu=2
uv sync --locked --python 3.12
uv run --locked --no-sync maturin build --release --locked \
    --interpreter "$PWD/.venv/bin/python" --out "$out/wheels"
uv pip install --no-deps --target "$out/install" "$out"/wheels/*.whl
export UV_PROJECT_ENVIRONMENT="$out/consumer"
uv sync --locked --project "$study/consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$out/install:$PWD" PYTHONHASHSEED=0 MPLBACKEND=Agg
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
curl --fail --location https://das.sdss.org/va/qsocat/dr7qso.dat.gz -o "$out/catalog.gz"
echo "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db  $out/catalog.gz" | sha256sum -c -
runner=(taskset -c "$cpu" uv run --project "$study/consumer" --locked --no-sync python -B)
for size in medium large super; do
    options=(--tier "$size" --repeats 7 --warmups 1 --seed 20261206 --allow-expensive)
    "${runner[@]}" -m benchmarks.run "${options[@]}" --cases critical_density_grid \
        --sdss-dr7 "$out/catalog.gz" --output "$out/grid-$size.json"
    "${runner[@]}" -m benchmarks.run "${options[@]}" --cases unit_search_si unit_search_cgs \
        --output "$out/search-$size.json"
    "${runner[@]}" -m benchmarks.run "${options[@]}" --cases gammapy_pwn \
        --output "$out/nebula-$size.json"
done
"${runner[@]}" -m benchmarks.run --tier extreme \
    --cases unit_search_si unit_search_cgs critical_density_grid gammapy_pwn \
    --output "$out/guards.json"
"${runner[@]}" "$study/report.py"
cp "$study/report.py" "$study/results.html" "$out/"
"${runner[@]}" "$out/report.py" --extract "$out"
```

The catalog hash pins our observed download. Please follow the
[SDSS acknowledgment guidance](https://classic.sdss.org/collaboration/credits.php).
The repository contains neither the survey file nor a copy of Gammapy.
For a quick check, use `--tier smoke`. Without `--sdss-dr7` the density
case generates redshifts and reports that substitution in the fixture.

## Upstream checks

Each arm ran in a fresh process on the same consumer environment with
pytest 9.2.0 and Hypothesis 6.170.29. The first trial limited pytest
fixture discovery too narrowly, losing Astropy's `fast_thread_switching`
fixture in both arms. The corrected runner loads Astropy's own conftest.
It checks all tests shipped in the installed `astropy.units.tests` and
`gammapy.astro.source.tests` directories. The comparison normalizes the
installation prefix and checks the sorted test names and outcome classes.
The [saved summary](upstream-results.json) includes a digest of each matched
list. We counted three cache hits in the Astropy suite and 16 in Gammapy.
Most upstream tests exercise unchanged code. The focused
[differential suite](../../../tests/test_unit_system.py) exercises replay
directly, including failure and mutation behavior.

```bash
for package in astropy gammapy; do
    for mode in original reuse; do
        uv run --project "$study/consumer" --locked --no-sync \
            --with pytest==9.2.0 --with hypothesis==6.170.29 \
            python -B "$study/upstream.py" "$package" "$mode" "$out/upstream"
    done
done
"${runner[@]}" "$study/compare_upstream.py" "$out/upstream"
```

## Finite grid

The [enumerator](sweep.py) forms 1,920 cases from eight numerators, five
denominators, four exponents, three scales (including adjacent float64
values), two target systems and two equivalency settings. It saves the
reference projections before installing the scope, traverses each batch
forwards and then backwards, and checks the same fields as the unit
differential tests. [Seed 0](sweep-0.json) and [seed 149](sweep-149.json)
refer to process hash randomization. They exercise the same inputs.
Both seeds matched all 3,840 comparisons, with 1,800 successful input
cases and 120 expected conversion failures each. There were 1,762 actual
reuses per seed. The digest covers case labels and outcome types. Numeric and object-state
comparisons run in process. Exhausting this finite grid leaves other
combinations and ambient conditions unproven.

Run the following separately in the root project's test environment.

```bash
for seed in 0 149; do
    PYTHONHASHSEED=$seed uv run --locked python -B docs/benchmarks/development265/sweep.py
done
```

## Host diagnostics

A local installed-wheel run reported an intermittent difference in an
existing time-series test that compares every stored byte of the x87
floating-point environment. An isolated run reproduced the difference.
The first changed byte was at key offset 22, within the recorded x87
instruction address. A [separate control](ambient_control.py) imports
NumPy and libc without importing Rastropy. On this Linux x86-64 glibc
host, [all 256 immediate captures](ambient_control.json) matched. After
yielding the CPU, 126 of 256 captures had a cleared instruction pointer.
The same happened after all 256 sleeps. The independent control establishes
that the host can lose this history. It cannot identify the cause of a
particular test failure. The strict assertion is unchanged. Run the control
only on the indicated platform. Scheduler-dependent counts will vary.

After the finite sweep finished, a separate run of the installed wheel
passed all 429 cases in the ambient guard, grouped sigma, native buffer,
unit system and unit benchmark test modules. This includes the corrected
native API inventory. Early runs had omitted the new dictionary-only type
from that inventory. The [correction](https://github.com/BowangLan/rastropy/commit/dcf75db592b7ce96e47eb6df4997a5f246a702bb)
also tests rejection of array arguments.
