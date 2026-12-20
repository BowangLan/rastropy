# Where do these calls appear?

[Selection method](METHOD.md) · [All argument counts](forms.json) ·
[Scanner](forms.py) · [Recompute](usage.py) · [Guide](README.md)

Names qualify by appearing in at least 25 notebooks or seven library
releases. Each linked notebook contains a call with the chosen number
of positional arguments and keyword names. Values and data types can
differ from the benchmark. “Sites” counts appearances in source code.

| API | Notebooks | Libraries | Sites in notebooks | Package sites | Form | Matches | Example |
|---|---:|---:|---:|---:|---|---:|---|
| `astropy.io.fits.open` | 106 | 7 | 386 | 54 | 1 positional | 325 | [astropy-learn](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb) |
| `astropy.table.Table.read` | 62 | 4 | 162 | 85 | 1 positional | 71 | [astropy-learn](https://github.com/astropy-learn/tutorial--color-excess/blob/0fd605b103c167f93d6ab9215f9f874a61f8baf2/color-excess.ipynb) |
| `astropy.io.fits.getdata` | 53 | 3 | 214 | 7 | 1 positional | 114 | [astropy-learn](https://github.com/astropy-learn/tutorial--FITS-images/blob/24c5064f470f511aaa6577f083182b4ad7a7847d/FITS-images.ipynb) |
| `astropy.table.Table` | 45 | 7 | 81 | 89 | 1 positional | 52 | [astropy-learn](https://github.com/astropy-learn/tutorial--FITS-tables/blob/722c8248d4817f80fdf56816cb5735e318af3633/FITS-tables.ipynb) |
| `astropy.io.fits.getheader` | 42 | 3 | 134 | 6 | 2 positional | 53 | [astropy-learn](https://github.com/astropy-learn/tutorial--FITS-header/blob/4ec2f1ba81552ece54097ad93d4f86ee1316f335/FITS-header.ipynb) |
| `astropy.coordinates.SkyCoord` | 36 | 5 | 77 | 119 | 0 positional + dec + ra | 15 | [astropy-learn](https://github.com/astropy-learn/tutorial--astropy-coordinates/blob/9fa08d3cd87fcaa90ab1667dacd795f88ef36b91/2_Coordinates-Transforms.ipynb) |
| `astropy.io.fits.getval` | 35 | 0 | 257 | 0 | 2 positional | 155 | [spacetelescope](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/ACS/acs_grism_extraction_fullframe/slitlessutils_ACSWFC_fullframe_extraction.ipynb) |
| `astropy.wcs.WCS` | 29 | 8 | 68 | 49 | 1 positional | 66 | [astropy-learn](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb) |
| `astropy.io.fits.info` | 25 | 0 | 33 | 0 | 1 positional | 33 | [spacetelescope](https://github.com/spacetelescope/hst_notebooks/blob/93f36367b92d5378aaf52a204007f44dd6cef0f2/notebooks/COS/ViewData/ViewData.ipynb) |
| `astropy.units.Quantity` | 6 | 8 | 8 | 498 | 2 positional | 5 | [astropy-learn](https://github.com/astropy-learn/tutorial--catalog-overlay-on-fits/blob/d6825fe4745616705b5d13ed0a7628db36c73ce1/catalog-overlay-on-fits.ipynb) |
| `astropy.units.Unit` | 1 | 7 | 1 | 233 | 1 positional | 1 | [spacetelescope](https://github.com/spacetelescope/mast_notebooks/blob/45187485074b48c9c43427cdc9afed715ff270d5/notebooks/Roman/first-images/first-images.ipynb) |

Across 214 notebooks with recognized calls, 184 contain a selected
name and 88 use only the selected names. Matching argument forms
narrows those counts to 147 and 29. Among 2,031 notebook sites,
1,421 have a selected name and 890 also match the measured form.
In ten packages, the names account for 1,140 of 2,848 sites.

The sample includes one single-argument `Unit` site in notebooks.
Seven libraries use this name. Our 102 unit strings come from
[public packages](../development299/METHOD.md). We have no
population estimate for scalar versus list quantities, masked
tables, in-memory headers or any other input type.

[Notebook revisions](../development368/revisions.txt) ·
[Survey limitations](../development368/README.md) ·
[Packages and source files](../development229/SURVEY.md)
