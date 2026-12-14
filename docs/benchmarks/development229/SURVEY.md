# Which Astropy calls recur in public science software?

**Quantity and WCS lead by project count.** Each occurs in eight
of ten selected source distributions. They have 498 and 49 direct
calls respectively. Unit, Table and FITS opening each occur in seven.
This makes unit operations, image geometry, table construction and
FITS ingestion useful priorities for end-to-end profiling.

The [project selection](../../workflow-mix.md) uses independent examples,
papers and dependency code. The [Astropy project paper](https://arxiv.org/abs/2206.14220)
describes the ecosystem. The [AAS survey announcement](https://aas.org/posts/news/2025/03/first-astropy-user-survey-now-open)
reports the launch of a user survey. Neither source supplies the
task frequencies needed to assign population weights here. Each project
has one vote in the engineering profile. A project's measured runtime
still depends on data, call shape, repetitions, other dependencies and I/O.

## Method and limits

[packages.py](packages.py) reads the [ten versioned PyPI source archives](releases.json)
and checks their sizes and SHA-256 hashes. No code from those archives
is executed. It parses regular Python modules beneath the corresponding
package root, including optional src layouts. It excludes named test,
example, documentation, benchmark and vendor directories and test files.
Nested packages of other names, compiled code, scripts and notebooks can
escape this selection. This extends the [49-file study](../development218/DIRECT.md)
with the same [static call recognizer](../development218/direct_calls.py).
The two studies overlap and their counts cannot be added together.

A name needs an unambiguous top-level import bound before its use. A
star import rejects a file. Rebinding anywhere, including local scopes,
can eliminate genuine calls. This excludes most method calls through
instances and dynamic dispatch. Conditional and dead code may contribute.
Decorators and exception constructors count. Count each textual site once.
Rank by number of packages, then by site count, then spelling. The
[full data](raw/calls.json) includes source file digests and the import
and call locations for every hit.

Of **2,848 sites and 260 names**, 85 names recur across projects and
account for 2,244 sites (78.8%). This fraction describes spelling in the
selected packages. It does not measure supported inputs, native dispatch,
speed or astronomer market share.

## Compatibility observations

The [resolution probe](survey.py) starts at each top-level namespace
and walks attributes, importing submodules if necessary. In the main
environment [three WCSAxes names](raw/surface.json) require Matplotlib.
With the [extra dependencies](extra.sh), all 260 names resolve to
callables. Among the 85 recurrent names, 71 share the reference object
or bound function and owner, and 14 give a distinct object. Descriptors
can produce distinct objects on each access. Identity alone says nothing
about acceleration or call behavior. This probe does not establish direct
deep imports or compare every possible argument.

We exercised all 14 distinct recurrent names in automatic and reference
modes. Seven have cases among the [24 earlier targets](../development218/test_direct_calls.py)
and seven have [additional cases](test_consumers.py) for table reads,
QTable, pandas conversion, UTC clock construction with a fixed time,
image reduction and joins. The [earlier tests](raw/direct.xml) and
[additional tests](raw/extra02.xml) passed. These compare selected
values, mutations, warnings and failures. A matching observation does
not imply identical class identity, cache contents or complete coverage.

## Package coverage

| Source release | Python modules | Direct calls | Different names |
| --- | ---: | ---: | ---: |
| [astroplan 0.10.1](https://pypi.org/project/astroplan/0.10.1/) | 16 | 101 | 19 |
| [ccdproc 2.5.1](https://pypi.org/project/ccdproc/2.5.1/) | 10 | 45 | 21 |
| [gammapy 2.2](https://pypi.org/project/gammapy/2.2/) | 231 | 1041 | 64 |
| [lenstronomy 1.14.1](https://pypi.org/project/lenstronomy/1.14.1/) | 318 | 13 | 4 |
| [lightkurve 2.6.0](https://pypi.org/project/lightkurve/2.6.0/) | 48 | 257 | 53 |
| [photutils 3.1.1](https://pypi.org/project/photutils/3.1.1/) | 121 | 174 | 56 |
| [reproject 0.21.0](https://pypi.org/project/reproject/0.21.0/) | 50 | 63 | 22 |
| [spectral-cube 0.7.0](https://pypi.org/project/spectral-cube/0.7.0/) | 23 | 262 | 34 |
| [specutils 2.5.0](https://pypi.org/project/specutils/2.5.0/) | 65 | 294 | 58 |
| [sunpy 8.0.1](https://pypi.org/project/sunpy/8.0.1/) | 178 | 598 | 100 |

## Names used by at least two projects

| Astropy spelling | Projects | Sites | Resolution |
| --- | ---: | ---: | --- |
| `units.Quantity` | 8 | 498 | shared |
| `wcs.WCS` | 8 | 49 | distinct |
| `units.Unit` | 7 | 233 | shared |
| `table.Table` | 7 | 89 | distinct |
| `io.fits.open` | 7 | 54 | shared |
| `units.UnitsError` | 6 | 42 | shared |
| `io.fits.PrimaryHDU` | 6 | 29 | shared |
| `coordinates.SkyCoord` | 5 | 119 | distinct |
| `coordinates.Angle` | 5 | 92 | shared |
| `io.fits.HDUList` | 5 | 26 | shared |
| `time.Time` | 4 | 130 | distinct |
| `table.Table.read` | 4 | 85 | distinct |
| `utils.decorators.deprecated` | 4 | 27 | shared |
| `table.QTable` | 4 | 23 | distinct |
| `table.vstack` | 4 | 19 | shared |
| `units.def_unit` | 4 | 16 | shared |
| `wcs.utils.proj_plane_pixel_area` | 4 | 8 | shared |
| `io.fits.ImageHDU` | 4 | 7 | shared |
| `coordinates.ICRS` | 4 | 6 | shared |
| `utils.data.download_file` | 4 | 5 | shared |
| `utils.minversion` | 4 | 4 | shared |
| `io.fits.Column` | 3 | 50 | shared |
| `units.spectral` | 3 | 46 | shared |
| `time.TimeDelta` | 3 | 23 | shared |
| `io.fits.BinTableHDU` | 3 | 16 | shared |
| `io.registry.register_reader` | 3 | 14 | shared |
| `io.fits.Header` | 3 | 11 | shared |
| `utils.decorators.deprecated_renamed_argument` | 3 | 11 | shared |
| `io.registry.register_identifier` | 3 | 10 | shared |
| `coordinates.AltAz` | 3 | 9 | shared |
| `io.fits.BinTableHDU.from_columns` | 3 | 8 | shared |
| `nddata.block_reduce` | 3 | 8 | distinct |
| `wcs.utils.pixel_to_pixel` | 3 | 8 | shared |
| `io.fits.getdata` | 3 | 7 | shared |
| `table.QTable.read` | 3 | 7 | distinct |
| `io.fits.getheader` | 3 | 6 | shared |
| `units.add_enabled_units` | 3 | 6 | shared |
| `convolution.Box1DKernel` | 3 | 5 | shared |
| `wcs.utils.celestial_frame_to_wcs` | 3 | 5 | shared |
| `wcs.utils.wcs_to_celestial_frame` | 3 | 4 | shared |
| `convolution.Gaussian1DKernel` | 3 | 3 | shared |
| `table.Column` | 2 | 87 | shared |
| `modeling.Parameter` | 2 | 68 | shared |
| `nddata.StdDevUncertainty` | 2 | 25 | shared |
| `units.quantity_input` | 2 | 24 | shared |
| `log.warning` | 2 | 21 | shared |
| `coordinates.matrix_utilities.rotation_matrix` | 2 | 17 | shared |
| `coordinates.EarthLocation` | 2 | 16 | shared |
| `coordinates.matrix_utilities.matrix_transpose` | 2 | 15 | shared |
| `modeling.fitting.TRFLSQFitter` | 2 | 12 | shared |
| `coordinates.Longitude` | 2 | 11 | shared |
| `visualization.ImageNormalize` | 2 | 11 | shared |
| `coordinates.frame_transform_graph.transform` | 2 | 10 | shared |
| `convolution.convolve` | 2 | 8 | distinct |
| `io.registry.UnifiedReadWriteMethod` | 2 | 6 | shared |
| `table.MaskedColumn` | 2 | 6 | shared |
| `units.deg.to_string` | 2 | 6 | shared |
| `coordinates.SpectralCoord` | 2 | 5 | shared |
| `io.registry.register_writer` | 2 | 5 | shared |
| `coordinates.SkyOffsetFrame` | 2 | 4 | shared |
| `io.ascii.read` | 2 | 4 | shared |
| `io.fits.Card` | 2 | 4 | shared |
| `units.UnitConversionError` | 2 | 4 | shared |
| `coordinates.EarthLocation.from_geodetic` | 2 | 3 | shared |
| `coordinates.Galactic` | 2 | 3 | shared |
| `coordinates.frame_transform_graph.lookup_name` | 2 | 3 | shared |
| `log.info` | 2 | 3 | shared |
| `modeling.models.Gaussian1D` | 2 | 3 | shared |
| `modeling.models.Identity` | 2 | 3 | shared |
| `table.Table.from_pandas` | 2 | 3 | distinct |
| `time.Time.now` | 2 | 3 | distinct |
| `units.Quantity.__new__` | 2 | 3 | shared |
| `units.equivalencies.spectral` | 2 | 3 | shared |
| `utils.data.get_pkg_data_filename` | 2 | 3 | shared |
| `utils.deprecated` | 2 | 3 | shared |
| `wcs.utils.proj_plane_pixel_scales` | 2 | 3 | shared |
| `io.fits.connect.is_fits` | 2 | 2 | shared |
| `nddata.Cutout2D` | 2 | 2 | shared |
| `nddata.block_replicate` | 2 | 2 | distinct |
| `stats.mad_std` | 2 | 2 | distinct |
| `table.hstack` | 2 | 2 | shared |
| `table.join` | 2 | 2 | distinct |
| `utils.introspection.minversion` | 2 | 2 | shared |
| `visualization.LinearStretch` | 2 | 2 | shared |
| `visualization.PercentileInterval` | 2 | 2 | shared |
