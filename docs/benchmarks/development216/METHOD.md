# Reproducing the catalog measurements

## Where the time went

Following the [fast-anything profiling approach](https://github.com/EL4CTEO/fast-anything),
a [short probe](raw/profile.py.txt) separated radius conversion, coordinate
preparation and neighbor queries. In its [diagnostic output](raw/profile.log)
the scalar Angle loop alone took about 88 microseconds per query for 10,000
positions. A shared radius avoids that loop. This directed work toward
per-source apertures and preserving the order of a scalar SciPy query.
The probe was a single exploratory pass, so only the randomized runs below
contribute speed measurements.

## Why these workloads

The [Astropy catalog guide](https://docs.astropy.org/en/stable/coordinates/matchsep.html)
treats finding all nearby sources as a separate operation from selecting
a single nearest neighbor. Two public uses informed the scope.
[DESI targeting](https://desitarget.readthedocs.io/en/latest/_modules/desitarget/cmx/cmx_cuts.html)
uses the catalog method with a shared angular limit when checking Gaia
neighbors. The [SAGA catalog pipeline](https://github.com/sagasurvey/saga/blob/master/SAGA/objects/build2.py)
uses the free function to associate spectra with catalog rows. These are
examples of the operation in public code. Neither project was executed
as a benchmark. Neither establishes how often individual radii occur.

The [SDSS catalog page](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
and [Schneider et al.](https://doi.org/10.1088/0004-6256/139/6/2360)
describe the 105,783 quasars in DR7.
[Quasars Probing Quasars VI](https://arxiv.org/abs/1308.6222) motivates
looking for background sightlines within a projected proper megaparsec.
This benchmark uses a 1 Mpc aperture and the engineering selection
z₂ > z₁ + 0.2. It does not reproduce that paper's sample selection, spectra
or inference. No sky area correction or physical association is implied.

Each input row acts as a foreground position and also appears independently
in the catalog. The full pair list retains self-matches. All lengths become
angles by multiplying 1 Mpc by Planck18 arcseconds per proper kpc at each
row's redshift. A separate pass in the audit divides the same proper length
by angular diameter distance. The [file](../development210/inputs/sdss-dr7qso.dat.gz)
is 13,439,196 bytes. The SHA-256 is
`7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db`.
The [input provenance](../development210/ORIGINS.json) records the source.

| Case | Clock starts | Clock ends |
| --- | --- | --- |
| `sky_sdss` | Prepared positions, radii and reference tree | All pairs and separations |
| `sky_sdss_cold` | Before discarding the previous tree | Same arrays including creation of a new catalog tree |
| `sky_sdss_pipeline` | Read the local gzip file, use reference Planck18 on both sides | Pair arrays plus both redshift-selected index arrays |
| Both imports | Read the same file using NumPy, each side uses its own Planck18 and SkyCoord | Same six arrays after selection |
| Both imports, from columns | Immediately after parsing in the preceding measurement | Same end timestamp as that measurement |

The last two scopes share samples. They are nested intervals, so adding
their times or counting them as independent pipelines would be misleading.
The [first driver](composed.py) and [corrected driver](current/composed.py)
use the same computation, five measured triplets and one warmup triplet.
The first triplet captures dispatch. All 18 calls in each process check
array types, dtype, shape, units, bytes, repeated radii and warnings outside
the timed section. Radii allow relative error 2 × 10⁻¹¹ with zero absolute
tolerance. There is no tolerance on the final pair lists or separations.
File timing includes decompression and parsing with the operating system
page cache left intact. It excludes network transfer and module loading.

## Scale and controls

The [workload definitions](../../../benchmarks/sky_search.py) generate
latitudes uniformly in sine between −0.75 and 0.75. Half of the queries
are perturbed catalog positions with 0.4 arcsec scatter per axis.
Every 32nd position of that matched half is also present as a separate
catalog row. Independent query radii are uniform over 0.5–3 arcsec or
0.1–1 pc. The fixed limit is 2 arcsec. Physical distances are in kpc
with the corresponding matched queries scattered by 0.1 pc. Each search
rebuilds the Rust grid. Both roles start from the same Astropy KDTree
for prepared cases and verify that its identity is retained.

* The initial [campaign](campaign.py) was pinned to one logical CPU
  per process on an AMD EPYC guest with three logical CPUs. It used
  one warmup, nine measured rounds at the generated medium size, seven
  for prepared SDSS and five for all other initial cases. Independent
  cases, tests or builds ran concurrently. CPU affinity does not isolate
  frequency, memory traffic, VM scheduling or all CPU contention.
* The [confirmation](confirmation.sh) repeats all three medium generated
  cases with 31 measured rounds after three warmups. It uses the corrected
  build. Both series are retained. No observation is replaced or trimmed.
* Seed 20261206 sets the inputs, round permutation and paired bootstrap.
  The same reference callable runs twice in each randomized round. Divide
  the median reference time by the median candidate time. The control
  divides the first reference median by the second. Sample whole rounds
  with replacement 2,000 times and take percentiles 2.5 and 97.5.
  Small samples and shared-host load limit these descriptive intervals.
* A speed result needs the control point within 5% of unity, an effect
  larger than both 5% and twice the observed control deviation, and the
  speed interval wholly on one side of 1. The audit also reports the
  stricter check that the entire control interval stays within 5%.
  Neither screen makes a subtask eligible for a whole-project vote.
* The standard harness gates dispatch and values before timing. Separate
  processes measure peak resident memory including setup for each role.
  These peaks are process maxima. Native temporary space is only one
  component. The separate two-import driver has no independent RSS track.

## Using uv

From the repository root on CPython 3.12 with a Rust toolchain, build
and check the current source as follows.

```sh
uv sync --locked --extra benchmark-data
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -m pytest -q tests/test_sky_search*.py tests/test_native_buffers.py
cargo test --locked
```

The recorded wheels are for CPython 3.12 on x86-64 Linux with glibc 2.38
or later. The [current directory](current/) contains the corrected wheel
and source distribution. The older artifacts in this directory exist to
audit the original timing series. Both share a version number and native
extension. Use the recorded hashes to distinguish them.

For a new experiment use a fresh directory. Increasing `--max-memory-mib`
only relaxes a preflight estimate. The runner does not enforce a hard cap.

```sh
out=$(mktemp -d)
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 PYTHONHASHSEED=0
for tier in medium large super
do
  uv run --locked --no-sync python -m benchmarks.run \
    --tier "$tier" --cases sky_variable sky_fixed space_variable \
    --seed 20261206 --repeats 9 --warmups 2 --memory --allow-expensive \
    --max-memory-mib 4096 --timeout 5400 --output "$out/$tier.json" \
    --events-dir "$out/$tier-events" --parity-artifacts-dir "$out/$tier-arrays"
done
uv run --locked --no-sync python -m benchmarks.run \
  --tier medium --cases sky_sdss sky_sdss_cold sky_sdss_pipeline \
  --sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz \
  --seed 20261206 --repeats 7 --warmups 1 --memory --timeout 5400 \
  --max-memory-mib 4096 --output "$out/survey.json" \
  --events-dir "$out/survey-events" --parity-artifacts-dir "$out/survey-arrays"
```

For an audit of the archived measurements, use the project lock, the
local catalog and the following commands. Leave Python assertions enabled.

```sh
O=docs/benchmarks/development216
out=$(mktemp -d)
(cd "$O" && sha256sum --quiet --check SHA256SUMS)
uv run --locked --no-sync python -B "$O/verify.py" > "$out/recomputed.json"
cmp "$O/AUDIT.json" "$out/recomputed.json"
uv run --locked --no-sync python -B -m pytest -q "$O/test_verify.py"
```

The audit uses original input bytes, recorded array manifests and NPY
payloads, sample journals, wheel contents, source snapshots and test
receipts. It does not import Rastropy or the benchmark implementation.
Different NumPy or libm versions may change the last bits of a recomputed
diagnostic. The [proof notes](PROOF.md) distinguish what the checks establish
from what still depends on assumptions.
