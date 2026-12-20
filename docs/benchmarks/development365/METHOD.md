# Advancing Gaia DR3 positions from J2016.0 to J2025.0

This is a separate proper-motion workload. It gives no additional vote to
Lightkurve in the [ten-project comparison](../../workflow-timings.md).
The goal is to separate a coordinate conversion, Astropy's propagation,
a real downstream correction and a bounded-memory file job.

## Scientific question and data

Given ICRS positions and both components of proper motion, where would
the sources appear at a new epoch under Astropy's no-distance model?
The [Astropy guide](https://docs.astropy.org/en/stable/coordinates/apply_space_motion.html)
and [LSDB epoch example](https://docs.lsdb.io/en/stable/tutorials/pre_executed/dp1-gaia-epoch-prop.html)
motivate the workload. The [Lightkurve 2.6.0 helper](https://github.com/lightkurve/lightkurve/blob/v2.6.0/src/lightkurve/interact.py#L91-L120)
applies this correction for sky overlays. We call that installed function
unchanged on Gaia DR3 in place of the DR2 field used at its original
call site. The input preparation, FITS format, epochs and batching are
ours. The benchmark excludes catalog queries, rendering and user
interaction. No claim is made for Lightkurve's full application.

[Gaia DR3](https://arxiv.org/abs/2208.00211) is a product of the
[ESA Gaia mission](https://www.cosmos.esa.int/gaia) and the
[Data Processing and Analysis Consortium](https://www.cosmos.esa.int/web/gaia/dpac/consortium).
National institutions fund DPAC, particularly those participating in
the Gaia Multilateral Agreement. Follow [Gaia's credit and citation instructions](https://gea.esac.esa.int/archive/documentation/GDR3/Miscellaneous/sec_credit_and_citation_instructions/)
when using these data in research.

* Download byte ranges from STScI's
  [public HATS catalog](https://stpubdata.s3.amazonaws.com/gaia/gaia_dr3/public/hats/gaia/dataset/Norder=2/Dir=0/Npix=0.parquet)
  at order 2, directory 0, pixels 0, 1, 2, 3, 8, 16 in that order.
  [input.jsonl](input.jsonl) pins 86 half-open ranges and SHA-256
  digests, including each footer, and the five retained columns after
  filtering. [gaia.py](gaia.py) reconstructs a sparse cache for six
  columns. Other pages are holes. Never treat it as a complete catalog.
* Read `source_id`, `ref_epoch`, `ra`, `dec`, `pmra` and `pmdec`.
  Require epoch 2016.0, unique signed 64-bit source IDs and binary64
  measurements. Keep all rows with four finite measurements, preserving
  their storage order. 7,346,896 rows yield 6,306,468 directions.
  These tiles provide several contiguous catalog blocks. The
  sixth brings the total above six million. These are spatial subsets
  with no population weights.
* The [data model](https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html)
  specifies Julian years in TCB. The input already contains μα cos δ
  in mas/yr. Use `pm_ra_cosdec` directly. No parallax or radial velocity
  is supplied. Astropy calls ERFA `pmsafe`, which reports distance
  overrides. The public method must preserve warnings. Lightkurve's
  helper suppresses them itself. This evaluates propagation of directions
  as used for overlays. Use an appropriate physical model and quality
  cuts for precision astrometry.
* [stage.py](stage.py) writes a fresh FITS table for each prefix and
  compares every stored field bit for bit with its source. Download,
  filtering, input writing, startup and imports are outside the timers.

| Tier | Finite sources | 131,072-row blocks including tail | Complete three-arm rounds |
|---|---:|---:|---:|
| Standard | 16,384 | 1 | 36 |
| Medium | 131,072 | 1 | 30 |
| Large | 613,898 | 5 | 18 |
| Super | 6,306,468 | 49 | 12 |

## Gates and clocks

[reference.py](reference.py) constructs a second path with explicit
NumPy projections, ERFA `s2c`, `p2s` and `pmsafe` and the exact
pinned unit and TDB conversions. It checks original Astropy's six
intermediate components, five returned components and public RA and Dec
including the extra round trip for public access. It reconstructs warning
messages from per-row status codes. It checks the saved IDs, positions,
epoch and units as well as file bytes. It shares Astropy's unit and time
machinery, the final file writer and ERFA. This cannot independently
detect a defect shared with that machinery. See [proof, assumptions and
limits](PROOF.md). Rebuilding [reference.jsonl](reference.jsonl) must
match byte for byte before timing can start.

[run.py](run.py) starts three persistent, isolated Python processes on
one CPU for each size. The two references have no Rastropy import.
The third uses the installed release wheel with fast math off. All
three use the same locked Lightkurve environment. Hash the reference
modules, wheel, extension, inputs and measuring sources. Confirm the
scope is active and restores the binding. Each process first performs
one excluded full visit with dispatch accounting. A block must record
one rate and three position conversions for the Lightkurve job, one
rate and two position conversions for the public motion call and one
rate conversion for the basis. The timing visits disable accounting.

1. **FITS → FITS** starts before scope entry and ends after scope exit.
   [The example](../../../examples/gaia_motion.py) opens a local file,
   validates schema and units, copies the source IDs, prepares each
   block, runs Lightkurve and writes final positions and IDs. Pages
   are warm. There is no fsync or cold-disk claim.
2. **Lightkurve** is the sum of the calls to the installed
   `_correct_with_proper_motion` inside that job. Its SkyCoord
   construction, warnings policy and readout are included. It must
   return true for every block.
3. **Basis** and **apply_space_motion** are separate method measurements
   in an active scope on prepared data. Each block has a fresh SkyCoord
   and target epoch. Time `stars.data.represent_as` directly, confirm
   that it left the source frame unchanged, then time
   `stars.apply_space_motion(new_obstime=target)`. It performs its own
   fresh conversion. Both measurements sum call durations across the
   same blocks. Never add these times to the job or to each other.

Every visit must match the saved file SHA-256 and length and the
[observed state](outcomes.py) digest, including warnings, units, array
bytes, layouts, ownership chains and frame caches before and after
coordinate access. Checks and deletion are outside the clocks. Failure
aborts the tier before writing its final measurements.

## Statistical design

[study.py](study.py) shuffles every permutation of stock, stock repeat
and scoped once per six-round block, with seed 3652026 plus the tier
index. Each arm is equally represented at each position and after each
other arm. Complete each visit before starting the next. Record elapsed
and process CPU nanoseconds and cumulative worker peak RSS including
validation. The three workers coexist. No subtraction of instrumentation
time, removal of outliers, automatic reruns or choice of the better
stock control.

Report individual arm medians and the median of paired stock/scoped wall
time ratios. Resample whole rounds 10,000 times with replacement using
NumPy default_rng(3652026), shared draws for all clocks within a tier.
Use 2.5 and 97.5 percentiles. Withhold the verdict if the stock/repeat
interval leaves [0.95, 1.05]. Otherwise call a result faster only for
a median above 1.05 with lower endpoint above 1, slower for a median
below 0.95 with upper endpoint below 1, and inconclusive otherwise.
Publish CPU diagnostics and all tiers. This measures within-run
variation on one host. The intervals cannot capture differences between
hosts, serial drift, sky populations or real-world usage frequency.

## Reproduce

On Linux x86-64 use a clean checkout with git, curl, unzip, uv, Rust
and taskset. The first run fetches 413,119,468 bytes of Gaia ranges
plus the toolchains and locked packages. The output folder must be
new. An existing cache can be passed via `GAIA_HATS_CACHE`.

```bash
study=docs/benchmarks/development365
out=$(mktemp -d)
bash "$study/measure.sh" "$out/gaia"
ls "$out/gaia/records"
```

[The runner](measure.sh) uses explicit CPython 3.12.16 environments.
The [workflow](../../../.github/workflows/gaia-motion.yml) publishes
the canonical records and their SHA-256 digests. Interpret the results
on the recorded revision. A later run can have different elapsed times,
host and binary hashes.
