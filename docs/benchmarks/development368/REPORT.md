# Which Astropy calls appear in public notebooks?

[Chart and interpretation](README.md) · [Collection revisions](revisions.txt) · [Notebook observations](notebooks.jsonl)

Each notebook can count once for each name. **Calls** counts every direct site.
**Plain** is the subset of notebooks needing no IPython filtering or skipped cells.
The final column compares the separate ten-library study. All rows below refer to
static occurrences. No code from the public notebooks was run.

| Collection | Notebooks | Code cells | Plain | Imported Astropy | Direct call | Calls |
|---|---:|---:|---:|---:|---:|---:|
| Learn Astropy | 28 | 734 | 11 | 28 | 28 | 228 |
| HST | 77 | 1,844 | 14 | 69 | 66 | 1,062 |
| JWST | 18 | 879 | 12 | 18 | 17 | 275 |
| DESI | 41 | 1,080 | 22 | 30 | 27 | 142 |
| Lightkurve | 38 | 610 | 1 | 7 | 2 | 4 |
| Radio | 10 | 273 | 0 | 10 | 10 | 47 |
| MAST | 101 | 1,615 | 50 | 66 | 64 | 273 |
| All | 313 | 7,035 | 110 | 228 | 214 | 2,031 |

The parser handled 259 cells after removing standalone IPython lines.
It set aside 86 whole-cell magics and 20 cells with syntax it could not parse.

## Direct call spellings

Select a name to open the first matching notebook in repository and file order.
The `astropy.` prefix is implicit. The collection count ranges from one to seven.

| Call | Notebooks / 313 | Plain / 110 | Collections | Calls | Libraries / 10 |
|---|---:|---:|---:|---:|---:|
| [`io.fits.open`](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb) | 106 | 28 | 6 | 386 | 7 |
| [`table.Table.read`](https://github.com/astropy-learn/tutorial--color-excess/blob/0fd605b103c167f93d6ab9215f9f874a61f8baf2/color-excess.ipynb) | 62 | 26 | 5 | 162 | 4 |
| [`io.fits.getdata`](https://github.com/astropy-learn/tutorial--FITS-header/blob/4ec2f1ba81552ece54097ad93d4f86ee1316f335/FITS-header.ipynb) | 53 | 11 | 4 | 214 | 3 |
| [`table.Table`](https://github.com/astropy-learn/tutorial--FITS-tables/blob/722c8248d4817f80fdf56816cb5735e318af3633/FITS-tables.ipynb) | 45 | 22 | 5 | 81 | 7 |
| [`io.fits.getheader`](https://github.com/astropy-learn/tutorial--FITS-header/blob/4ec2f1ba81552ece54097ad93d4f86ee1316f335/FITS-header.ipynb) | 42 | 15 | 4 | 134 | 3 |
| [`coordinates.SkyCoord`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/1_Coordinates-Intro.ipynb) | 36 | 14 | 5 | 77 | 5 |
| [`io.fits.getval`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_grism_extraction_fullframe/slitlessutils_ACSWFC_fullframe_extraction.ipynb) | 35 | 12 | 2 | 257 | 0 |
| [`wcs.WCS`](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb) | 29 | 9 | 5 | 68 | 8 |
| [`io.fits.info`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/ViewData/ViewData.ipynb) | 25 | 3 | 2 | 33 | 0 |
| [`utils.data.download_file`](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb) | 16 | 2 | 2 | 22 | 4 |
| [`visualization.ZScaleInterval`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_grism_extraction_fullframe/slitlessutils_ACSWFC_fullframe_extraction.ipynb) | 16 | 4 | 2 | 19 | 0 |
| [`visualization.ImageNormalize`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_grism_extraction_fullframe/slitlessutils_ACSWFC_fullframe_extraction.ipynb) | 15 | 9 | 2 | 38 | 2 |
| [`io.fits.setval`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_cte_forward_model/acs_cte_forward_model_example.ipynb) | 13 | 1 | 1 | 44 | 0 |
| [`convolution.Gaussian1DKernel`](https://github.com/astropy-learn/tutorial--spectral-cube-reprojection/blob/24cba800c749d717c117e72fecfd5de2ddb99bee/SpectralCubeReprojectExample.ipynb) | 12 | 5 | 3 | 33 | 3 |
| [`convolution.convolve`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/LSF/LSF.ipynb) | 12 | 5 | 2 | 36 | 2 |
| [`visualization.LogStretch`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_grism_extraction_fullframe/slitlessutils_ACSWFC_fullframe_extraction.ipynb) | 12 | 7 | 2 | 30 | 1 |
| [`io.ascii.read`](https://github.com/astropy-learn/tutorial--plot-catalog/blob/67e6ad3bb8a1a5ace2f201aeb500825aa834ca43/plot-catalog.ipynb) | 11 | 3 | 3 | 36 | 2 |
| [`time.Time`](https://github.com/astropy-learn/tutorial--UVES/blob/1691fa824190da1d2da247455f2c69ed5b9a65f3/UVES.ipynb) | 10 | 4 | 5 | 19 | 4 |
| [`visualization.simple_norm`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_exception_report/exception_report_checks.ipynb) | 10 | 7 | 4 | 15 | 0 |
| [`coordinates.SkyCoord.from_name`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/1_Coordinates-Intro.ipynb) | 9 | 6 | 2 | 10 | 1 |
| [`modeling.fitting.LinearLSQFitter`](https://github.com/astropy-learn/tutorial--astropy-modeling/blob/c3f553ffc3e9878be834170e544f8d2d0c3ba353/1_models-quick-fit.ipynb) | 8 | 4 | 3 | 12 | 1 |
| [`modeling.models.Gaussian1D`](https://github.com/astropy-learn/tutorial--astropy-modeling/blob/c3f553ffc3e9878be834170e544f8d2d0c3ba353/1_models-quick-fit.ipynb) | 8 | 4 | 2 | 16 | 2 |
| [`modeling.fitting.LevMarLSQFitter`](https://github.com/astropy-learn/tutorial--astropy-modeling/blob/c3f553ffc3e9878be834170e544f8d2d0c3ba353/1_models-quick-fit.ipynb) | 7 | 3 | 2 | 15 | 1 |
| [`stats.sigma_clip`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_saturation_trails/acs_saturation_trails.ipynb) | 7 | 7 | 2 | 13 | 1 |
| [`io.fits.writeto`](https://github.com/astropy-learn/tutorial--FITS-header/blob/4ec2f1ba81552ece54097ad93d4f86ee1316f335/FITS-header.ipynb) | 7 | 3 | 2 | 12 | 1 |
| [`modeling.models.Polynomial1D`](https://github.com/astropy-learn/tutorial--astropy-modeling/blob/c3f553ffc3e9878be834170e544f8d2d0c3ba353/1_models-quick-fit.ipynb) | 6 | 2 | 3 | 11 | 0 |
| [`visualization.LinearStretch`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/DrizzlePac/mask_satellite/mask_satellite.ipynb) | 6 | 4 | 2 | 11 | 2 |
| [`visualization.AsinhStretch`](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRCAM/LW_Grism_Time_Series/JWPipeNB-NIRCam-LWGTS.ipynb) | 6 | 6 | 2 | 9 | 1 |
| [`units.Quantity`](https://github.com/astropy-learn/tutorial--catalog-overlay-on-fits/blob/d6825fe4745616705b5d13ed0a7628db36c73ce1/catalog-overlay-on-fits.ipynb) | 6 | 1 | 2 | 8 | 8 |
| [`table.vstack`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/JWST/SI_keyword_exoplanet_search/SI_keyword_exoplanet_search.ipynb) | 6 | 4 | 1 | 8 | 4 |
| [`coordinates.Angle`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 5 | 2 | 2 | 13 | 5 |
| [`table.unique`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_saturation_trails/acs_saturation_trails.ipynb) | 5 | 4 | 2 | 11 | 0 |
| [`visualization.quantity_support`](https://github.com/astropy-learn/tutorial--color-excess/blob/0fd605b103c167f93d6ab9215f9f874a61f8baf2/color-excess.ipynb) | 5 | 1 | 2 | 6 | 1 |
| [`visualization.ManualInterval`](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRISS/SOSS/JWPipeNB-niriss-soss.ipynb) | 5 | 5 | 1 | 7 | 0 |
| [`table.QTable.read`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/1_Coordinates-Intro.ipynb) | 5 | 0 | 1 | 6 | 3 |
| [`units.spectral`](https://github.com/astropy-learn/tutorial--UVES/blob/1691fa824190da1d2da247455f2c69ed5b9a65f3/UVES.ipynb) | 4 | 1 | 2 | 7 | 3 |
| [`stats.sigma_clipped_stats`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/WFC3/exception_report/wfc3_exception_report.ipynb) | 4 | 0 | 1 | 8 | 0 |
| [`coordinates.Distance`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/1_Coordinates-Intro.ipynb) | 4 | 0 | 1 | 5 | 1 |
| [`modeling.models.Gaussian2D`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_cte_forward_model/acs_cte_forward_model_example.ipynb) | 3 | 0 | 2 | 4 | 1 |
| [`table.join`](https://github.com/desihub/tutorials/blob/3c97d1d31d0dd3eada3a6eab700ae0130243da51/01_getting_started/EDR/DESI_petal_healpix_rosette.ipynb) | 3 | 3 | 2 | 3 | 2 |
| [`modeling.polynomial.Polynomial1D`](https://github.com/astropy-learn/tutorial--spectroscopic-data-reduction-basics/blob/61e46599f57246ec506f55095525a3213b15993e/1_SpectroscopicTraceTutorial.ipynb) | 3 | 3 | 1 | 6 | 0 |
| [`coordinates.Galactocentric`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 3 | 0 | 1 | 5 | 0 |
| [`modeling.models.Linear1D`](https://github.com/astropy-learn/tutorial--astropy-modeling/blob/c3f553ffc3e9878be834170e544f8d2d0c3ba353/1_models-quick-fit.ipynb) | 3 | 2 | 1 | 4 | 1 |
| [`io.fits.PrimaryHDU`](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb) | 3 | 2 | 1 | 3 | 6 |
| [`table.Column`](https://github.com/astropy-learn/tutorial--UVES/blob/1691fa824190da1d2da247455f2c69ed5b9a65f3/UVES.ipynb) | 2 | 1 | 2 | 7 | 2 |
| [`units.spectral_density`](https://github.com/astropy-learn/tutorial--color-excess/blob/0fd605b103c167f93d6ab9215f9f874a61f8baf2/color-excess.ipynb) | 2 | 1 | 2 | 4 | 1 |
| [`io.fits.HDUList`](https://github.com/astropy-learn/tutorial--working-with-large-FITS-files/blob/2151d3e6ca0d0064aa0139f3eac4b511ed99c7b5/FITS-large.ipynb) | 2 | 2 | 2 | 3 | 5 |
| [`convolution.Gaussian2DKernel`](https://github.com/astropy-learn/tutorial--synthetic-images/blob/70a1e3061bccbf18c0bac606fd4763cd2999eb1a/synthetic-images.ipynb) | 2 | 0 | 2 | 2 | 1 |
| [`coordinates.AltAz`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 2 | 1 | 2 | 2 | 3 |
| [`coordinates.EarthLocation.from_geodetic`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 2 | 1 | 2 | 2 | 2 |
| [`io.fits.BinTableHDU`](https://github.com/astropy-learn/tutorial--working-with-large-FITS-files/blob/2151d3e6ca0d0064aa0139f3eac4b511ed99c7b5/FITS-large.ipynb) | 2 | 2 | 2 | 2 | 3 |
| [`io.fits.Column`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/AsnFile/AsnFile.ipynb) | 2 | 1 | 1 | 12 | 3 |
| [`io.fits.BinTableHDU.from_columns`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/AsnFile/AsnFile.ipynb) | 2 | 1 | 1 | 5 | 3 |
| [`coordinates.Galactic`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 2 | 0 | 1 | 2 | 2 |
| [`table.Table.from_pandas`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/HSC/HSCV3_API/hscv3_api.ipynb) | 2 | 2 | 1 | 2 | 2 |
| [`units.doppler_optical`](https://github.com/astropy-learn/tutorial--UVES/blob/1691fa824190da1d2da247455f2c69ed5b9a65f3/UVES.ipynb) | 2 | 1 | 1 | 2 | 0 |
| [`visualization.make_lupton_rgb`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/SDSS/MaNGA_HST_tutorial/MaNGA_HST_tutorial.ipynb) | 2 | 0 | 1 | 2 | 1 |
| [`stats.poisson_conf_interval`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/STIS/low_count_uncertainties/Low_Count_Uncertainties.ipynb) | 1 | 0 | 1 | 8 | 0 |
| [`modeling.Parameter`](https://github.com/astropy-learn/tutorial--astropy-modeling/blob/c3f553ffc3e9878be834170e544f8d2d0c3ba353/2_user-defined-model.ipynb) | 1 | 1 | 1 | 4 | 2 |
| [`modeling.functional_models.Voigt1D`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/LSF/LSF.ipynb) | 1 | 1 | 1 | 4 | 0 |
| [`stats.SigmaClip`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/WFC3/point_spread_function/hst_point_spread_function.ipynb) | 1 | 0 | 1 | 4 | 1 |
| [`convolution.convolve_fft`](https://github.com/astropy-learn/tutorial--synthetic-images/blob/70a1e3061bccbf18c0bac606fd4763cd2999eb1a/synthetic-images.ipynb) | 1 | 0 | 1 | 3 | 0 |
| [`nddata.block_reduce`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_findsat_mrt/acs_findsat_mrt_example.ipynb) | 1 | 0 | 1 | 3 | 3 |
| [`io.fits.ImageHDU`](https://github.com/astropy-learn/tutorial--working-with-large-FITS-files/blob/2151d3e6ca0d0064aa0139f3eac4b511ed99c7b5/FITS-large.ipynb) | 1 | 1 | 1 | 2 | 4 |
| [`io.fits.util._get_array_mmap`](https://github.com/astropy-learn/tutorial--working-with-large-FITS-files/blob/2151d3e6ca0d0064aa0139f3eac4b511ed99c7b5/FITS-large.ipynb) | 1 | 1 | 1 | 2 | 0 |
| [`modeling.models.BlackBody`](https://github.com/astropy-learn/tutorial--units-and-integration/blob/33289af27d7437d55aa4e4cf0d9fe1a2707d9f7b/units-and-integration.ipynb) | 1 | 0 | 1 | 2 | 0 |
| [`modeling.models.Polynomial1D.horner`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/HSC/SWEEPS_HSCV3P1/sweeps_hscv3p1.ipynb) | 1 | 1 | 1 | 2 | 0 |
| [`nddata.bitmask.bitfield_to_boolean_mask`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_findsat_mrt/acs_findsat_mrt_example.ipynb) | 1 | 0 | 1 | 2 | 1 |
| [`constants.c.to`](https://github.com/astropy-learn/tutorial--spectroscopic-data-reduction-basics/blob/61e46599f57246ec506f55095525a3213b15993e/3_Trace_Extract_Wavelength-CalibrateSpectrum.ipynb) | 1 | 1 | 1 | 1 | 1 |
| [`coordinates.EarthLocation`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/hst_orbits_ephem/hst_orbits_ephem.ipynb) | 1 | 1 | 1 | 1 | 2 |
| [`coordinates.EarthLocation.of_address`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`coordinates.EarthLocation.of_site`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 1 | 0 | 1 | 1 | 1 |
| [`coordinates.FK5`](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`coordinates.ICRS`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/Visualizations/mast_sky/mast_sky.ipynb) | 1 | 0 | 1 | 1 | 4 |
| [`coordinates.get_sun`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/hst_orbits_ephem/hst_orbits_ephem.ipynb) | 1 | 1 | 1 | 1 | 1 |
| [`cosmology.FlatLambdaCDM`](https://github.com/astropy-learn/tutorial--redshift-plot/blob/14e6b4b1b7c6b811eb9ec4fd3359441c9996c914/redshift-plot.ipynb) | 1 | 0 | 1 | 1 | 1 |
| [`cosmology.Planck13.angular_diameter_distance`](https://github.com/astropy-learn/tutorial--redshift-plot/blob/14e6b4b1b7c6b811eb9ec4fd3359441c9996c914/redshift-plot.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`cosmology.z_at_value`](https://github.com/astropy-learn/tutorial--redshift-plot/blob/14e6b4b1b7c6b811eb9ec4fd3359441c9996c914/redshift-plot.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`io.fits.FITS_rec.from_columns`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_subarrays/acs_subarrays.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`io.fits.Header`](https://github.com/astropy-learn/tutorial--working-with-large-FITS-files/blob/2151d3e6ca0d0064aa0139f3eac4b511ed99c7b5/FITS-large.ipynb) | 1 | 1 | 1 | 1 | 3 |
| [`modeling.fitting.SimplexLSQFitter`](https://github.com/astropy-learn/tutorial--astropy-modeling/blob/c3f553ffc3e9878be834170e544f8d2d0c3ba353/1_models-quick-fit.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`modeling.fitting.TRFLSQFitter`](https://github.com/radio-astro-tools/tutorials/blob/bc22035e5afb69fe50803b0007765243f18b5d32/parallel_spectral_fitting/parallel_spectral_fitting.ipynb) | 1 | 0 | 1 | 1 | 2 |
| [`modeling.fitting.parallel_fit_dask`](https://github.com/radio-astro-tools/tutorials/blob/bc22035e5afb69fe50803b0007765243f18b5d32/parallel_spectral_fitting/parallel_spectral_fitting.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`modeling.models.Lorentz1D`](https://github.com/astropy-learn/tutorial--synthetic-images/blob/70a1e3061bccbf18c0bac606fd4763cd2999eb1a/synthetic-images.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`nddata.NDData`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/Roman/first-images/first-images.ipynb) | 1 | 1 | 1 | 1 | 1 |
| [`nddata.block_replicate`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_findsat_mrt/acs_findsat_mrt_example.ipynb) | 1 | 0 | 1 | 1 | 2 |
| [`table.QTable`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/WFC3/point_spread_function/hst_point_spread_function.ipynb) | 1 | 0 | 1 | 1 | 4 |
| [`timeseries.LombScargle`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/TESS/interm_tasoc_lc/interm_tasoc_lc.ipynb) | 1 | 1 | 1 | 1 | 1 |
| [`units.Unit`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/Roman/first-images/first-images.ipynb) | 1 | 1 | 1 | 1 | 7 |
| [`units.arcsec.to`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/Roman/Catalog_Access_Data_Quality_Cuts/catalog_access_data_quality_cuts.ipynb) | 1 | 1 | 1 | 1 | 0 |
| [`units.dimensionless_angles`](https://github.com/astropy-learn/tutorial--quantities/blob/77d216f0a5d34d4fd001d95ce9c700eb153998a1/quantities.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`utils.minversion`](https://github.com/astropy-learn/tutorial--vo/blob/b0f8209f4f12fcc7a11bed4a634079c92ae0284a/conesearch.ipynb) | 1 | 0 | 1 | 1 | 4 |
| [`visualization.MinMaxInterval`](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRISS/AMI/JWPipeNB-niriss-ami.ipynb) | 1 | 1 | 1 | 1 | 0 |
| [`visualization.PercentileInterval`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/PanSTARRS/PS1_image/PS1_image.ipynb) | 1 | 1 | 1 | 1 | 2 |
| [`visualization.SqrtStretch`](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRISS/AMI/JWPipeNB-niriss-ami.ipynb) | 1 | 1 | 1 | 1 | 1 |
| [`visualization.time_support`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/TESS/asteroid_rotation/asteroid_rotation_soutions.ipynb) | 1 | 0 | 1 | 1 | 0 |
| [`visualization.wcsaxes.Quadrangle`](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/PanSTARRS/PS1_20_query_tutorials/PS1_20q_filtering_tutorial/PS1_20q_filtering_tutorial.ipynb) | 1 | 1 | 1 | 1 | 1 |
| [`wcs.utils.pixel_to_skycoord`](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/DrizzlePac/optimize_image_sampling/optimize_image_sampling.ipynb) | 1 | 0 | 1 | 1 | 1 |
| [`wcs.utils.proj_plane_pixel_scales`](https://github.com/radio-astro-tools/tutorials/blob/bc22035e5afb69fe50803b0007765243f18b5d32/casa_to_spectralcube_guide/casa_to_spectralcube_guide.ipynb) | 1 | 0 | 1 | 1 | 2 |

## Notebook counts by collection

Each column has its own sample size. A zero can indicate an indirect use
that cannot be resolved by the scanner.

| Call | Learn Astropy / 28 | HST / 77 | JWST / 18 | DESI / 41 | Lightkurve / 38 | Radio / 10 | MAST / 101 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `io.fits.open` | 10 | 52 | 8 | 7 | 1 | 0 | 28 |
| `table.Table.read` | 2 | 24 | 6 | 19 | 0 | 0 | 11 |
| `io.fits.getdata` | 2 | 41 | 1 | 0 | 0 | 0 | 9 |
| `table.Table` | 3 | 14 | 4 | 13 | 0 | 0 | 11 |
| `io.fits.getheader` | 1 | 28 | 11 | 0 | 0 | 0 | 2 |
| `coordinates.SkyCoord` | 10 | 3 | 5 | 0 | 0 | 2 | 16 |
| `io.fits.getval` | 0 | 27 | 8 | 0 | 0 | 0 | 0 |
| `wcs.WCS` | 7 | 7 | 1 | 0 | 0 | 2 | 12 |
| `io.fits.info` | 0 | 7 | 0 | 0 | 0 | 0 | 18 |
| `utils.data.download_file` | 7 | 0 | 0 | 0 | 0 | 9 | 0 |
| `visualization.ZScaleInterval` | 0 | 15 | 0 | 0 | 0 | 0 | 1 |
| `visualization.ImageNormalize` | 0 | 8 | 7 | 0 | 0 | 0 | 0 |
| `io.fits.setval` | 0 | 13 | 0 | 0 | 0 | 0 | 0 |
| `convolution.Gaussian1DKernel` | 1 | 0 | 0 | 9 | 0 | 2 | 0 |
| `convolution.convolve` | 0 | 3 | 0 | 9 | 0 | 0 | 0 |
| `visualization.LogStretch` | 0 | 7 | 5 | 0 | 0 | 0 | 0 |
| `io.ascii.read` | 1 | 8 | 0 | 0 | 0 | 0 | 2 |
| `time.Time` | 4 | 2 | 1 | 0 | 1 | 0 | 2 |
| `visualization.simple_norm` | 0 | 2 | 5 | 0 | 0 | 1 | 2 |
| `coordinates.SkyCoord.from_name` | 3 | 0 | 0 | 0 | 0 | 0 | 6 |
| `modeling.fitting.LinearLSQFitter` | 4 | 3 | 0 | 0 | 0 | 0 | 1 |
| `modeling.models.Gaussian1D` | 5 | 0 | 0 | 0 | 0 | 3 | 0 |
| `modeling.fitting.LevMarLSQFitter` | 4 | 0 | 0 | 0 | 0 | 3 | 0 |
| `stats.sigma_clip` | 0 | 1 | 6 | 0 | 0 | 0 | 0 |
| `io.fits.writeto` | 1 | 6 | 0 | 0 | 0 | 0 | 0 |
| `modeling.models.Polynomial1D` | 2 | 3 | 0 | 0 | 0 | 0 | 1 |
| `visualization.LinearStretch` | 0 | 2 | 4 | 0 | 0 | 0 | 0 |
| `visualization.AsinhStretch` | 0 | 0 | 5 | 0 | 0 | 0 | 1 |
| `units.Quantity` | 4 | 2 | 0 | 0 | 0 | 0 | 0 |
| `table.vstack` | 0 | 0 | 0 | 0 | 0 | 0 | 6 |
| `coordinates.Angle` | 2 | 0 | 0 | 0 | 0 | 0 | 3 |
| `table.unique` | 0 | 1 | 0 | 0 | 0 | 0 | 4 |
| `visualization.quantity_support` | 3 | 2 | 0 | 0 | 0 | 0 | 0 |
| `visualization.ManualInterval` | 0 | 0 | 5 | 0 | 0 | 0 | 0 |
| `table.QTable.read` | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| `units.spectral` | 3 | 1 | 0 | 0 | 0 | 0 | 0 |
| `stats.sigma_clipped_stats` | 0 | 4 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.Distance` | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| `modeling.models.Gaussian2D` | 0 | 1 | 0 | 0 | 0 | 2 | 0 |
| `table.join` | 0 | 0 | 0 | 1 | 0 | 0 | 2 |
| `modeling.polynomial.Polynomial1D` | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.Galactocentric` | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| `modeling.models.Linear1D` | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.PrimaryHDU` | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| `table.Column` | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| `units.spectral_density` | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.HDUList` | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `convolution.Gaussian2DKernel` | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.AltAz` | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.EarthLocation.from_geodetic` | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.BinTableHDU` | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.Column` | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.BinTableHDU.from_columns` | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.Galactic` | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| `table.Table.from_pandas` | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| `units.doppler_optical` | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| `visualization.make_lupton_rgb` | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| `stats.poisson_conf_interval` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `modeling.Parameter` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `modeling.functional_models.Voigt1D` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `stats.SigmaClip` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `convolution.convolve_fft` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `nddata.block_reduce` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.ImageHDU` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.util._get_array_mmap` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `modeling.models.BlackBody` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `modeling.models.Polynomial1D.horner` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `nddata.bitmask.bitfield_to_boolean_mask` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `constants.c.to` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.EarthLocation` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.EarthLocation.of_address` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.EarthLocation.of_site` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.FK5` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `coordinates.ICRS` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `coordinates.get_sun` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `cosmology.FlatLambdaCDM` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `cosmology.Planck13.angular_diameter_distance` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `cosmology.z_at_value` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.FITS_rec.from_columns` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `io.fits.Header` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `modeling.fitting.SimplexLSQFitter` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `modeling.fitting.TRFLSQFitter` | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| `modeling.fitting.parallel_fit_dask` | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| `modeling.models.Lorentz1D` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `nddata.NDData` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `nddata.block_replicate` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `table.QTable` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `timeseries.LombScargle` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `units.Unit` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `units.arcsec.to` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `units.dimensionless_angles` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `utils.minversion` | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `visualization.MinMaxInterval` | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| `visualization.PercentileInterval` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `visualization.SqrtStretch` | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| `visualization.time_support` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `visualization.wcsaxes.Quadrangle` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `wcs.utils.pixel_to_skycoord` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `wcs.utils.proj_plane_pixel_scales` | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
