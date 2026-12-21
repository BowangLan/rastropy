# Using Rastropy with Astropy

[Install with uv](../../README.md#install-with-uv) · [Run your script](scripts.md) ·
[Check the supported calls](../api-inventory.md) · [Understand fallback](../profile.md)

The short [comparison with Astropy](../../README.md#astropy-vs-rastropy)
shows the time saved on five searches. Choose a guide for the code,
input sizes and the limits on what each measurement tells you.

## Start with your code

| Question | Guide |
|---|---|
| Which version can I run? | [Use a wheel](../wheels.md) or [build from source](setup.md) |
| Where would a speedup matter? | [Profile an existing script](scripts.md) and [time both versions](scripts.md#time-your-own-script) |
| What does Rust replace? | [Compare common calls and imports](calls.md) and [trace a call to the implementation](calls.md#how-fast-is-each-astropy-call) |
| Did both implementations find the same answer? | [Run the offline demo](../benchmarks/demo_local/README.md) or [read the parity checks](evidence.md) |

## Explore the measured workflows

| Data or task | Comparison |
|---|---|
| ZTF light curves | [Box least squares, eclipse recovery and later observations](eclipses.md) |
| Time series and event data | [Bayesian Blocks, flares and WISE alerts](blocks.md) |
| FITS files | [Headers, image arrays, missing values and storage](fits.md) |
| Catalogs | [Joins, indexing, variability and uncertainty estimates](catalogs.md) |
| Positions and units | [SkyCoord, Earth-fixed coordinates and WCS](coordinates.md) |
| Images and data cubes | [CCD processing, plots, mosaics and radio smoothing](images.md) |
| Solar observations | [SunPy coordinates and projected grids](solar.md) |
| Gamma-ray spectra | [Gammapy fits and region copies](spectra.md) |

## Read the evidence

The [method index](../benchmarks.md#astropy-methods-and-rastropy-scopes)
lists elapsed times and intervals for the overview charts. The
[ten-project comparison](../workflow-timings.md) shows how far the
improvements carry through whole analyses. [How we chose the projects](../workflow-mix.md)
explains the sample. A faster method can make little difference when
other parts of the pipeline dominate.

[Save the searchable comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/compare.html)
and open it locally to filter 514 measurements. For each experiment,
check the clock, which stages are timed, the same-program repeats
and the agreement checks. A dash marks a withheld estimate. The
[benchmark guide](../benchmarks.md) and [earlier studies](evidence.md)
include controls, proof obligations and open questions.
