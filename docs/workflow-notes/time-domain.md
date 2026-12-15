# Downstream science-workflow evidence: four named projects

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

Retrieved **2026-12-06** using the GitHub plugin's repository/commit/tree/file
read tools and primary official docs/publisher/archive pages. Local processing
used standard-library code on CPU 0. No observations or compiled package were
downloaded, no dependency was installed, and no numerical code or replay ran.
Frozen project files were not edited.

projects.json (archive file `projects.json`) is the compact four-project handoff, including
actual imports, hook reachability, recipe/data sizes, papers, source pins,
existing algorithm controls, admission gaps and literal project/API incidence.
sources.json (archive file `sources.json`) indexes **82 retained source/license files**
(1,272,056 bytes); every retained UTF-8 byte stream reconstructs the GitHub
blob SHA1, and has a separate SHA256. web-evidence.json (archive file `web-evidence.json`)
records precise primary URLs and qualified findings; checksums (archive file `checksums.json`)
cover the local artifact.

This supports **four editorially selected workflow candidates, zero admitted,
executed or passing workflows**. It is evidence of downstream scientific roles,
not a population sample or evidence for an 80–90% user/workflow fraction. Equal
project weights may be declared as an operational proxy; dependency incidence,
publication counts, citation requests and repository attention do not supply
population-frequency weights or runtime shares.

## Stable source candidates and modern-version gaps

| Project / field | Selected source candidate | Dependency evidence / qualification |
|---|---|---|
| Lightkurve / time-domain exoplanets | [v2.6.0, `3d79898eff31b261189bd936d4fad8d2f2e4610a`](https://github.com/lightkurve/lightkurve/tree/3d79898eff31b261189bd936d4fad8d2f2e4610a) | `pyproject.toml:31` requires Astropy >=5.0; range admits 7.2.4. |
| Astroplan / observing | [v0.10.1, `17d4909e8e37377b2f1e46153a204230b96367b7`](https://github.com/astropy/astroplan/tree/17d4909e8e37377b2f1e46153a204230b96367b7) | `setup.cfg:21` requires Astropy >=4. Official stable docs/tag identify 0.10.1 even though the GitHub Releases collection stops at 0.10. |
| Gammapy / high-energy | [v2.2, `238150f754406a0520136f44637078d9aef6c405`](https://github.com/gammapy/gammapy/tree/238150f754406a0520136f44637078d9aef6c405) | `pyproject.toml:26` requires Astropy >=6.1.5,<8.1; range admits 7.2.4. |
| lenstronomy / cosmology | [v1.14.1, `89ac03e0a0afeb4989abd663704b0524c170a30f`](https://github.com/lenstronomy/lenstronomy/tree/89ac03e0a0afeb4989abd663704b0524c170a30f) | Latest screened stable core candidate using 7.2.4-compatible public distance method; full notebook blocked on transitive hierArc version. |

These are source-level compatibility candidates, not successful environment
resolutions. Main-branch snapshots, newer incompatible releases and their
source bytes remain in the artifact. No incompatible recipe is counted as a
pass or silently removed from the proposed denominator.

For lenstronomy, all newer stable releases were screened: 1.14.2 and 1.14.3
call `cosmo.angular_diameter_distance(z1,z2)`, while pinned Astropy 7.2.4 defines
that method with one redshift. Version 1.14.1 instead calls the supported
`angular_diameter_distance_z1z2`. Newer setup metadata also requires SciPy
<1.18.0, conflicting with the project's 1.18.1 lock; current requirements.txt
merely excludes 1.18.0. Both discrepancies are retained, with exact tagged
commits, in screening evidence (archive file `lenstronomy-tag-candidates.json`) and its
additional candidates (archive file `lenstronomy-tag-candidates-additional.json`). Version
1.14.0 and 1.13.6 were checked as older context, not chosen over 1.14.1.

## 1. Lightkurve: Kepler-69 transit search

The [official tutorial](https://lightkurve.github.io/lightkurve/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.html)
and its [pinned notebook](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
search all Kepler long-cadence products for Kepler-69, download/stitch them,
flatten with a 901-point Savitzky–Golay window and remove outliers. The notebook
then searches 10,000 periods from 1–20 days, folds/models/masks the first transit,
and searches another 10,000 periods from 1–300 days for the second planet.
All 17 code cells are retained, including plotting/magic/citation side effects.

Actual dependency hooks are in `src/lightkurve/lightcurve.py` (`TimeSeries`,
Time, FITS/Table/vstack and a lazy deep `astropy.stats.sigma_clipping.sigma_clip`
import), and `src/lightkurve/periodogram.py` (`BoxLeastSquares`, LombScargle,
Time, units and convolution). BLS construction reaches `bls.power`. The
notebook itself imports Lightkurve, not Astropy: changing only tutorial Astropy
imports would not redirect these bound dependency imports. A dependency adapter
or recorded source rewrite, including the deep sigma-clip import, must be
explicitly tested before any native-coverage claim.

Astropy 7.2.4 already supplies the Cython-fast BLS implementation; that pinned
source is retained. Lightkurve already calls SciPy filtering. Its LombScargle
fast/nifty-ls options are useful independent controls for a separately named
LombScargle recipe, not replacements for this BLS experiment.

The source fixes search-grid sizes, not current MAST product count, cadence
rows or file bytes. Those remain unknown until a complete offline query/product
snapshot and FITS hashes/quality/time metadata are acquired. This is observed
photometry, but none was downloaded here. The notebook links the
[Kepler-69 discovery paper](https://www.ipac.caltech.edu/publication/2013ApJ...768..101B)
(Barclay et al. 2013, DOI 10.1088/0004-637X/768/2/101); that predates Lightkurve
and is a science-target association, not a claim that it used Lightkurve.
Lightkurve's [official software citation](https://lightkurve.github.io/lightkurve/about/citing.html)
is ASCL 1812.013, not presented here as a peer-reviewed software article.

## 2. Astroplan: an APO observing schedule

The [official scheduling tutorial](https://astroplan.readthedocs.io/en/stable/tutorials/scheduling.html)
([pinned source](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst))
resolves APO, Deneb and M13; defines a UTC July 2016 night; creates six
observing blocks from two targets and B/G/R filters; applies airmass, night and
half-night constraints; includes slew/filter transitions; and runs sequential
and priority schedulers with schedule-table/plot outputs. Each target/filter
block requests 16 exposures, with 60/100-second exposure durations and
20-second readout. This is a planned scenario, not observed visit data.

`astroplan/observer.py` binds Astropy Time, SkyCoord, EarthLocation, AltAz and
solar-system coordinate functions. The tutorial's direct Time/units imports
are only part of that call graph. Internal observer construction and
transformations remain bound to Astropy unless explicitly adapted; passing one
local Time object does not prove acceleration of AltAz, solar/lunar positions
or scheduling. Those transforms already use compiled ERFA/NumPy.

Admission needs exact site/name-resolution responses or a recorded offline
coordinate adaptation, pinned IERS/leap resources, scheduler defaults/grid and
versions, and state/output comparisons for block mutation, ordering, start/end
and duration. The full RST also contains custom-scheduler and repeated plotting
setup; it needs a complete execution manifest rather than silent snippet
selection. The project's speed tutorial reduces rise/set grid resolution at a
precision cost: preserve that as a separate algorithm/accuracy control, not
behavioral parity. Scientific/software context is the
[Morris et al. 2018 paper](https://arxiv.org/abs/1712.09631v2),
DOI 10.3847/1538-3881/aaa47e.

## 3. Gammapy: a complete H.E.S.S. Crab spectrum

The [official spectral-analysis tutorial](https://docs.gammapy.org/2.0/tutorials/analysis-1d/spectral_analysis.html)
has a [separately pinned 2.2 source](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py).
It loads observations 23523, 23526, 23559 and 23592, defines a Crab ON region
and 150×150 TAN exclusion mask, extracts counts/exposure/energy dispersion,
constructs reflected OFF backgrounds and safe masks, writes FITS/YAML datasets,
performs joint fitting/flux-point estimation, and stacks/refits the observations.
Later flux-statistic/resampling sections remain retained. Reconstructed energy
bounds are 0.1–40 TeV at 10 bins/decade; true-energy bounds 0.05–100 TeV at
20 bins/decade. Actual event rows have not been decoded.

Direct imports are Astropy units, Angle and SkyCoord. Dependency sources bind
FITS/Table in `gammapy/data/data_store.py`, Time/Table/coordinates in
`data/event_list.py`, WCS/nddata/coordinates in `maps/wcs/geom.py`, and Table in
`modeling/fit.py`. WcsGeom's internal WCS binding cannot be redirected merely by
rewriting the tutorial's direct imports. Gammapy already builds Cython fit
statistics and calls iminuit/Minuit; NumPy, WCSLIB/FITS, ERFA and SciPy are
existing baseline components, not prospective Rust speedups.

Data-tree evidence (archive file `gammapy-data-tree-evidence.json`) pins
`gammapy/gammapy-data` at `ee0df6ec99ae854b4f6ced884574782103e0d7b5`.
The four selected FITS files plus two index files total **2,105,557 compressed
bytes in Git tree metadata**. These binary files were not downloaded or
full-SHA256 checked; only source/README metadata were retained. The data root
contains updated background models, so do not equate it byte-for-byte with the
original release tarball.

Data admission has a visible terms discrepancy: the retained folder README.md
states a general CC BY 4.0 license, while the original README.txt restricts new
astrophysical claims and requires full terms retention. The
[primary release page](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/) describes
test data for science-tool development; [Zenodo](https://zenodo.org/records/1421099)
directs users to the original terms. Do not silently replace one notice with
another or infer permission for new astrophysical results. Pin/retain the
terms and resolve intended reuse before redistribution. The
[Gammapy paper](https://doi.org/10.1051/0004-6361/202346488)
(Donath et al. 2023, A&A 678, A157) documents the analysis ecosystem; it describes
1.0 and supplies no population or current-code performance weight.

## 4. lenstronomy: cosmographic posterior sampling

The official tutorial repository provides a
[pinned cosmology-sampling notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb).
It seeds NumPy with 41, defines FlatLambdaCDM(H0=70, Om0=0.3), generates two
distance posterior arrays of 10,000 samples for each of three lens redshift
pairs, builds Gaussian-KDE likelihoods and invokes hierArc sampling with
100 walkers, 100 run steps and 100 burn steps. There are five code cells,
including an empty trailing cell. The six posterior arrays are synthetic, not
observed lenses or an enlarged observational catalog.

`LensCosmo(..., cosmo=...)` explicitly injects a cosmology into Background, so
rewriting the notebook constructor can reach the mock-distance stage. The
varying-cosmology sampler is different: retained hierArc
`Sampling/ParamManager/cosmo_param.py:1,219–220` imports and reconstructs its own
Astropy FlatLambdaCDM. Notebook-only injection does not reach that constructor.
The full sampler needs an explicit compatible dependency pin and constructor
adaptation. Existing CosmoInterp/KDE/emcee algorithms stay in the baseline;
Numba is a package dependency, not proof that this selected path uses JIT code.

The notebook's live install cells are unresolved setup, not runnable admitted
steps. Inspected hierArc main `2e24c6a55fb80d0767d7e7154a39cdb6f4394770`
requires Astropy >=8.0.0 and SciPy <1.14; it cannot be silently installed into
the 7.2.4/Rastropy environment. No GitHub release/tag namespace was found for a
compatible historical hierArc candidate in this check. lenstronomy 1.14.1 is
therefore a compatible **core-source candidate**, not a complete working
workflow pin. Stochastic state, likelihood/KDE comparisons, warnings, optimizer
behavior, resource ceilings and posterior tolerances remain admission work.
Relevant primary publications are
[Birrer & Amara 2018](https://arxiv.org/abs/1803.09746) and
[Birrer et al. 2021, JOSS](https://joss.theoj.org/papers/10.21105/joss.03283).

## What to prioritize and what the evidence cannot establish

An engineering admission order is **Astroplan → Lightkurve → Gammapy →
lenstronomy**: small explicit observing inputs/reusable offline-resource work;
then a concrete observed transit recipe; then a compact but richer event/IRF
chain; then a cosmology recipe with current transitive version blockers. This
is a stated judgment about admission effort and gaps, not an astronomer-use
ranking. It can change after data acquisition and profiling.

The machine artifact lists 22 literal API-role labels and the projects in
which each appears. They are deliberately not normalized into a universal API
count: module labels, classes and methods have different granularity. They
cannot be divided by an Astropy API total or multiplied by citations to claim
coverage. Parent-level equal-project weights can define a reproducible
operational benchmark score, with this four-project denominator stated, while
leaving population coverage and accelerated runtime shares unknown.

Before any score: freeze complete source/cell inventories, compatible isolated
locks, input and auxiliary-resource hashes, declared adapters and all warnings,
errors, state transitions, serialization and numerical comparison contracts.
Then report admitted/passed/failed/skipped counts, actual native dispatch and
end-to-end timings separately. Scientific relevance is source-backed here;
behavioral parity and performance remain unmeasured.
