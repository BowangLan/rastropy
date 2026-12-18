# SDSS map timing plan

Measure an existing Astropy call at three levels. This is an additional
application of FITS headers, with no new vote in the ten-project score.

| Scale | Public input | Bytes | Rows | Fields | Header cards before → after strip |
|---|---|---:|---:|---:|---:|
| Medium | [DR12Q superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits) | 115,951,680 | 546,856 | 23 | 104 → 27 |
| Large | [DR16Q main](https://data.sdss.org/sas/dr16/eboss/qso/DR16Q/DR16Q_v4.fits) | 1,718,484,480 | 750,414 | 183 | 375 → 1 |
| Super | [DR16Q superset](https://data.sdss.org/sas/dr16/eboss/qso/DR16Q/DR16Q_Superset_v3.fits) | 2,482,200,000 | 1,440,615 | 97 | 203 → 1 |

Rows and bytes increase while header widths vary. Expect the header work to
depend on the number of cards. See the [SDSS catalog release](https://www.sdss4.org/dr16/algorithms/qso_catalog/)
and [Astropy's header guide](https://docs.astropy.org/en/stable/io/fits/usage/headers.html).
The [example](../../../examples/sdss_redshift_maps.py) bins catalog rows by sky
position and pipeline redshift. Counts include repeats and have no science
quality cuts. They do not estimate a confirmed quasar density.

## Design fixed before collecting the hosted runs

Run one Ubuntu job per tier. Use one logical CPU, single-threaded dependencies,
the locked uv environment and a release wheel. Use four separate persistent
interpreters, identical input and one unscored warmup per interpreter.

1. Stock Astropy.
2. Independent stock repeat.
3. The same wheel enabling only header copies.
4. That wheel enabling both header copies and header edits.

Use 20 scored rounds, five randomized blocks of four from the shared
balanced schedule (seed 2752026). All visits take three separate wall and
process CPU measurements in the order below. Do no concurrent timing.

* Strip eight fresh independent table headers and divide by eight. Header
  preparation and scope entry are outside this clock.
* Construct eight primary HDUs from the table header and one zeroed 180 × 360
  int32 image and divide by eight. Include Astropy's internal header copies
  and structural changes. Scopes are already active.
* Start from the local catalog, enter the scopes once, memory map the table,
  bin its RA, DEC and Z_PIPE columns, build, annotate and write 20 primary
  FITS images into a fresh directory and exit the scopes. Include close,
  exclude interpreter startup, imports, downloads, verification and cleanup.
  The page cache is warm. No fsync. These three timings are independent
  experiments and must never be added together.

Check SHA-256 and dimensions before scoring and SHA-256 after. Require every
visit to match the first stock visit on all serialized headers and complete
output file bytes. Compare every map against a separate NumPy histogramdd
calculation, check HDU validity, bins, dtype, caller array identity, unchanged
template, methods restored and warnings raised as errors. Inspect dispatch
only during warmup. Record cumulative process peak RSS after the clocks,
including prior validation in the same process. No attribution to one method.

## Interpretation

Use medians of paired within-round wall time ratios. For each series use
10,000 bootstrap samples of 20 whole rounds with replacement, NumPy
default_rng seed 3572026 and the linear 2.5th and 97.5th percentiles of the
medians. Withhold performance claims when the entire stock/repeat interval
does not fit in 0.95–1.05. A gain requires a median above 1.05 and lower
bound above 1. A loss requires a median below 1/1.05 and upper bound below
1. Require a lower bound of at least 100 to count 100×. Keep all visits
and show every measured input including inconclusive results. The intervals
describe round variation on this runner, without population inference or
a multiple-comparison correction.
