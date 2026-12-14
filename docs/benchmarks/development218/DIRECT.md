# Priorities from direct calls in public code

In 49 retained Python files across [ten projects](../../workflow-mix.md),
the [scanner](direct_calls.py) found 563 call sites with 117 distinct dotted
names. At least two projects used each of the 24 names below. We applied
this recurrence rule to every target, including constructors, exception
classes and decorators. The most widespread call constructs a Quantity.
This provides a reason to investigate units in downstream workloads.
Profiling is needed to determine which operations dominate elapsed time.

| Target | Projects | Sites | Object in the installed wheel |
| --- | ---: | ---: | --- |
| `units.Quantity` | 8 | 76 | Same Astropy object |
| `units.Unit` | 4 | 26 | Same Astropy object |
| `coordinates.SkyCoord` | 4 | 22 | Local class or function |
| `wcs.WCS` | 4 | 18 | Local class or function |
| `time.Time` | 3 | 32 | Local class or function |
| `units.UnitsError` | 3 | 13 | Same Astropy object |
| `io.fits.open` | 3 | 6 | Same Astropy object |
| `wcs.utils.celestial_frame_to_wcs` | 3 | 3 | Same Astropy object |
| `wcs.utils.wcs_to_celestial_frame` | 3 | 3 | Same Astropy object |
| `units.quantity_input` | 2 | 11 | Same Astropy object |
| `io.fits.Column` | 2 | 9 | Same Astropy object |
| `coordinates.Angle` | 2 | 6 | Same Astropy object |
| `table.Table` | 2 | 6 | Local class or function |
| `units.spectral` | 2 | 6 | Same Astropy object |
| `convolution.convolve` | 2 | 5 | Local class or function |
| `io.fits.PrimaryHDU` | 2 | 4 | Same Astropy object |
| `wcs.utils.proj_plane_pixel_area` | 2 | 4 | Same Astropy object |
| `io.fits.HDUList` | 2 | 3 | Same Astropy object |
| `convolution.Box1DKernel` | 2 | 2 | Same Astropy object |
| `coordinates.AltAz` | 2 | 2 | Same Astropy object |
| `coordinates.Longitude` | 2 | 2 | Same Astropy object |
| `nddata.block_replicate` | 2 | 2 | Same Astropy object |
| `stats.mad_std` | 2 | 2 | Local class or function |
| `wcs.utils.proj_plane_pixel_scales` | 2 | 2 | Same Astropy object |

The [complete index](direct_calls.json) identifies each project, source file,
call and import line. Selected sources are locked by the [project profile](../../workflow-evidence/profile.json)
and [archive hashes](../../workflow-evidence/source-index.json).
The scanner uses the same file selection as the
[import inventory](../../../benchmarks/downstream_imports.py), including
only the first 160 complete lines of one truncated Specutils extract.
It parses source without executing downstream libraries. Calls count when
the dotted expression starts at an earlier module-level absolute Astropy
import and there is no detected conflicting binding anywhere in that file.
The order uses project count, then site count, then dotted spelling.

This counts static spellings. A branch may never execute. An import can be
rebound dynamically. Calls on instances, chained results, star-import files,
ambiguous aliases, local imports, notebook cells and RST examples are outside
this query. Whole-file conflict rejection also misses some valid calls.
Each project contributes at most once per name, even for repeated sites.
The retained files were selected for the existing workflow research. They
do not constitute an unbiased sample of all source files or of astronomers.

[Tests](test_direct_calls.py) check the scanner on 12 snippets, re-run the
archive scan, then compare one exercise per recurring name with the locked
Astropy oracle in each of two backend modes. This gives 61 test cases.
Examples include unit-conversion failures, storage aliasing, FITS stream
position and closure, negative and wrapped angles, leap seconds, masked
column mutation and a TAN reference pixel. The exact assertions differ by
API. Matching these examples leaves other arguments and state transitions
unverified. Eighteen names share the original Astropy object. Six are
distinct objects. Neither identity nor these tests give speed credit.
The other 93 call targets have no new exercise in this scan.

From the repository root, with the audited wheel installed as described
in the [report](REPORT.md), reproduce the scan and selected tests with

```sh
o=docs/benchmarks/development218
export PYTHONPATH="$PWD/benchmark-results/catalog218/wheel-install:$PWD/$o:$PWD"
uv run --offline --locked --no-sync python -B "$o/direct_calls.py"
uv run --offline --locked --no-sync python -B -m pytest -q "$o/test_direct_calls.py"
```
