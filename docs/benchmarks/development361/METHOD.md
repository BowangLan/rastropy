# ZTF positions from Python lists

## Question and data

How much time does `SkyCoord(ra, dec, unit="deg", frame="icrs")` take
when both columns arrive as Python lists? What does the user save on a
whole cone search? How costly is a separate `QTable` built from individual
angle measurements? See [Astropy coordinate inputs](https://docs.astropy.org/en/stable/coordinates/skycoord.html),
[spherical separation](https://docs.astropy.org/en/stable/coordinates/matchsep.html)
and [table construction](https://docs.astropy.org/en/stable/table/construct_table.html).
[Gammapy 2.2](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/makers/utils.py#L1116-L1135)
collects individual pointing angles in a QTable as part of its
[observation pairing check](https://docs.gammapy.org/dev/api/gammapy.makers.utils.check_run_pair_validity.html).
The separate table exercise models that assembly step with ZTF radii.
It does not time Gammapy or estimate how often people use lists.

Use [IRSA's ZTF DR24 HATS catalog](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
and this [Npix 558 Parquet file](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet).
SHA-256 is `d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30`.
Read only `objectid`, `objra` and `objdec`. The tiers are nested prefixes
of one observed sky region. The largest reads all object rows from this
file. The light curve samples and the rest of the survey are outside the job.

| Size | Objects | Within 2° of ICRS (17°, −28°) |
| --- | ---: | ---: |
| Medium | 16,384 | 12,799 |
| Large | 131,072 | 41,131 |
| Full partition | 899,259 | 420,574 |

The center and radius are example choices that include both accepted
and rejected objects at every size. Preserve the file order. Use stable
IDs, a unit-bearing result and a fresh FITS file at every visit.

## Arms and clocks

Use four persistent interpreters on one logical CPU. Only one performs
work at a time. The two stock processes run identical code with no
Rastropy imports. The third keeps the coordinate columns as NumPy arrays
and the radii as an Angle array, also with stock Astropy. The last uses
the [release wheel](measure.sh) with `accelerate_angle_lists()` on the
original classes. All use CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5
and PyArrow 23.0.0. Convert the stored float32 data to binary64 in the
array version to match the ordinary Python floats from `to_pylist()`.
The array arm is an explicit code change. It is ineligible for any
Rastropy speedup claim.

1. **Constructor** measures the one call to `SkyCoord` inside the
   [example](../../../examples/ztf_angle_lists.py). It runs with the
   chosen scope already active. Inspect both input lists and the
   resulting coordinate data, class, representation, frame, strides,
   flags and unit-cache lookup count. Expect `6n + 10` lookups for the
   list call or six after changing the input representation.
2. **Complete catalog** includes entering and leaving the scope once,
   reading local Parquet, converting columns, that same constructor,
   calculating each separation, selecting the objects, making the table
   and writing and closing a new FITS file. The two clocks overlap.
   The harness retains the coordinate inputs and object for inspection
   and includes the nested timer and counter reads in the outer clock.
   This is a warm filesystem job. Process launch, imports, downloads,
   validation, file removal and later object destruction are excluded.
3. **QTable assembly** measures another operation after the catalog is
   complete. Reuse its selected IDs and angular separations. Prepare
   the individual scalar angles before starting this clock.
   Measure one `QTable({"objectid": ids, "radius": measurements})`
   including one scope entry and exit. The loop that produces scalar
   measurements and any subsequent I/O are excluded. Do not add this
   number to either of the first two.

Measure wall and process CPU nanoseconds, retaining results. Collect
garbage before each operation. Record peak process RSS in KiB as a
cumulative value including setup, verification and prior visits. It
cannot isolate a single constructor's allocation. Check source,
input and wheel identities. Keep the flags and one-thread limits in
[the driver](measure.sh).

## Acceptance and reporting

* Verify the ordered input and output ID and position hashes against the
  [independent calculation](reference.py). This uses a separate Parquet
  reader and twice the arctangent of the difference and sum vector lengths.
  Require a distance from the threshold above 10⁻¹⁰ degrees and absolute
  radius disagreement below 10⁻¹¹ degrees for every retained object.
  This independent numerical check is empirical. The four timed paths
  must agree **exactly** on every recorded output, including angle bytes
  and complete FITS bytes within a size.
* Verify the constructor cache count, no unexpected warnings, unit and
  shape checks, input preservation, table parent links, class restoration
  and the reference source hashes. One discarded warm-up per arm records
  dispatch. Require one numeric longitude and one numeric latitude in the
  constructor and catalog, and one scalar angle list in the separate
  table. Disable route logging during measurement. Abort on disagreement.
* Use [balanced four-round blocks](../development275/schedule.py) with
  seed 2752026. Use six blocks for medium, five for large and four for
  the full partition. Keep all 24, 20 and 16 recorded rounds, including
  outliers. No adaptive stopping. The pilot uses separate local checks.
* Use the median of same-round stock-to-candidate wall-time ratios.
  Compute percentile intervals with 10,000 paired bootstrap resamples
  and NumPy seed 3612026 per size. Report marginal medians separately.
  If the 95% interval for stock divided by the stock repeat extends
  outside 0.95 to 1.05, withhold speed claims for that row. Otherwise
  call a gain when the median exceeds 1.05× and the lower bound exceeds
  1×, and a slowdown below 0.95× with an upper bound below 1×. Label the
  rest inconclusive. Intervals describe run-to-run variation on one
  worker. They do not establish population-wide performance.

See [implementation assumptions and proof limits](PROOF.md).
These cases add no independent project votes to the [workflow sample](../../workflow-timings.md).

## Reproduce

Use a new output directory for each invocation. Set `ZTF_CATALOG` to
reuse a previously downloaded local archive. Otherwise the script fetches
and checks the file. Run at the recorded revision on Linux with `uv`,
Rust, `taskset`, `curl` and `unzip` available.

```sh
out=$(mktemp -d)
for size in medium large super; do
  bash docs/benchmarks/development361/measure.sh "$size" "$out/$size" || exit 1
done
```
