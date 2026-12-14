# Resolving sky positions from catalog names

The complete SDSS DR7 file-to-match workflow ran in **0.822 s** with
Rastropy and **33.66 s** with Astropy, a 40.96× ratio of medians
with a 95% paired bootstrap interval of 40.21–57.71×. Peak resident
memory fell from 561 to 215 MiB. Both paths identified the corresponding
row for all 105,783 objects. The largest separation between a position
encoded in a name and the published numeric coordinates was 0.180 arcsec.

**No result qualifies at 100×.** Galactic latitude selection produced
a 135.81× point estimate. The two Astropy controls differed by 12.69%
on the chosen ratio scale, outside the prespecified 5% limit. On these
prepared names the fixed-format NumPy implementation also had a shorter
median time than the accelerated general constructor. The
[project count](../../workflow-mix.md) stays at 0/10 against a 9/10
engineering target. The [API inventory](../../api-inventory.md) includes
29 guarded, 17 partial and 57 reference entries. Frequent API use, the
fraction of calls inside these guards and project runtime are different
quantities. None of these counts establishes population coverage.

**The build fails the strict suite check.** One time-series guard
assertion failed with 11,061 tests and 389 subtests passing. See
[the recorded failure](#integrated-failure). This is a development build.

[All timings and memory](METRICS.md) · [Independent audit](AUDIT.json) ·
[Parity and assumptions](PROOF.md) · [Use the constructor](../../angle-parsing.md#combined-sky-positions)
· [Interactive comparison](timings.html)

## Why this workflow

The [source survey](../development218/DIRECT.md) found 22 direct
`SkyCoord` constructor sites in four of the ten downstream projects.
[Astropy's coordinate guide](https://docs.astropy.org/en/stable/coordinates/skycoord.html)
and [catalog matching guide](https://docs.astropy.org/en/stable/coordinates/matchsep.html)
motivate the public workflow. The
[SDSS catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
and [Schneider et al. 2010](https://arxiv.org/abs/1004.1167) supply
the astronomical sample. The specific comparison of names against numeric
positions and the 45-degree latitude cut are engineering workloads chosen
here. They do not measure the frequency of text input in those projects.

In the [exploratory profile](raw/profile2.log), 8,192 SDSS names took
1.65 s to construct and 17 ms to match after the first import. This
motivated moving integer parsing into [Rust](../../../rust/src/angle_parse.rs)
while retaining the original [angle and frame construction](../../../src/rastropy/_coordinate_text.py).
The original-class scope can accelerate imports already bound to
Astropy's class. Importing the local SkyCoord directly requires no scope.

## Measurement design

[The runner](campaign.py) uses the installed CPython 3.12.16 release
wheel, Astropy 7.2.4, NumPy 2.5.5 and SciPy 1.18.1 on Linux x86-64.
Each case runs a reference/candidate parity gate plus a fixed-format
algorithm control before timing. The [workload code](../../../benchmarks/coordinate_text.py)
retains the same public operations within a comparison. The alternative
parses a known 19-byte layout at fixed digit offsets using NumPy and then
uses ordinary Astropy code. It expects prevalidated input and would need
extra validation to handle general strings.

* **File to match** starts with the complete [compressed SDSS
  file](../development210/inputs/sdss-dr7qso.dat.gz). Each call reads
  the identifier, RA and Dec columns, prefixes the catalog names with
  J, constructs both coordinates and the KD tree, finds each nearest
  neighbor and evaluates a one-arcsecond threshold. The candidate uses
  the local Table and SkyCoord. The control uses the original Table, so
  this comparison includes the existing Rust file reader. Its 6.33×
  advantage over the fixed-format control cannot be attributed solely
  to parsing names.
* **Galactic cut** starts with all published identifiers already in a
  Unicode array. It includes the original SkyCoord constructor, the
  Galactic transformation and `abs(b) >= 45 deg`, as well as entering and
  leaving the optional scope on each candidate call. Every implementation
  selected 73,277 objects. The recorded transform is Astropy's.
* **Generated cross-matches** use 8,192 queries against 32,768 positions,
  32,768 against 262,144, and 65,536 against 2,097,152. Three quarters of
  the queries have deliberately injected noisy counterparts. Numeric
  catalog construction, text parsing and fresh tree matching are in the
  timer. The first three quarters returned the injected indices and the
  remaining queries still had to find their nearest match. The public
  nearest-neighbor search relies on Astropy and SciPy. At the largest
  scale a separate [stage check](stages.py) measured 106 ms for the names
  and 2.34 s for a fresh match. Repeating the match against the cached
  catalog took 735 ms. No cached result receives credit in the main study.

One warmup precedes five paired rounds per observed case and nine, seven
and five per simulated tier. Seed 20261213 shuffles the four roles within
each round. Fresh processes measure peak memory separately. Observed and
simulated cases used CPUs 0 and 1 respectively, with common numeric thread
limits set to one. They ran concurrently on a shared three-CPU host with
validation work on CPU 2 and a later source rebuild on CPU 1. Affinity
does not remove interference or thermal variation. The interval resamples
whole rounds 2,000 times and reports percentile bounds for the ratio of
medians. A speedup requires five or more rounds, the ratio of Astropy
medians within 5% of one, an effect above both 5% and twice the control
discrepancy, and an interval above one. A 100× finding additionally needs
the lower bound to reach 100. The small samples and wide A/A intervals
limit inference. All five cases and all timed rounds are retained.

## Output labels

In the [timed snapshot](sources.tar.gz) the field called `hours` stored
`query.ra.value` in degrees. The underlying frame longitude uses hour
angles while the public RA attribute converts to degrees. The
[verifier](verify.py) explicitly checks the original value in degrees.
The current runner names the two fields `ra_deg` and `dec_deg`.
[The replay](labels.py) verifies the source difference is limited to
those field names. On all five inputs the updated candidate and the
fixed-format control produced the same bytes, units, types and shapes as
the saved Astropy outputs. The [receipt](raw/labels.json) retains both
source identities. Original timings and manifests were left intact.

## Integrated failure

The [full suite](raw/full.log) failed
`test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno[default]`.
The first reported difference was 0x00 instead of 0x10 at byte 22 of
the serialized environment. On this host that corresponds to the x87
instruction history. The same comparison failed in an earlier build in
[another mode](../development219/PROOF.md#unresolved-failure-in-time-series-admission).
A standalone experiment there found variation without Python. The exact
cause of this failure remains unresolved. No assertion was weakened or
field omitted. The [receipt](raw/full.xml) is included and the strict
verification mode fails.

## Reproduce

From the repository root, use the locked environment and retain the
earlier SDSS input. These commands check the archived measurements,
including independent position and neighbor calculations. The last
command returns 1 while the integrated failure stands.

```sh
o=docs/benchmarks/development220
(cd "$o" && sha256sum --quiet -c SHA256SUMS)
uv run --offline --locked --no-sync python -B "$o/verify.py"
uv run --offline --locked --no-sync python -B -m pytest -q "$o/test_verify.py"
uv run --offline --locked --no-sync python -B "$o/verify.py" --require-green
```

For fresh measurements use an empty results directory in a clean checkout
with the pinned versions. Scripts reject existing results. The current
tree emits the corrected field names. To reproduce the archived schema
exactly, use the [source snapshot](sources.tar.gz) in a separate directory
with the same evidence paths. The [CPython 3.12 wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
requires compatible x86-64 Linux. Identify this build by its SHA-256
because multiple snapshots use version 0.13.0.

```sh
uv sync --locked
o=docs/benchmarks/development220
d=benchmark-results/quantity220
mkdir -p "$d"
uv pip install --offline --no-deps --target "$d/wheel-install" "$o"/*.whl
uv run --offline --locked --no-sync python -B -S "$o/campaign.py" observed
uv run --offline --locked --no-sync python -B -S "$o/campaign.py" simulated
export PYTHONPATH="$PWD/$d/wheel-install:$PWD" PYTHONHASHSEED=0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export RAYON_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
taskset -c 1 uv run --offline --locked --no-sync python -B "$o/stages.py"
taskset -c 1 uv run --offline --locked --no-sync python -B "$o/labels.py"
```

[Build commands](dist.sh) · [Source distribution](rastropy-0.13.0.tar.gz)
· [Rebuild](rebuild.sh) · [Recorded tests](tests.tar.gz) · [Checksums](SHA256SUMS)
