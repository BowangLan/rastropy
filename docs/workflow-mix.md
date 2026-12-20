# Evidence-derived workflow mix

The [research priorities](research-priorities.md) distinguish observed
time savings and detection outcomes from the original engineering
target. The [light-curve chart](science/README.md) compares four
selected tasks. Only the full Lightkurve notebook contributes a project
vote. The [million-period eclipse experiment](benchmarks/keller-bls/README.md)
tests recovery separately from speed.

See the [ten project timings](workflow-timings.md) for the selected runs,
their confidence intervals and links to the measurements.

The [notebook survey](benchmarks/development368/README.md) complements
the [ten library releases](benchmarks/development229/SURVEY.md) with
313 public notebooks. FITS and table reads occur frequently in the
tutorials. Unit constructors appear across many package releases.
The samples overlap in authorship and code. Each informs which calls
to benchmark, without adding votes to the ten-project results.

The [common-call chart](benchmarks/development378/README.md) measures
11 names seen in at least 25 notebooks or seven packages. The names
appear in 1,421 of 2,031 notebook sites. Matching the most frequent
argument form for each name leaves 890 sites. Only 29 of 214 notebooks
with recognized calls match throughout, and actual argument types
remain unknown. For the selected inputs, ten cases improved and one
slowed down. None cleared 100×. See the [selection rules](benchmarks/development378/METHOD.md)
and the [complete timings](benchmarks/development378/REPORT.md).

Of 162 `Table.read` calls in 62 public notebooks, 71 passed just
one positional argument. Another 27 passed one argument and `hdu`.
The [eight FITS table cases](benchmarks/development377/METHOD.md)
use both forms. With `masks=True` the five larger reads and their
[count maps](benchmarks/development377/README.md) improved. All
three smaller reads and maps took slightly longer, within 5%.
These are paired views of the same invocations. Catalogs overlap
and no case counts as an additional project.

The [SDSS sky maps](benchmarks/development357/README.md) use a method
observed at [29 sites in six packages](benchmarks/development229/SURVEY.md).
The example is a new application of that method on public data. It adds
no project vote. The counts describe source sites, without weighting by
frequency or runtime.

The [unsigned FITS comparison](benchmarks/development376/README.md)
revisits two cases that earlier `fits.getdata` shortcuts delegated.
It adds a 24-frame detector sample, checks flag counts and both saved
products, and reports repeat checks on a shared development machine
and [two separate hosted runs](benchmarks/development376/CONFIRMATION.md).
These are 16 tasks based on one public function. They count as no
additional projects.

The [ZScale comparison](benchmarks/development375/README.md) follows
[19 calls in 16 HST and MAST notebooks](benchmarks/development375/forms.json).
It tests all four observed argument forms, with integer, floating-point
and quality-masked images. The single-range and per-frame preview jobs
are examples of using this API. They do not count as additional projects.

The [FITS open comparison](benchmarks/development374/README.md) follows
[386 direct calls in 106 notebooks](benchmarks/development374/forms.json).
It measures reading one or several images per file using `fits.open` or
separate `fits.getdata` calls. Using the same 33 files keeps the choice of
access pattern separate from the effect of each Rust scope. The read-only
tasks do not cover update or append workflows.

The [FITS image comparison](benchmarks/development373/README.md)
covers `fits.getdata`, used in [53 notebooks](benchmarks/development368/REPORT.md).
It follows the image calls in the Learn Astropy and Hubble ACS examples
and separates memory mapping, full-array copies, quality flags and
FITS exports. The 15 tasks share files and add no project votes.

The [FITS summary example](benchmarks/development372/README.md)
uses `fits.info`, called directly in [25 notebooks](benchmarks/development368/REPORT.md).
It measures the printed form used in HST and MAST lessons, returning
rows in Python and saving an inventory to a file. These tasks share a
reader and add no project votes.

The [Hubble COS example](benchmarks/development370/README.md) uses
`fits.getheader`, which appears in [42 notebooks](benchmarks/development368/REPORT.md).
It follows the [STScI association tutorial](https://spacetelescope.github.io/hst_notebooks/notebooks/COS/AsnFile/AsnFile.html)
through reading exposure diagnostics. The study also times editable
headers and catalog metadata on other files. It leaves the project
denominator unchanged.

The [JWST fixed-slit example](benchmarks/development369/README.md) uses
`fits.getval`, called directly in [35 notebooks](benchmarks/development368/REPORT.md).
The [STScI tutorial](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRSPEC/FSlit/JWPipeNB-NIRSpec-FS.ipynb)
motivates the exposure selection. We measure the keyword reads and grouping
loop with two Astropy baselines. The full reduction pipeline remains
outside this study and the ten-project count.

The [SDSS redshift comparison](benchmarks/development366/README.md)
uses the same DR12 spectra twice, once with visual estimates and once
with pipeline estimates. Both use the original Astropy LambdaCDM
methods. The different rates of repeated values give useful context
for the timings. Neither sample enters the ten-project count.

The [wide catalog comparison](benchmarks/development367/README.md) uses
`Table(fits.getdata(...))`, a pattern in the public
[SDSS pipeline](https://github.com/sdss/idlspec2d/blob/2062a6d26692db7d4bf518f34a616eba2106c53a/python/boss_drp/post/spSpec_reformat.py#L109-L140)
and [DESI loader](https://github.com/desihub/desitarget/blob/4bb0bc650348287fa9c5e40cdb7d0a4c447c8d4f/db/scripts/load_tractor_db#L343).
It tests catalog import and low-level FITS column access separately.
These examples supply evidence of usage without a population weight.

The working mix is derived from official documentation, published software and
science papers, and actual public projects that depend on Astropy. It is not
selected from the kernels Rastropy happens to accelerate. Research was checked
on 2026-12-06; immutable source references control replay rather than moving
`stable`/`latest` pages.

The [Astropy user guide](https://docs.astropy.org/en/stable/index_user_docs.html)
supplies the core functionality inventory. The
[2013](https://arxiv.org/abs/1307.6212),
[2018](https://arxiv.org/abs/1801.02634) and
[2022 Astropy papers](https://arxiv.org/abs/2206.14220) establish its role as
shared infrastructure. The 2022 paper also describes existing C/Cython work:
Rust must be compared with those real baselines. The
[official ecosystem registry](https://github.com/astropy/astropy.github.com/blob/1b9ca83e31d9e5597804615c54a5ebeea17a7523/affiliated/registry.json)
helps find projects, but membership is not proof of a runtime dependency or
usage frequency. Its historical review flags are not current version checks.
The [registry evidence](workflow-replay/ecosystem-registry-evidence.json)
retains the exact source identity and these limitations.

The [public research notes](workflow-notes/README.md) include the source studies,
the [project outcomes](workflow-notes/project-results.json) and details on which
checks can be run from a clean clone.

## Looking up targets by name

The [Astropy table guide](https://docs.astropy.org/en/latest/table/indexing.html)
describes indexed requests for lists of names and the row positions
returned by `loc_indices`. The [SDSS name study](benchmarks/development335/README.md)
uses that interface on the [DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php).
It measures how returning five bands per name changes the cost of
selection. A [follow-up](benchmarks/development336/README.md) measures
copying rows and updating their index after the search. Later studies
isolate [dense lookup](benchmarks/development345/README.md) and
[binary FITS output](benchmarks/development346/README.md). The
[packed-row study](benchmarks/development347/README.md) times loading
known rows. The [Table.loc study](benchmarks/development348/README.md)
requests the same targets by quasar name and by their position in the
source file. A [byte-order control](benchmarks/development348/ORDER.md)
compares native and FITS integer columns on the same queries.
The [FITS input and output comparison](benchmarks/development349/README.md)
holds the direct name lookup constant across Rastropy versions. It
also tests a file containing eight copies of the same observations.
The [survey reads](benchmarks/development349/SURVEY-RESULTS.md) check
the original DR12Q superset and ZTF visit data against field offsets.
The [name index study](benchmarks/development350/README.md) varies
the order of the same DR7 measurements to expose the cost of sorting
and the fallback when names are far out of order.
These overlapping cases add no project votes.

## Rebuilding catalog tables

The [public call survey](benchmarks/development229/SURVEY.md) counted 89
direct `Table` calls in seven projects. [Gammapy builds a table from
dataset summaries](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/datasets/core.py#L587-L601).
The [SDSS experiment](benchmarks/development334/README.md) examines
the input representation separately using records from a real catalog.
It compares three row containers and a FITS job. Neither the spelling
count nor the benchmark establishes how many public calls actually
have a supported row layout. This study adds no project votes.

## Resampling survey measurements

The [Astropy jackknife example](https://docs.astropy.org/en/stable/api/astropy.stats.jackknife_stats.html)
uses a mean. The [astroML confidence estimates lesson](https://www.astroml.org/astroML-notebooks/chapter4/astroml_chapter4_Confidence_estimates.html)
uses a standard deviation. The [SDSS study](benchmarks/development309/README.md)
uses both and a median to summarize measured redshift differences.
It exercises a separate analysis with the same survey family as Specutils.
It adds no benchmark votes and provides no estimate of the frequency
of jackknife use.

## Precision timing

The [survey of public projects](benchmarks/development229/SURVEY.md)
found `time.Time` in four of the ten inspected packages. The specific
need for decimal epochs is illustrated by the [NANOGrav 15-year timing
release](https://doi.org/10.5281/zenodo.8104459) and [PINT's day
conventions](https://nanograv-pint.readthedocs.io/en/latest/_autosummary/pint.pulsar_mjd.html).
The [decimal conversion study](benchmarks/development305/README.md)
tests an extracted column outside leap days. It supplies no evidence
about the prevalence of that particular format and adds no project vote.

## Time indices and light curves

[Astropy time-series access](https://docs.astropy.org/en/stable/timeseries/data_access.html)
and [table indexing](https://docs.astropy.org/en/stable/table/indexing.html)
motivate exact time matching and inclusive windows. The [Kepler study](benchmarks/development303/README.md)
draws event times from the same 17 quarters as the Lightkurve project.
These experiments measure index construction, lookup and export. They
do not run the selected transit notebook and add no project votes.

## Source centroids and cutouts

The [Photutils centroid implementation](https://github.com/astropy/photutils/blob/3.1.1/photutils/centroids/core.py)
uses [Astropy overlap calculations](https://github.com/astropy/photutils/blob/3.1.1/photutils/utils/_overlap.py)
to locate each stamp. The [TESS study](benchmarks/development302/README.md)
exercises the original public catalog API on observed frames. The
prepared catalogs, exposure sequence and cutout loops are related tasks
on one detector. None executes the aperture photometry guide or runs
the Kepler transit search. They add no project votes.

## Artificial stars and Gaussian filters

The [public call survey](benchmarks/development229/SURVEY.md) found
`Gaussian1DKernel` in three projects. The Photutils source uses
[`discretize_model` for source rendering](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/photutils/datasets/images.py).
The [M67 and SDSS study](benchmarks/development301/README.md) tests
the explicitly requested integrated mode. It includes real inputs
and artificial sources. Neither the repeated sampling of one plate
nor the separate smoothing tasks count as runs of the selected
Photutils or Specutils guide. Their measured speedups leave the
ten-project denominator and votes unchanged.

## Changes in brightness

The [Kepler-69 plotting replay](benchmarks/development353/README.md)
is the current Lightkurve measurement. Stock took 32.50 seconds,
the previous settings took 17.42 seconds and adding automatic legend
acceleration brought this to 14.16 seconds. Paired speedups were
2.296× over stock and 1.229× over the previous settings. All 36
processes agreed on the recorded outputs including nine plots.
Only the full notebook counts. The five scatter cells, the search
cells and the separate ZTF sky maps add no votes. This leaves one
of ten selected projects above 100×.

The [Gaia DR3 measurement](benchmarks/development365/README.md)
calls Lightkurve's sky overlay correction on up to 6,306,468 stars.
This separate use of the same package ran 1.116× as fast and the
full FITS job ran 1.114× as fast. The Kepler-69 notebook still
determines Lightkurve's single vote.

The [earlier FITS replay](benchmarks/development339/README.md) runs all 17
Lightkurve cells. Its paired median is 1.646× over stock. Adding both
FITS scopes gave 1.010× against the previous scopes on the same host.
This falls below the prespecified 5% threshold. All 36 processes agreed
on the selected outputs including nine plots. The earlier study ran on
a different host, so changes between published ratios do not measure
the incremental effect.

In the [unit parsing replay](benchmarks/development299/README.md), all 17
cells of the original Lightkurve notebook ran in 19.009 seconds at the
median, against 34.088 seconds for stock. The median paired speedup
was 1.801×. Enabling unit parsing on top of transit search, clipping
and binning had an inconclusive incremental effect. All 36 processes
agreed on the selected observations on that host. Earlier hosts had
different stock digests. Lightkurve still contributes no 100× vote.

The [Kepler-69 analysis](benchmarks/development293/README.md) uses
the same star as the selected Lightkurve tutorial. It fits Gaussian
Bayesian Blocks to differential flux. Reading all 17 quarters through
export of the fitted edges ran 135.69× faster, with a 95% interval
of 132.35–136.14×. The smaller overlapping series measured 27.12×
and 60.98×. This analysis answers a separate question from periodic
transit detection. Lightkurve retains its original weight and outcome.

The [paired FITS comparison](benchmarks/development294/README.md)
adds faster column processing to the same fit. In the 17-quarter job
it improved elapsed time by a factor of 1.54 over accelerated fitting
alone, giving 253.08× over stock. The additional H.E.S.S. file audit
examines event and response tables. Both tests are supplementary.
The original Lightkurve and Gammapy replays still determine their votes.

An [additional notebook check](benchmarks/development294/README.md#lightkurve-transit-notebook)
applies the column optimization during the original Lightkurve transit
search. The observed outputs matched across all 17 cells, including nine
plots. This check contributes evidence on parity only.

## Gamma-ray spectra

The [Minuit replay](benchmarks/development351/README.md) supplies
the Gammapy measurement in the [ten-project comparison](workflow-timings.md).
Across eight hosts the 107 statements took 100.79 s with the original
packages, 9.92 s with the previous scopes and 9.87 s with batching enabled
during Minuit fits. The full speedup was 10.213× (95% interval 9.440–10.773×).
The extra 1.015× over the previous settings fell below the 5% threshold.
The 132 fits inside the estimators improved by 1.175× over the previous
settings. These fits and three standalone sizes carry no extra votes.

The [earlier map study](benchmarks/development344/README.md) measured
9.905× over stock. Each replay measures all arms on the same hosts.
Use the paired comparisons within a replay to assess individual options.

In the [WCS copy replay](benchmarks/development341/README.md),
the previous settings included region slicing.
The full 107-statement tutorial took **110.71 s with Gammapy and Astropy**,
**11.44 s with the previous scopes** and **11.24 s with WCS copies added**.
The median paired speedup over stock was **9.94×** (95% interval 9.84–10.01×).
Adding the WCS scope gave **1.025×** over the previous configuration
(95% interval 1.018–1.029×). That falls below the study’s 5% threshold.
Within the tutorial, the 41 energy selections improved by **1.067×**.
The three standalone WCS batches carry no additional votes.

In the [earlier region copy replay](benchmarks/development338/README.md),
the baseline was the batched spectrum configuration.
Across eight hosts the full tutorial ran 9.471× as fast as stock
(95% interval 9.220–9.810×). Adding region copies gave 1.040× over
the previous configuration, below the 5% threshold. The nested energy
selections and the separate sweeps add no votes. The 16 and 64 spectra
repeat the same four observations.

The [earlier batching study](benchmarks/development337/README.md)
tested WStat on the same observations.
Across eight hosts the 107 statements ran 9.273× as fast as stock
(95% interval 9.173–9.518×). Adding batching to the prior scopes gave
1.028×, below the study's 5% threshold. The two estimator calls and
the separate 25-value scans add no votes. The larger scans repeat four
independent responses.

In the [earlier joint fit replay](benchmarks/development333/README.md)
the full tutorial ran 8.976× as fast as stock across eight hosts
(95% interval 8.496–9.353×). Enabling joint fits gave another 1.102×
relative to the previous settings on those hosts. The joint fit itself
ran 6.360× as fast as stock.

In the [flux fitting replay](benchmarks/development332/README.md)
the full tutorial ran 8.233× as fast as stock
(95% interval 8.033–8.628×) and 1.124× as fast as the prior scopes.
Six fits and their plots ran 2.807× as fast as stock. They contribute
to the full tutorial time and carry no additional weight.

In the [earlier sensitivity replay](benchmarks/development322/README.md),
the original 107 statements ran 7.257× as fast as stock (95% interval
7.125–7.482×) and 1.147× as fast as the previous configuration in
the same eight jobs. The 41 nested sensitivity searches reached 50.286×.
These searches and the synthetic grids have no separate votes.

The [shared model replay](benchmarks/development320/README.md) used
the same four H.E.S.S. observations. Its complete analysis ran
6.191× as fast as stock (95% interval 6.156–6.265×) and 1.186× as fast
as the prior three scopes. All eight jobs matched their local stock
observations. Only the complete tutorial counts toward the goal.

The [previous WStat fit replay](benchmarks/development317/README.md)
measured the effect of adding WStat to the earlier scopes.
Eight jobs ran the complete tutorial with the original packages twice,
the sensitivity and covariance scopes together, and all three scopes.
The speedup was 5.201× over stock (95% interval 5.101–5.294×) and
1.619× over the two scopes. Selected observations matched on each host.
The separate scans up to 1,048,576 bins carry no weight.

In the [previous covariance replay](benchmarks/development314/README.md),
all 107 statements ran with stock packages, a second stock process,
sensitivity acceleration alone and both optimizations. Eight paired
jobs measured 3.210× over stock (95% interval 3.200–3.265×)
and 1.293× over sensitivity alone. Observations matched within each
job. The tutorial uses one- and five-parameter matrices. The additional
constructed matrices up to 1,000 parameters carry no weight.

The earlier [sensitivity replay](benchmarks/development292/README.md) follows
the original Gammapy H.E.S.S. tutorial on four observations. The full
analysis measured 2.499× over stock with an explicit downstream scope.
Its public stock measurements produced two different sets of energy
axes and fit results. Same-host observations agreed. The separate
arithmetic tests on repeated values up to 1,048,576 bins carry no
additional votes. Gammapy retains its original weight and no 100× vote.

## Transit predictions and scheduling

The [time arithmetic study](benchmarks/development282/README.md) adds
the Kepler DR25 signal catalog and replays the selected Astroplan
tutorial. Kepler transit prediction uses published ephemerides. It
does not perform the transit search in the selected Lightkurve notebook.
The three overlapping catalog sizes contribute no additional votes.

The original Astroplan tutorial still stops on step 45. The separately
corrected version ran 1.963× faster than stock using the observing and
time scopes together. The [stock checks](benchmarks/development282/SCHEDULE.md)
isolate a one-step floating-point difference in the same slew duration
in two schedules across hosts. All compared configurations agree within
the timed job. Astroplan keeps its original weight and no speed vote.

## Lensing and radio observations

The original project list now has execution evidence for each project,
including partial and adapted cases. The lensing and cube workflows
each retain one tenth of the engineering denominator. The lensing
notebook is the first qualifying 100× result.

* With [shared grids and ordered vector sums](benchmarks/development298/README.md)
  the complete three-lens notebook measured 104.280× over stock on
  one CPU (95% interval 103.104–105.081×). The stock control interval
  was 0.989–1.003×. Each of the five audit runs agreed on 200 sampler
  moves and both random states. All 55 runs agreed on recorded outputs.
  The separate four-CPU run, inner sampling clock and three distance
  scans add no votes. The score covers this downstream scope, CPU
  and dependency set. It does not predict performance on other hosts.
* With [independent emcee proposals](benchmarks/development297/README.md)
  the complete notebook ran 50.171× faster on one CPU (95% interval
  48.606–51.814×). The separate four-CPU comparison measured 94.842×
  (89.972–96.568×). The single-CPU notebook is the scoring case.
  Both configurations matched every recorded move in their audit.
  The [other comparisons](benchmarks/development297/REPORT.md)
  include the sampling stage and observed distance chains.
* The [three-lens notebook with distance reuse inside hierArc](benchmarks/development295/README.md)
  ran 14.912× faster than stock (95% interval 14.806–15.146×) and
  1.355× faster than the five-scope configuration on the same host.
  All 36 processes agreed on the recorded outputs. An independent
  two-process replay also matched all 53,817 predictions and likelihoods.
  This is one project with six scopes. The additional scans of observed
  systems carry no votes.
* The [three-lens notebook with posterior density reuse](benchmarks/development289/README.md)
  ran 11.917× faster than stock (95% interval 11.627–12.175×)
  and 1.529× faster than the four-scope configuration on the same
  host. All 36 processes agreed on the recorded outputs. Adding a
  third lenstronomy scope preserved the selected notebook and its
  weight. The three observed lens scans and the stock sensitivity
  experiment contribute no additional votes.
* The [three-lens notebook with Hubble scales and angular distances](benchmarks/development281/README.md)
  ran 7.485× faster than stock and 1.221× faster than the previous
  configuration in paired rounds. This includes two lenstronomy scopes.
  The stock log probabilities varied across machines by up to two
  binary64 steps. Stock and accelerated results matched on each
  comparison host. The 104.498× DESI model loop and 2.200× SDSS
  distance calculation are separate measurements outside the notebook.
* In the [previous three-lens run](benchmarks/development280/README.md) the
  full notebook sped up 6.24× with a stable control. Changing the
  constructor alone while keeping the lenstronomy grid scope gave
  1.21× over the earlier configuration on the same host. The three
  DESI chain prefixes cleared 100× for the model and density loop.
  These overlapping samples measure one operation outside the
  selected notebook and add no votes.
* The [earlier three-lens notebook run](benchmarks/development275/README.md)
  runs on lenstronomy 1.14.0 and hierArc 1.1.2 without a KDE alias.
  All 24 timed workers matched the stock observations. The two explicit
  scopes include a change to a downstream interpolation method. The
  observed 4.53× ratio had an inconclusive timing control.
* [Earlier cosmographic posterior sampling](benchmarks/development264/lensing/README.md)
  records both the dependency failure and a separate full chain using
  the upstream KDE method rename on both sides. One CGS search served
  17,940 models per adapted candidate run.
* [FITS-cube analysis](benchmarks/development264/radio/README.md)
  covers the original H I data and an explicit IRSA map variant. ESA
  archive access and the original infrared calibration remain open.
  The [spectral moments replay](benchmarks/development300/README.md)
  times those same adaptations with and without Rust integration along
  the velocity axis. The separate three-map calculation measured 5.11×
  on the full cube with automatic selection. All three sizes overlap
  and remain part of this one project.
  The [WCSAxes replay](benchmarks/development318/README.md) now supplies
  the H I row. Its 16 paired rounds measured 1.070× [1.064, 1.081]
  with rendering through the velocity plot. The two Herschel variants
  and the coordinate batches supply no additional project votes.

The [observations manifest](benchmarks/development264/observations.json)
ties the 10 process records to the measured build. The automated
[checks](../checks/workflow_notes.py) compare their contents and file
digests without fetching any scientific data. A full reproduction needs
the corresponding uv profile, published inputs and run instructions.

## Practical workflow families

| Family | Public project and candidate analysis scope | Core capabilities to validate |
|---|---|---|
| CCD reduction | [CCDProc](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst): calibration, uncertainty/mask propagation and image combination | CCDData, units, FITS, clipping, WCS and metadata |
| Image photometry | [Photutils](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst#L1004): annular background and aperture fluxes; broader background/PSF cases retained as adjacent evidence | statistics, SigmaClip objects, tables, models, units and WCS |
| Image mosaics | [Reproject](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst): survey tiles through projection, coaddition and background matching | FITS, WCS interfaces, coordinates, footprints and flux semantics |
| Spectral analysis | [Specutils](https://github.com/astropy/specutils/blob/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/docs/index.rst#L83): SDSS spectrum, continuum fitting, normalization and equivalent width | FITS, quantities, SpectralCoord, uncertainties, modeling/fitting and statistics |
| Radio cubes | [spectral-cube tutorial](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb): HI4PI/Herschel cube selection, moments and image comparison | multidimensional FITS/WCS, units, masks, table selection and reprojection |
| Time-domain photometry | [Lightkurve](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb): Kepler-69 preparation, transit search and diagnostics | TimeSeries, Time, clipping, table stacking, units and BoxLeastSquares |
| Observing plans | [Astroplan](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst): APO targets, constraints, filter transitions and scheduling | Time, locations, SkyCoord, AltAz, Sun/body coordinates and IERS |
| High-energy spectra | [Gammapy](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py): H.E.S.S. Crab extraction, joint/stacked fitting and flux points | FITS/Table/Time, coordinates, WCS, units and statistical fitting |
| Solar imaging | [SunPy](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py): AIA differential-rotation reprojection with both coordinate contexts | custom solar frames, Time, WCS, units, maps and reprojection |
| Lensing cosmology | [lenstronomy/hierArc tutorial](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb): distance simulation through posterior sampling | cosmology construction/distances, quantities, interpolation and fitting |

These are ten project candidates, not ten admitted or passing workflows. The
[machine-readable profile](workflow-evidence/profile.json) records every
selected version and recipe. Source, dependency, import-path, paper, data and
compiled-control evidence is retained in the
[imaging report](workflow-notes/imaging.md),
[spectroscopy/radio/solar report](workflow-notes/spectroscopy-radio.md)
and [time-domain/cosmology report](workflow-notes/time-domain.md), with
[archive/file hashes](workflow-evidence/source-index.json). Capability surfaces
include conditional dependency code; actual calls and runtime shares need
profiling. Adjacent examples do not silently extend a selected recipe. The separately
[pinned official tutorial corpus](workflow-corpus.md) supplies additional core
API/state checks. Its 17 proposed recipes are not extra frequency votes for
projects already represented above.

## Additional survey operations

The [packed flag study](benchmarks/development288/README.md) reads
the same Fermi LAT week at three overlapping sizes. Filtering SOURCE
and FRONT flags and saving six columns took 349 ms for 3,776,789
events with Rastropy and 1,851 ms with Astropy. The separate full-week
`Table.read` comparison failed the stock control. These operations
add no project votes. They measure handling event lists before further
quality cuts, instrument response calculations or fitting.

The [photon study](benchmarks/development261/REPORT.md) uses
[Astropy's adaptive histogram workflow](https://docs.astropy.org/en/stable/visualization/histogram.html)
on public Fermi LAT data. A separate check uses
[Gammapy's event lists](https://docs.gammapy.org/2.0/api/gammapy.data.EventList.html)
and four H.E.S.S. Crab observations to compare plots and data.
The check supplies adaptive energy edges to Gammapy. Neither task
replays the selected spectral fitting tutorial or adds a project vote.

The [NEOWISE and Fermi study](benchmarks/development252/REPORT.md)
examines TDB scale conversion with two different timestamp distributions.
[Astropy's time guide](https://docs.astropy.org/en/stable/time/)
uses `times.tdb` as one step in a light travel calculation.
[PINT's default observatory conversion](https://nanograv-pint.readthedocs.io/en/stable/_modules/pint/observatory.html)
also calls this property. The [NEOWISE source table](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html#mjd)
provides repeated frameset times. The [Fermi event list](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
provides a distinct arrival time control. These common operations supply
additional behavioral and timing evidence. Neither earns a project vote.
The [MJD comparison](benchmarks/development253/REPORT.md) repeats the
same file-to-array expression with new Rust input and output kernels
and measures both builds on the same rows. The three overlapping
NEOWISE sizes describe one operation.

The [arrival time study](benchmarks/development254/REPORT.md) follows
the [Astropy timing guide](https://docs.astropy.org/en/stable/time/)
through the addition of a barycentric light travel delay. The
[Susie timing implementation](https://susie.readthedocs.io/en/latest/_modules/src/susie/timing_data.html)
also combines these operations. The benchmark retains a separate
sky direction for every detection and fixes the observer at the
geocenter. It exercises the API on public measurements. It omits
spacecraft orbit corrections and the rest of the downstream project.
The follow-up sidereal calculation reuses the same time instances.
These samples leave the project denominator unchanged.

The [biweight study](benchmarks/development256/REPORT.md) combines
[Astropy grouped tables](https://docs.astropy.org/en/stable/table/operations.html)
and [IRSA survey lists](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
for a variability screen. An independent use of the estimators appears in
[Photutils background estimation](https://docs.astropy.org/projects/photutils/en/stable/user_guide/background.html).
The CCD comparison includes both the individual estimators and
`Background2D`, which can bypass Astropy's callbacks. These are
supplemental tasks. Input sizes, repeated estimators and alternative
interfaces contribute no additional project votes.

The [per-project comparison](benchmarks/development254/CALLS.md)
checks 128 names in automatic and forced-reference modes. Their
share of recognized call sites reaches 90% in each of ten source
releases used for selection. A separate leave-one-project-out
calculation finds only 61.7% mean coverage for a list selected
from the other nine. This limits extrapolation to new projects.

The [ZTF matched-position study](benchmarks/development307/README.md)
uses the Astropy matching and offsets guide. It measures a catalog task
and two components on overlapping data. All are supplementary. No size,
component or downstream test adds a project vote.
The [fresh-tree follow-up](benchmarks/development308/README.md) reuses
the same sources, data cuts and one-way selection. It separately checks
cached and uncached matching and has the same zero additional weight.

The [tiled CCDData replay](benchmarks/development328/REPORT.md)
runs all 31 statements on an Intel Xeon host. It measured 6.565×
(6.513–6.599) versus stock, 1.102× (1.095–1.105) versus errors alone,
and 1.058× (1.051–1.061) versus the prior CCD mode on the same CPU.
The project chart uses these 40 paired rounds. Its stock and accelerated
times differ from the earlier AMD host. Only the within-host comparison
measures the effect of this revision. CCDProc still has one vote.

The [CCDData arithmetic replay](benchmarks/development327/REPORT.md)
times all 31 statements with the default cosmic-ray filters and
`accelerate_uncertainties(ccd_arithmetic=True)`. The guide ran 7.339×
as fast as stock (7.324–7.346) and 1.059× as fast as the same build
with that option off (1.057–1.061). All 62 observations matched. This
was the earlier AMD measurement.

The [tiled detector replay](benchmarks/development326/REPORT.md)
adds an optional detector to the same 31 statements. It ran 5.574×
as fast as stock (5.509–5.638) and 0.948× as fast as the default
configuration (0.937–0.967). The project table retains the default
detector. Both runs are below 100×. The larger Palomar images
exercise the detector alone and have no separate vote.

The [CCDProc cosmic-ray study](benchmarks/development325/README.md)
replays all 31 statements with the same observer. All 62 recorded
outputs matched within the host. Across 32 rounds, the full guide
reached 6.830× (6.782–6.875) against stock and 1.682× (1.667–1.693)
against the same build with separable median acceleration disabled.
The guide retains its single project slot below 100×. The Palomar
operations give separate results on the same exposure at three sizes.

The [CCDProc missing error study](benchmarks/development313/README.md)
repeated all 31 guide statements in 32 paired rounds. The ratio was
3.707× (3.684–3.716) against stock and 1.013× (1.011–1.016) against
the previous build. All eight uncertainty calls used Rust. The project
remains below 100×. Palomar gain and background operations carry no
separate votes.

The [CCDProc detector noise study](benchmarks/development306/README.md)
reran all 31 guide statements. Both new Rust operations ran once per
call. The paired median was 3.550× versus stock (3.495–3.583) with a
stable control. The 0.995× ratio against the prior build (0.960–1.002)
was inconclusive. This replaces the earlier guide timing in the project
summary. CCDProc remains below 100×. The Palomar reductions and isolated
detector timings carry no additional votes.

The [CCDProc histogram study](benchmarks/development287/README.md)
repeated the full guide with both scopes. The paired median against
stock was 3.513× (3.487–3.531) and the control passed. The guide used
the existing rank filter. Its ratio against the previous build was
1.000× (0.996–1.005), an inconclusive change. The new histogram path
ran on the three Palomar cuts. Those component and reduction timings
leave the CCDProc project vote at zero. Both guide runs matched stock
on their own hosts. Each also matched a complete, previously recorded
stock CPU profile. Ten of 62 observations differed between hosts.

The [CCDProc follow-up](benchmarks/development284/README.md) measured
3.67× on the same 31 statements across 32 paired rounds. All 62 recorded
outputs matched within the timing host. A stock-only experiment reproduced
ten cross-machine differences by varying the NumPy and OpenBLAS CPU settings.
The guide still contributes zero qualifying votes. The gain correction
measurements are components of the same pipeline.

The [CCDProc reduction study](benchmarks/development267/README.md)
replays all 31 selected guide statements with fixed random inputs. The
excerpt covers both cosmic-ray algorithms and ends with `ccd_process`.
Stacking is covered by separate studies. The two guide series agree on
62 recorded observations and neither qualifies for 100×. The Palomar
detector and two overlapping crops measure an adapted calibration
pipeline. Their timings add no projects or votes.

The [Palomar FITS and calibration comparisons](benchmarks/development251/REPORT.md)
separate unchanged FITS reads from image preparation. The [Astropy CCD
guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/02-02-Calibrating-bias-images.html)
describes row overscan and trimming. Its [bad-pixel section](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/08-02-Creating-a-mask.html)
discusses deriving image masks. The measured cuts and reduction steps
are study choices. The comparison adds no CCDProc project qualification.

The [Palomar image study](benchmarks/development250/REPORT.md) adds a
missing-pixel workload. [Astropy documents the interpolation API](https://docs.astropy.org/en/stable/api/astropy.convolution.interpolate_replace_nans.html).
[Zaritsky et al. 2024, page 8](https://pure.rug.nl/ws/portalfiles/portal/1065684953/Zaritsky_2024_AJ_168_69.pdf#page=8)
describe its use in LIGHTS survey processing. [DKIST's DL-NIRSP calibration
guide](https://docs.dkist.nso.edu/projects/dl-nirsp/en/latest/bad_pixel_calibration.html)
identifies it in bad-pixel correction and [SImMER's published source](https://simmer.readthedocs.io/en/stable/_modules/simmer/image/)
calls it during image combination. We measured a separate Palomar recipe
and selected SImMER functions. The evidence establishes use in multiple
settings. It supplies no user-frequency estimate or additional project votes.

The [automatic Parquet read study](benchmarks/development249/REPORT.md)
uses Astropy's [format registry](https://docs.astropy.org/en/stable/io/registry.html)
on fixed-size survey vectors. It separately checks a packed variability
recipe across [all five order-3 ZTF partitions](benchmarks/development249/raw/shards.json).
These are files within one release. Only pixel 558 and its prefixes
are timed. The five-file check broadens the input sample and leaves
the ten-project denominator unchanged.

The [Parquet reader comparison](benchmarks/development248/REPORT.md)
separates an ordinary [Astropy table read](https://docs.astropy.org/en/stable/io/unified_table_parquet.html)
of equal-length vectors from a packed light-curve API for the
[IRSA ZTF survey](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/).
The latter changes the recipe. A separate timing covers the existing
grouping expression with scoped acceleration. The survey examples share
one shard and add no project votes. The [installed-wheel comparisons](benchmarks/development248/raw/recurrence.json)
exercise 107 names associated with 2,581 of 2,848 direct calls in the
public source sample. Call counts do not measure runtime or user frequency.

The [ZTF grouping and last-observation study](benchmarks/development247/REPORT.md)
checks two tasks using the same observations. It times the complete
variability calculation from a Parquet file, and separately selects the last
good observation per retained object from an existing table. The latter
uses the [Astropy unique contract](https://docs.astropy.org/en/stable/api/astropy.table.unique.html)
and an independent time-order check. The public-source sample again covers
107 direct call names. These checks do not establish how often astronomers
run either task.

The [ZTF clipping study](benchmarks/development246/REPORT.md) measures
per-object clipped statistics after filtering observations from DR24.
It compares both table and column aggregation with the original Astropy
table calculation. The same survey shard underlies several studies.
The experiments add no separate projects to the denominator.

The [Palomar comparison](benchmarks/development244/REPORT.md)
measures clipped averaging, median combination and clipped summaries
at three detector sizes. It includes an original-function repeat,
the tile methods and the whole-list implementation. The [calibration
check](benchmarks/development244/calibration.py) compares two serialized
science products. These measurements belong to the same CCD reduction
family and carry no additional project weight.

The [combined image reductions](benchmarks/development243/REPORT.md)
follow CCDProc clipping through averaging and uncertainty calculation.
An extra [calibration check](benchmarks/development243/calibration.py)
uses fourteen exposures, including g and i flats and science crops. It
checks output FITS products independently of the timing runs. Neither
study replaces the selected reduction-toolbox recipe.

The [CCDProc image combination study](benchmarks/development242/REPORT.md)
uses six observed Palomar LFC bias frames. It checks clipping and the
resulting master bias, including uncertainty and mask propagation.
It measures one stage of CCD reduction. Calibration of the science
exposures remains outside that measurement.

The [ZTF Source Classification Project](https://academic.oup.com/mnras/article/505/2/2954/6284767)
uses median absolute deviation to characterize variability. The
[DR24 scatter study](benchmarks/development241/REPORT.md) combines the
[Astropy grouping interface](https://docs.astropy.org/en/stable/table/operations.html)
with [`mad_std`](https://docs.astropy.org/en/stable/api/astropy.stats.mad_std.html)
and compares a vectorized implementation on the same data. A
[spelling scan](benchmarks/development241/raw/incidence.json) across
ten pinned source releases found five calls spelled `group_by` and
four spelled `mad_std` or `median_absolute_deviation`. None used the
exact chain `.groups.aggregate(...)`. Dynamic calls, aliases and other
consumer code can escape that search. The project votes and their
denominator stay unchanged.

## Which Astropy calls recur in the public code?

The [index and stable sort scan](benchmarks/development259/sites.json)
found nine calls spelled `add_index` and five sort calls requesting
stable order in the ten releases. Some are NumPy calls. Receiver types
and execution counts remain unknown. The [ordered ZTF study](benchmarks/development259/REPORT.md)
uses original Astropy tables and compares lookup alone, lookup with
sorting, and a separate follow-up with indexed slicing. These designed
cases add no project votes.

The [catalog study](benchmarks/development245/REPORT.md) extends the
ten-release scan with paired examples for 107 names, accounting for
2,581 of the 2,848 direct call sites. Ninety of these names resolve to
the original Astropy object. The site count measures the reach of the
test selection, with no estimate of native execution or user frequency.
Instance methods need separate evidence. Rubin Butler's
[catalog helper](https://github.com/lsst/daf_butler/blob/29.0.1/python/lsst/daf/butler/cli/utils.py#L1122-L1163)
constructs an ordered set of column names and calls `Table.sort`.
The [integration tests](benchmarks/development245/test_butler.py) run
that helper on real ZTF data and registry fixtures. They add no project
vote and no entries to the direct-call ranking.

The [current wheel check](benchmarks/development244/RECURRENCE.md)
compared examples for each of the 85 recurring names in both automatic
and forced-reference modes. The [machine-readable mapping](benchmarks/development244/raw/recurrence.json)
ties each name to a passing test. This gives selected behavioral
evidence independently of the performance denominator.

The [release survey](benchmarks/development229/raw/calls.json)
finds 19 direct uses of `table.vstack` in Gammapy, Lightkurve,
Photutils and SunPy. The [stacking study](benchmarks/development239/REPORT.md)
exercises two of [Gammapy's calls](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/data/event_list.py#L164-L196)
on public photon lists. These are related operations in one project.
The complete spectral analysis and its qualification remain separate.

Gammapy's [event reader](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/data/io.py)
also adds a duration array to a scalar epoch. The [arrival time
study](benchmarks/development240/REPORT.md) traces that expression in
four H.E.S.S. files and times the Fermi pipeline at three sizes.
Both studies exercise parts of the same project's analysis.

On the [arrival time wheel](benchmarks/development240/REPORT.md), the
[name check](benchmarks/development240/raw/extended.json) resolved
all 260 names with optional dependencies installed. Of the 85 names
used by at least two projects, 70 share the reference callable or
bound method. The other 15 include `table.vstack`. Their 549 call
sites are potential uses. The static scan cannot measure how often
these run or which arguments reach Rust.

A [release-wide scan](benchmarks/development229/SURVEY.md) covers
1,060 Python modules from the ten selected projects. It identifies
2,848 direct calls to 260 distinct names. Across two or more projects,
85 names account for 2,244 sites. Quantity and WCS appear in eight
projects apiece. The full ranking includes methods, decorators and
exception classes. The result measures source recurrence, with no
inference about how often a person runs each call.

A [scan of 49 retained Python files](benchmarks/development218/DIRECT.md)
identified 563 direct calls to 117 distinct Astropy targets. Twenty-four
appeared in multiple projects. Quantity construction recurred most often
by project count. [Selected behavior checks](benchmarks/development218/test_direct_calls.py)
exercise those 24 targets against Astropy in both backend modes. The scan
omits calls through instances and ambiguous aliases. It measures the
selected source files and cannot establish population frequencies or
execution time.

A follow-up checked the [Gammapy EventList implementation](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/data/event_list.py#L257-L281).
Its `radec` property passes two degree Columns to SkyCoord. The
[event-coordinate study](benchmarks/development225/REPORT.md) exercises
that call on four observations from the
[H.E.S.S. public test release](https://arxiv.org/abs/1810.04516).
It measures one dependency and several ways to use it. The original
ten-project denominator and the separate full-recipe obligations stay
unchanged.

An [ECSV-specific scan](benchmarks/development230/raw/incidence.json)
found four attribute calls that read using a literal ECSV format keyword
and no such writes. This filter misses variable arguments and inferred
formats. The [JWST white-light step](https://jwst-pipeline.readthedocs.io/en/1.20.2/_modules/jwst/white_light/white_light_step.html)
provides an external example of ECSV output. The [ZTF catalog study](benchmarks/development230/REPORT.md)
uses that interface on real photometry and keeps these measurements
separate from the ten project scores.

A [follow-up study](benchmarks/development231/REPORT.md) exercises
the original Astropy imports inside three public packages. Of six examples,
only the Specutils DESI spectrum used Rust. The SDSS spectrum, both HAWC
catalogs in Gammapy and two Photutils model images used Astropy. All six
matched their respective reference observations. These examples cover
file interchange and selected subsequent operations. They do not establish
the speed of the full spectral analysis, high-energy or photometry recipes.

The [ten-release survey](benchmarks/development229/SURVEY.md) found
54 direct calls to `io.fits.open` across seven packages. Which columns
are subsequently read matters. The [FITS study](benchmarks/development232/REPORT.md)
measured identifier access, file updates and ASCII numbers on SDSS and
ZTF observations. [Gammapy's 4FGL reader](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/catalog/fermi.py#L2082-L2147)
kept byte columns on the NASA file and used no Rust text conversion.
An explicit Unicode read used 15 native conversions on the same file.
These comparisons add no complete project score.

The [Astropy formatting guide](https://docs.astropy.org/en/stable/coordinates/formatting.html)
demonstrates coordinate labels and a
[Data Carpentry lesson](https://datacarpentry.github.io/astronomy-python/instructor/02-coords.html)
formats sky positions for an archive query. A
[scan of ten releases](benchmarks/development233/raw/incidence.json)
found 121 calls spelled `.to_string(...)` across 1,089 Python files.
These include units, individual angles and diagnostics. A method name
cannot establish the runtime type or the size of the input. The
[target export study](benchmarks/development233/REPORT.md) tests the
array operations at survey scale without assigning a project a speed vote.

The same ten distributions included 130 direct calls to Time in four
projects and 23 to TimeDelta in three. The [Fermi arrival-time
study](benchmarks/development235/REPORT.md) uses Gammapy to prepare
and select events around the 2016 leap second. This measures a
time-domain operation. The separate [Gammapy replay](benchmarks/development255/REPORT.md)
uses all 107 statements of the selected H.E.S.S. Crab tutorial. It compares
selected scientific state at 19 checkpoints. The event-centered cutouts
in that study add scale tests without additional project votes.

The [release scan](benchmarks/development229/raw/calls.json) identified
46 direct calls to `units.spectral` across spectral-cube, Specutils
and SunPy and nine to `units.spectral_density` in Specutils. The
[DESI conversion study](benchmarks/development234/REPORT.md) tests
those operations on real spectra, including a Specutils conversion
that also propagates uncertainty. The selected Specutils project
recipe additionally requires continuum fitting and equivalent width,
so the conversion measurements supply no independent project vote.

FITS opening occurs at 54 direct call sites in seven of the ten packages.
The [Hale camera study](benchmarks/development236/REPORT.md) checks FITS
headers, data and checksums in six bias, six flat and two science frames.
It measures one part of the CCD reduction workflow. Full calibration,
combination and uncertainty propagation remain separate requirements.

The [source survey](benchmarks/development229/raw/calls.json) identified two
LombScargle construction sites in Lightkurve, one in each Astropy version
branch. The [period search study](benchmarks/development237/REPORT.md)
measures Lightkurve's current branch on Kepler-69. That workflow tests a
different periodogram from the selected box least squares tutorial, so it
does not increase Lightkurve's weight or count as another project.

## Selection and scoring rules

1. Select a complete official recipe and its actual dependency implementation,
   then retain source/data identity and every cell, expected failure, output,
   mask/unit operation and side effect. Do not substitute a fast kernel for the
   complete recipe. An incomplete tutorial exercise is an admission gap, not a
   passing analysis.
2. Prefer the latest stable project release whose declared requirements permit
   the chosen oracle. Verify behavior separately: dependency bounds are not a
   runtime-compatibility proof. Keep newer-version incompatibilities visible.
   Different oracle environments require separately locked profiles.
3. Use equal weight per independent project for the initial engineering
   benchmark profile. This is an explicit balancing assumption, not a survey
   result. Extra snippets, datasets or repeated sizes do not increase a
   project's vote. Report project and size results individually as well.
4. Rank API implementation priorities by independently verified project/API
   incidence, then profile complete recipes before attributing cost. Distinct
   imports, call counts, citations, stars and downloads are different signals;
   none is silently converted into a fraction of astronomers.
5. Keep compatibility, actual native dispatch and speed as separate measures.
   Reference reuse may preserve behavior but earns no native-speed credit.
   Record actual class/state gaps; do not normalize them away. Unadmitted,
   failed and skipped cases remain in the inventory and are unverified.
6. For a demonstrated 100× result, require the predeclared parity gate, at least
   five paired rounds, a passing A/A screen and a 95% speedup interval whose
   lower endpoint is at least 100. A point ratio alone does not meet that
   threshold. The existing `faster` verdict tests a gain over 1×, so it is not
   automatically a 100× verdict.
7. Retain existing compiled and algorithmic alternatives. Measure original
   inputs first and separately named medium/large/super derivatives afterward.
   Disclose local-data preparation, I/O, plotting and startup boundaries; do
   not imply faster remote-service latency from a CPU-kernel result.

The initial project-balanced 90% engineering target means nine of these ten
project workflows meeting the declared conditions. This is an operational test
denominator for the user's requested broad scope. It does **not** establish a
population-weighted 90% claim, which remains unverified alongside the full
performance objective. The [current results](workflow-notes/project-results.json)
have **one qualifying speed result out of ten**. None has established
full-state equivalence. Controlled Photutils and CCDProc experiments
agree on their declared observations.

The [additional cosmology call-site check](workflow-notes/cosmology.md)
finds vector ages in Synference and catalog distances in GraphWeb_DESI, alongside
a scalar group-finder path that cannot reach the new vector strategy. These
source observations motivate separately named stress tests; they do not add
projects to this denominator, establish typical row counts or qualify speed.

## Observing schedules

The [interleaved-grid study](benchmarks/development271/README.md)
reproduced the original line 322 failure in all four checks. With two
variable names corrected, the 84-step scheduler took 23.05 s with
stock Astropy and 14.13 s with the new observing scope over eight
paired rounds. The 1.63× ratio passed the timing screen. The earlier
scope took 17.93 s. These measurements describe the corrected example.
The [original project](workflow-notes/project-results.json) remains
unqualified. All three additional SDSS sample sizes failed the stock
timing screen.

The [lunar illumination study](benchmarks/development270/README.md)
calls Astroplan at recorded NEOWISE timestamps, including all costs
from opening the local file through returning the fraction for every
detection. This separate task does not exercise the scheduler, evaluate
its constraints or add a vote to the project count.

The [Astroplan replay](benchmarks/development262/CHECKS.md) includes
the original example's failure on line 322 and a separate execution
with two variable-name corrections. It checks transitions, constraints,
score arrays, cached coordinates and rendered curves. Target iteration
order can change plot colors even between stock processes. The evidence
preserves those differences. It adds no speed vote for the original
recipe. The [NEOWISE and Fermi measurements](benchmarks/development262/METHOD.md)
test repeated and distinct timestamps separately from this denominator.
The [GCRS follow-up](benchmarks/development263/REPORT.md) compares
scoped acceleration and local imports on one NEOWISE region. Its
six-region parity study and two-site Astroplan constraint checks
add no project votes. Neither approach passed the stock timing check.

## Solar differential rotation

The [latest single-CPU replay](benchmarks/development330/README.md)
ran the complete example in 5.24 s versus 8.28 s with stock Astropy.
The median paired speedup was 1.583× (95% interval 1.567–1.600×).
Compared with the pre-study build on that host, 1.014× fell below
the 5% threshold. The [first trial](benchmarks/development330/INITIAL.md)
exposed a slowdown computing norms of packed positions. The corrected
build leaves those calls with Astropy. All three additional coordinate
grids are diagnostics and carry zero project weight.

The [earlier one-CPU replay](benchmarks/development310/README.md) includes the
entire SunPy example. Across eight paired rounds it ran 1.475× as fast
as stock Astropy (95% interval 1.463–1.486×). Compared with the previous
Rastropy build, 1.023× (0.984–1.032×) was inconclusive. That build
handled 33 additions and 11 subtractions during the preflight.
The three prepared coordinate grids measure individual additions and
carry no extra weight. Only one of ten projects has qualified at 100×.

The [earlier SunPy replay](benchmarks/development279/README.md) uses the original
example and the registered 1024² AIA image. It includes both coordinate
contexts, both reprojections and both rendered figures. Ten paired rounds
gave 1.732× over Astropy with up to four workers and 1.514× in serial.
The stock timing control passed. All selected observations matched
within the run. Stock μ map hashes and some warnings varied across hosts.
The example remains below 100×.

The viewing-angle grids and the three coordinate sizes in the
[earlier experiment](benchmarks/development229/REPORT.md) add no
project votes. The [execution ledger](workflow-notes/project-results.json)
keeps the previous partial original run and later observations separate.

## Detector image processing

The [direct-call survey](benchmarks/development218/direct_calls.json)
identified two CCDProc calls to `block_reduce` and one call each to
`block_replicate` in CCDProc and Photutils. The
[image study](benchmarks/development227/REPORT.md) exercises the original
client code with real LFC detector data and a Horsehead FITS image. It adds
evidence about binning and background count maps. Neither operation completes
the chosen calibration and stacking or aperture photometry recipe. The
project denominator and qualifications stay unchanged.

## Coordinate selection evidence

The [degree separation study](benchmarks/development226/REPORT.md) adds
Gammapy EventList measurements and ZTF quality selection to the SDSS
catalog tasks. An Astroplan diagnostic compares the before and after state
of two schedulers. The data sizes and the number of internal calls carry
no additional project weight. The ten project denominator and nine
required successes stay fixed. This evidence measures parts of workflows
and cannot identify a population percentile.

## Consequences for implementation

The [downstream import audit](benchmarks/development211/downstream-imports.json)
now counts literal targets in 49 retained Python files across the ten selected
projects. Each project contributes at most once to each dotted path. All ten
imported `astropy.units`. Four projects each imported `SkyCoord`, FITS,
`Time` and `WCS`. This puts unit handling and preservation of class behavior
high on the compatibility test list. The counts include conditional imports
and omit dynamic calls, notebooks and documentation. They cannot establish
runtime share or astronomer frequency. See the
[measurement and sampling limits](benchmarks/development211/REPORT.md).

The current source audit already changes priorities:

- **Dependency import routing:** caller-only AST rewrites do not generally
  change a library's module-bound or deep Astropy imports. Test the real call
  sites and prove dispatch before claiming downstream acceleration.
- **Stateful/class APIs:** SigmaClip, TimeSeries, CCDData, fitting objects and
  WCS interfaces matter alongside standalone functions. An accelerated function
  with a similar name is insufficient evidence for these paths.
- **Existing compiled work:** periodograms, optimizers, image kernels,
  reprojection and NumPy/Dask cube reductions must remain in the reference.
  Removing Python callbacks from a different catalog recipe does not measure
  their performance.
- **Version coverage:** the 0.6 release is tied to Astropy 7.2.4 evidence. Newer
  lenstronomy/hierArc sources expose Astropy-8 and conflicting dependency needs;
  a compatible core distance example does not admit the full sampler.
- **Cross-cutting foundations:** units, FITS/tables, masks/uncertainties,
  coordinates, WCS and Time need broad parity coverage even where native speed
  remains unavailable. Measure their end-to-end share rather than assuming it.

Measured 0.6 artifacts and reports retain their archived sources. The
[completed 0.7 join matrix](workflow-notes/joins.md) separately measures
the integrated join paths, with no qualified project vote. This mix guides
broader work; it does not
replace the original goal with the already-fast catalog cases.

The 0.7 tree integrates the earlier
[deep-import candidate](workflow-notes/deep-imports.md), whose retained
78-case record identifies its historical prototype. Ten canonical local module
paths expose the package's existing local functions/classes and refresh bindings
through parent reloads. Module/file identity, module-global rebinding and other
introspection gaps remain explicit in the [current contract](parity.md#canonical-deep-imports-in-07).
No dependent-project replay or acceleration credit follows from these imports.

The [SigmaClip state investigation](workflow-notes/sigma-clipping.md) also
shows why a function wrapper is insufficient: repeated calls can retain stale
bounds, fast axis calls update different state, and cached reducers can survive
public attribute changes. Its small probes are empirical evidence for those
cases. A future no-axis subclass would also miss original instances and the
compiled/axis paths used by standard Photutils and CCDProc recipes; it earns no
downstream acceleration credit without an actual complete-recipe measurement.

The [first complete core Time replay](workflow-notes/time-execution.md)
now executes both variants with pinned offline resources: 32 statements plus
the original source skip. Numeric/storage state agrees in the declared bounded
observer; class identity differs, so strict observed parity fails. It records
no native route or speed result and adds no project vote. The
[Photutils uv profile](workflow-notes/photutils-profile.md) subsequently
passed independent runtime admission with its scientific pins unchanged.

The historical [Photutils preparation](workflow-notes/photutils-runtime.md)
retains all source units and tested executor/clock/plot/observer components.
The subsequent [complete replay](workflow-notes/photutils-execution.md)
executes all 35 units, including actual rendering, in two fresh references and
one candidate using the preserved 0.6 wheel. Captured text, warnings and errors
agree. Strict observed equality fails on 20 raw metadata dates and PDF/SVG
artifact bytes, also different between references; all other captured numerical
and table fields agree. Dates and IDs are retained, without adjusted parity.
Excluded object/figure state remains unverified. No native route or performance
was recorded, so this adds no scored project or speed vote.
The retained plotting sources have an accompanying
[Matplotlib license and provenance](workflow-notes/matplotlib-license.md).

The subsequent [controlled Photutils replay](workflow-notes/photutils-controlled-execution06.md)
retains all 35 units and explicitly supplies fixed datetime, rendering epoch
and SVG salt inputs. Fresh reference/reference and reference/candidate runs
pass strict comparison of the declared captured subset, including raw date
strings and render artifacts. This does not change the natural experiment's
failure or establish omitted object/registry/figure state. It records empty
native dispatch and no performance samples, so the project speed vote stays
unqualified.

The later [private Gaussian Photutils replay](workflow-notes/photutils-gaussian09.md)
executes all 35 units in fresh A1/A2/Rust workers and passes its declared strict
captured subset and four raw render comparisons, with 200 actual native accepts.
The [complete prepared-recipe timing](workflow-notes/photutils-whole09.md) and
[four-shape, two-boundary scaling matrix](workflow-notes/gaussian-scaling09.md)
retain every planned result. All their predeclared A/A screens fail, so no speed
gain is demonstrated. The generated large grids are synthetic and add no project
votes. Private or excluded state remains unproved. The studies leave
the Photutils vote unchanged.

The [public Gaussian scope](gaussians.md) now batches both source catalogs in
the [controlled aperture guide](benchmarks/development266/README.md).
It executes all 35 selected blocks. The 28 observations include the four
rendered files, numerical results, the transcript and selected state.
All compared bytes match. The stock timing ratio was 0.909, outside the
permitted 5% drift, so the measured 1.16× ratio is inconclusive. Fixed
timestamps and deterministic rendering leave the natural replay and full
object-state questions open. Larger SDSS map renders measure one component
and contribute no project votes.

The [earlier aperture replay](benchmarks/development296/README.md) includes
display percentiles on the same 35 blocks. The hosted comparison
measured 1.131× over stock (95% interval 1.122–1.136×) with a stable
stock control. Relative to Gaussian rendering alone the ratio was
1.005× (0.997–1.007×). Both configurations include plotting and table
output. The local repeat and Palomar detector previews add no votes.

The [full image rendering replay](benchmarks/development354/README.md)
now supplies the Photutils vote. All 35 blocks took 439.52 ms with stock
and 390.18 ms with the added normalizer and palette. The 24 paired rounds
measured 1.123× [1.118, 1.127] over stock. The incremental ratio against
Gaussian and interval acceleration was 1.005× [1.001, 1.007], below
the 5% threshold. All 28 observations agreed within the run. A separate
[stock CPU comparison](benchmarks/development354/PROOF.md#why-the-stock-image-changed)
reproduced both image hashes across the earlier and newer studies.
The Palomar color planes are supporting measurements with no extra vote.

The [M17 reference preparation](workflow-notes/reproject-m17-preparation09.md)
now retains the selected 29-unit source, a separate locked 44-distribution
`uv` environment identity and a bounded metadata-extraction proposal. Thirteen
transport/parser tests pass and rejected drafts remain available. The source
snapshot authorizes no acquisition: metadata queries, FITS processing, full
recipe parity and performance remain separate gates.
The [first supervised attempt](workflow-notes/reproject-m17-metadata09.md)
subsequently imported the scientific dependencies and reached the first
`SkyCoord.from_name` call, then failed because its adapter incorrectly refused
Astropy's default `cache=True`. It records zero transport requests and no FITS
acquisition, with clean restoration. This is a retained adapter defect, not a
service failure or a completed M17 workflow.
The separately reviewed [cache correction](workflow-notes/reproject-m17-cache09.md)
then accepted the default and made one resolver request. It retained an HTTP 302
and its 362-byte body, then stopped under its frozen no-redirect rule. No
coordinates, SIA query or FITS result followed. The redirect is a policy refusal,
not evidence that the service is unavailable; a bounded redirect revision is
separate work.

The later [M17 selection gate](workflow-notes/reproject-m17-selection10.md)
retains the actual resolver result and IRSA response. The original offline parser
and both authored selectors yield the same eight ordered string URLs. The
[image acquisition](workflow-notes/reproject-m17-gzip10.md) then retains
all eight complete compressed responses with validated gzip CRC/EOF and FITS
headers. These are SIN projections. Input acquisition and header checks do not
establish decoded-array parity, complete mosaic execution or workflow speed.
The subsequent [complete M17 reference](workflow-notes/reproject-m17-reference10.md)
accounts for all 29 selected source units: 26 execute and three retain their
authored skips. Both plot blocks and background matching complete, with 27
partial state captures, three render files and no expected-text mismatches.
The fixed offline input adaptations and omitted state remain explicit.
The [controlled candidate comparison](workflow-notes/reproject-m17-controlled10.md)
later executes all 29 selected units with fixed RNG and render inputs. The
private Rust path accepts 96 coordinate transforms. Three image arrays differ
in bytes, with maximum absolute difference 0.0001220703125 against the fixed
0.001 engineering tolerance; footprints, masks and raw renders agree exactly.
This is empirical validation of the specified observations, with strict image
equality false and full-state parity unresolved. It awards no workflow speed vote.
The later [complete timing matrix](workflow-notes/reproject-m17-whole-timing10.md)
finishes all 24 calls with the declared output checks. Its independent audit
hashes all physical arrays and reproduces the fixed statistics. The entire
Astropy-control interval exceeds the allowed stability band, leaving the result
inconclusive and the project vote unchanged.

The [public grid reuse replay](benchmarks/development269/README.md)
uses the same eight tiles and upstream source selection. It stores 32
original WCSLIB answers and reuses 64 in each scoped full run.
All 24 eight-tile workers agreed on the six array digests and three
encoded plots. The [recorded outputs](benchmarks/development269/measurements.json)
cover a subset of state. The [timings](benchmarks/development269/REPORT.md)
remain below 100×. The smaller cuts carry no project weight.

The [complete mapping replay](benchmarks/development285/README.md)
repeats the same guide and compares both public scopes with two independent
stock processes. The new scope saved eight roundtrip results and reused
them sixteen times per full execution. All 36 full-guide records matched
the historical stock observations. The eight paired rounds gave 1.711×
over stock (95% interval 1.695–1.749) and 1.240× over low-level reuse.
The control passed. First calls, repeated coordinate conversions and the
smaller mosaics remain diagnostics. This leaves the Reproject vote at zero.

The [repeat after correcting frame handling](benchmarks/development285/GUARD.md)
again matched the original M17 measurements of science outputs and
rendered files. On another CPU the complete guide was 1.737× faster
than stock (1.713–1.747). A repeated grid transformation passed 100×
in isolation. The first and second transformations together reached
1.899×. Neither component measurement changes the workflow vote.

The [first-pass study](benchmarks/development286/README.md) also
accelerates new grids. All 36 full-guide workers reproduced the
historical six arrays and three plots. The guide measured 1.791×
against stock (1.781–1.795). Its 1.039× ratio against the previous
implementation fell short of the 5% improvement threshold. The
eight-detector uncached comparison reached 1.212× against stock.
The isolated repeat reached 106.910× on the largest grid. The
medium repeat regressed against the previous build. All controls
passed and Reproject still contributes zero qualifying workflows.

The [parallel projection study](benchmarks/development290/README.md)
gave every configuration access to the same four logical CPUs per
job. For the eight-tile guide the paired speedup was 2.186× over
stock (95% interval 2.171–2.195) and 1.236× over the same build with
one worker. All 36 visits reproduced the earlier observations.
Parallel projection needed 8.77 CPU seconds versus 7.40 for serial.
The repeated mapping reached 103.403× but the complete workflow
remains below the project threshold.

The [FITS sampling replay](benchmarks/development291/README.md)
retains the same coordinate optimizations and adds 24 Rust image
interpolations per guide. All 36 visits matched the original records.
The complete guide measured 2.105× over stock (2.085–2.121) and
1.081× over mapping alone (1.077–1.089) in eight paired rounds.
Peak RSS through the guide was 793 MiB with either accelerated
configuration and 699 MiB with stock. This is the same Reproject
entry and still contributes zero qualifying projects.

The [header preparation replay](benchmarks/development304/REPORT.md)
adds 80 Rust WCS constructions in the same eight-tile guide. All 52
visits matched the archived products. Median elapsed time fell from
13.09 seconds in stock Astropy to 5.26 seconds with header preparation,
projection and interpolation enabled. The paired ratio was 2.476× (2.467–2.491). Against
projection and sampling alone, the ratio was 1.040× (1.036–1.047),
below the prespecified 1.05× threshold. This leaves Reproject below
100×. The Kepler and TESS header cases and footprint export add no votes.

The [one-CPU replay](benchmarks/development311/README.md) samples the same
eight images directly from retained coordinates on 16 repeated grids.
The complete guide ran 1.876× as fast as stock (1.870–1.894), with peak
RSS of 766 MiB versus 631 MiB for stock. Relative to the previous build
on the same CPU, the last pass improved by 1.157× (1.139–1.190). The
complete run changed by 1.012× (1.008–1.017), below the 5% threshold.
All 36 processes matched the recorded products. The earlier parallel
measurements used different machines and worker settings. Only the full
guide has project weight, and Reproject still falls short of 100×.

The [small-field return check](benchmarks/development352/REPORT.md)
keeps the same guide and one-CPU setting. The 36 processes on the
eight-image job matched the recorded products. Full elapsed time was
13.12 s for stock, 6.92 s for the previous settings and 5.87 s with the
new check. The paired ratios were 2.230× over stock (2.222–2.240) and
1.178× over the previous settings (1.170–1.179). The 15.151× result for
the final coadd includes coordinate reuse and carries no separate vote.
Peak RSS was 631 MiB for stock and 770 MiB for either accelerated arm.
The two smaller jobs and the full-grid parity checks add no votes.

The [M17 rendering study](benchmarks/development356/REPORT.md)
keeps that same guide and updates the Reproject row. All 36 guide
processes matched the archived scientific record, including file
bytes. The full guide ran in 13.747 s with stock, 5.761 s with WCS
acceleration and 5.441 s after adding image rendering. On this runner
the paired ratios were 2.530× over stock (2.489–2.539) and 1.058×
over the previous settings (1.047–1.083). Peak RSS was 630, 765 and
705 MiB respectively. The two smaller reductions without plots and
the separate color benchmarks contribute no votes. Only lenstronomy
has cleared the threshold among the ten equally weighted projects.

The [first Specutils reference execution](workflow-notes/specutils-exploratory07.md)
now retains all 24 selected source units, the original cached SDSS input,
actual Spectrum/model/fitter/Quantity results and two explicitly exploratory
renders. Rastropy was not imported. Configuration isolation and complete state
observation remain unresolved; candidate parity and performance have not run.
The living execution ledger records reference execution without awarding a vote.

The later [complete Specutils diagnostic](workflow-notes/specutils-whole-profile10.md)
passes raw profiler accounting and captured output checks after disabling a
verified extension-event failure mode. The invalid first profile remains
rejected. The retained work-context breakdown includes native work and supplies
no removable-work estimate, speedup or additional workflow vote.

The [current Specutils study](benchmarks/development316/README.md)
runs the 24 selected statements with the same SDSS spectrum. The 32
paired rounds passed the stock repeat check and measured 1.162× with
a 95% interval of 1.151–1.171×. Adding polynomial evaluation to the
nonlinear Jacobian optimization had no clear effect on this guide.
The solar linear fits remain separate. The selection and vote are unchanged.

The [earlier Specutils study](benchmarks/development268/README.md)
runs all 24 selected statements using the cached SDSS observation,
two PNG renders and the original equivalent-width expression. The
21-round comparison measured 1.19× against stock Astropy. A vectorized
NumPy control took about as long as the Rust candidate. The solar
atlas fits and individual Jacobians measure related operations without
adding projects. No Specutils result qualifies for a 100× project vote.

The [catalog-join](workflow-notes/catalog-joins.md) and
[differently named-key](workflow-notes/alias-joins.md) records retain their
345/463-case prototype results and source identities. The current 0.7 tree
integrates those unique-key extensions, callback/info guards and alias-preparation
lifetime handling, and adds version-gated linear duplicate matching plus fresh
Table-cache regressions. It admits up to eight primitive integer/boolean keys,
with complete-key and reference-version restrictions in the [table contract](table.md).
Many-to-many duplicates still use reference matching. The
[0.7 validation record](workflow-notes/0.7.0.md) supplies source/wheel checks.
The completed timing matrix has 22 zero-tolerance benchmark-input parity passes,
26 skips and no qualifying 100× measurement; eight measured rows fail the A/A
screen. These case/size rows add no scored dependent-project vote. Measured
0.6 artifacts remain immutable.

Five of those prepared synthetic join cases now pass
[medium correctness admission](workflow-notes/alias-joins-medium.md), with
100,000 rows per input and 150,000 exact output rows each. Explicit dispatch and
original-matcher checks distinguish Rust candidate matching from reference and
NumPy-control matching. This is expanded input evidence, not a timing result or
a new workflow vote.


## Kepler-69 timing update

The [latest comparison](benchmarks/development283/README.md) measured
1.76× on the full notebook and 5.96× on the two search cells. The
observations matched across all 36 processes. The independent
[four-field survey](benchmarks/development283/HOLDOUT.md) reached
100× on three sizes of a short-window search. The survey and nested
cell measurements add no votes. Lightkurve remains below the target.
The [reference comparison](benchmarks/development283/PARITY.md) shows
how input rounding affected trial times and selected periods.

The [four-way replay](benchmarks/development278/README.md) ran all 17
code cells in 36 fresh processes. Both Rust builds matched both Astropy
controls on the recorded scientific and rendered outputs. The paired
median gain was 1.83× on the whole notebook and 5.71× on the two search
cells. All timing controls passed. A different checkout path accounted
for the changed digest relative to the earlier study. This is the same
Lightkurve workflow and it remains below the 100× threshold.

The [earlier Lightkurve replay](benchmarks/development272/README.md)
checks all 17 code cells and nine plots in 18 fresh processes. Every
recorded scientific comparison matched. The median process took
97.94 s with Astropy and 62.36 s with Rastropy. The two Astropy runs
failed the control stability check, so the speed comparison remains
inconclusive. The 32 ZTF searches in that study test sparse sampling
and receive no additional weight.

The [previous Lightkurve timing study](benchmarks/development215/REPORT.md)
compares all 17 cells against two fresh Astropy controls in five measured
rounds after a warmup. All recorded observations matched. The control
interval extended beyond ±5%, and the observed fresh-process ratio was
1.57×. The numerical grid timings are separate diagnostics. This adds
no qualifying project vote and leaves the ten-project denominator unchanged.

## Quality masks in survey photometry

The [matched-reader study](benchmarks/development274/README.md) ran
the same three scatter callbacks on masked ZTF DR24 magnitudes. On
2,483,883 visits, the scoped Astropy program with an unchanged projected
PyArrow read cleared 100× at the lower confidence bound. Using a
different reader as well cleared the same threshold. The medium and
large controls failed. These are configurations of one composed task
on overlapping samples. They add no project votes.

The [DR24 variability study](benchmarks/development273/README.md)
combines public survey flags with grouped scatter estimates. It tests a
composed analysis on three overlapping prefixes from one ZTF sky pixel.
A separate full-tile FITS check examines storage and representation.
These cases add empirical coverage of masked columns. They do not
represent additional independent projects. All three timing controls
missed the predeclared bounds. Zero of the ten projects currently has
a qualified 100× gain.
