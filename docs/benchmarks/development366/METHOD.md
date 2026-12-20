# SDSS distance and lookback calculations

This is a supplementary catalog experiment. Each row of the output
answers three questions about a redshift under a chosen cosmology.
How far back in time was the emission? What is the line-of-sight
comoving distance? What is the dimensionless absorption path to this
redshift? See the [Astropy LambdaCDM API](https://docs.astropy.org/en/stable/api/astropy.cosmology.LambdaCDM.html),
[distance definitions](https://arxiv.org/abs/astro-ph/9905116) and
[redshift–time dependence on cosmology](https://arxiv.org/abs/2103.15825).
The [example](../../../examples/sdss_cosmic_time.py) uses original Astropy
imports throughout. Its parameters are illustrative. No new application
vote enters the [ten-project comparison](../../workflow-timings.md).

## Catalogs and inputs

Use [SDSS DR12Q](https://arxiv.org/abs/1608.06483) and
[SDSS DR16Q](https://arxiv.org/abs/2007.09001), available from the
[SDSS catalog release](https://www.sdss4.org/dr16/algorithms/qso_catalog/).
Follow [SDSS credit instructions](https://www.sdss4.org/collaboration/citing-sdss/)
when using survey data in research. The public
[DR12Q superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits),
[DR16Q main catalog](https://data.sdss.org/sas/dr16/eboss/qso/DR16Q/DR16Q_v4.fits)
and [DR16Q superset](https://data.sdss.org/sas/dr16/eboss/qso/DR16Q/DR16Q_Superset_v3.fits)
are unchanged. Check [sizes and digests](../development357/run.py)
before use. The three files total 4,316,636,160 bytes.

| Experiment | Input rows | Redshift | Selected rows | Distinct values | Rounds |
|---|---:|---|---:|---:|---:|
| Small DR12 prefix | 546,856 | `Z_PIPE` | 16,384 | 16,362 | 20 |
| DR12 visual | 546,856 | `Z_VI` | 324,424 | 4,835 | 16 |
| DR12 pipeline | 546,856 | `Z_PIPE` | 324,424 | 316,538 | 16 |
| DR16 main | 750,414 | `Z` | 750,140 | 424,948 | 12 |
| DR16 superset | 1,440,615 | `Z_PIPE` | 1,158,118 | 1,115,169 | 12 |

For DR12 require both visual and pipeline redshifts in (0, 6]. The
prefix takes the first 16,384 surviving records. Both larger DR12 runs
use exactly the same spectra and order. They differ in the actual
redshift values, precision and number of distinct values. They are
useful for seeing how much reuse helps. They are not a controlled
estimate of a pure duplication effect. DR16 uses the range cut on
the stated field alone. The catalogs can overlap. No rounding or
synthetic replication. Redshifts are loaded as binary64, including exact
promotion from the DR12 binary32 pipeline field. Some targets have
uncertain classifications or redshifts. No claim about a complete
quasar sample, optimal cosmology or signal quality follows.

## Four implementations of the same job

Use `LambdaCDM(H0=70.0, Om0=0.3, Ode0=0.65, Tcmb0=2.7255)`. This
model has curvature and a massless radiation term. A different model
can trigger analytic solutions or more adaptive integration. See
[proof obligations and restrictions](PROOF.md).

1. **Astropy** runs the original three calls in file order.
2. **Repeat** is the identical program in a second process.
3. **Astropy + unique** calls `np.unique(z, return_inverse=True)` once,
   runs the original three methods on the sorted distinct redshifts,
   and gathers each result into file order. It uses no Rastropy.
4. **Rastropy** keeps the full redshift array and the original
   Astropy calls. It enters `rt.accelerate_curved_distances()` for
   the complete file job. The Rust implementation keeps a bounded,
   exact-key lookup local to each method. No data-dependent state
   survives between visits.

Time the entire call in a persistent Python process, starting before
scope entry. Read the original FITS table via `fits.getdata`,
check source columns, cut and gather rows, construct the model,
evaluate the three arrays, assemble and save a fresh table and exit the
scope. Keep zero-based input row number, plate, MJD, fiber, redshift,
three double-precision values and model provenance. Output includes
Gyr and Mpc units and a dimensionless column. Include close and the
rest of ordinary writing. No fsync. Input verification warms file
pages. Do not interpret these times as cold storage or launch times.

Inside each job, a second clock measures all three calculations together
including grouping and restoring order for the unique control. Three
inner clocks time the bound public methods `lookback_time`,
`comoving_distance` and `absorption_distance`, in that order. The
model starts fresh and ordinary lazy property caching is included.
Control method calls act on **fewer** rows. Compare the unique strategy
using only the combined calculation or full job. Never add inner clocks
to outer clocks. Time instrumentation and retention of call arguments
for validation are identical in all workers. Exclude downloads, imports,
process startup, explicit collection before each visit, validation and
deletion of the product.

## Accuracy before speed

[reference.py](reference.py) first verifies each original file and
reads its data with independent byte offsets and big-endian NumPy
records. It selects the spectra by successively applying each cut.
For every distinct redshift and method, separate Python integrands use
the public model densities, `math.pow` and
[SciPy quad](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.quad.html)
with full diagnostics. Require ordinary termination, tolerance and
21 or 63 evaluations. Verify the mapping to repeated endpoints and count
the calls each row would need without grouping. Scale with the public
Hubble properties. Check the serialized data, schema, types, units,
order and header values of the reference file. The writer, model,
Hubble scales and SciPy are shared with stock. The comparison cannot
detect common errors in these dependencies.

Recompute [reference.jsonl](reference.jsonl) byte for byte before timing.
Check the same spectra digest for both full DR12 cases. Each worker must
have the same stack, CPU affinity and original input digest. The original
workers never import Rastropy. The scoped worker uses a verified release
wheel. Record native and wheel SHA-256 digests, source hashes, build
options and reference module hashes. The initial visit in each process
is excluded and checks dispatch. Require one native hit for each of
the three methods and none for any other operation. Disable dispatch
accounting for measured visits.

Every visit includes separate checks after the timers. Confirm the method
sequence, full or distinct input vector identity and bytes, original
redshifts, observed lazy model attributes, output values and storage,
warnings, scope restoration and complete FITS hash and length. Reopen
the product, validate every field and check its correspondence with
the reference. Verify source and input identities again before reporting.
Abort a tier on any failed check. These tests target the observed
behavior on these actual inputs. See [unresolved questions](PROOF.md)
for the rest of the domain.

## Pairing and interpretation

The [runner](run.py) and [hosted job](../../../.github/workflows/sdss-distances.yml)
use one logical CPU for all measurements. Run all tiers on the same host
in table order. Use four isolated processes for each tier and one active
visit at a time. Each randomized block has four complete rounds following
the [balanced schedule](../development275/schedule.py) with seed 2752026.
Each implementation appears once at each position and once immediately
after each other implementation per block. Use every visit. No optional
stopping or selection of the quicker reference.

Report medians of elapsed and process CPU nanoseconds, and cumulative
process peak resident memory including validation. Report paired elapsed
time ratios Astropy/Rastropy, Astropy/repeat and, for both combined clocks,
Astropy/unique and unique/Rastropy. Use a 10,000-sample nonparametric
bootstrap of whole paired rounds with replacement, NumPy default_rng
seed 3662026 reset for each tier. Use the same indices for every contrast.
Take 2.5 and 97.5 percentiles with linear interpolation. A clock's verdict
is withheld if the original/repeat interval leaves [0.95, 1.05]. Otherwise
a median above 1.05 and lower limit above 1 means faster, a median below
0.95 and upper limit below 1 means slower. Call the rest inconclusive.
Require the lower bound to reach 100 for a 100× claim. These intervals
describe within-run variation. They cannot account for autocorrelation,
host differences, multiple comparisons or catalog population effects.

## Reproduction

Use a clean Linux x86-64 checkout with git, uv, Rust, curl, unzip and
taskset. The [measurement script](measure.sh) uses CPython 3.12.16 and
the project lock. Set `SDSS_CATALOGS` to an existing folder with exactly
named originals to skip the download. Allow several GiB of disk and RAM.

```bash
study=docs/benchmarks/development366
parent=$(mktemp -d)
bash "$study/measure.sh" "$parent/output"
ls "$parent/output/records"
```
