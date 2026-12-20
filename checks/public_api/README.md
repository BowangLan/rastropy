# Check the Astropy calls used in ten public packages

From a fresh checkout with uv and a Rust toolchain, run the following
commands from the repository root. They use the locked Python 3.12
environment. The `--with` arguments supply a temporary plotting and
pandas environment without changing the project's dependency list.
Installation may need network access. The examples use local inputs,
including a file URL for the download check.

```sh
uv sync --locked --python 3.12 --extra benchmark-data
uv run --locked --no-sync --with numpy==2.5.5 --with pandas==3.1.2 --with matplotlib==3.10.9 python -m pytest -q checks/public_api/test_survey.py
uv run --locked --no-sync --with numpy==2.5.5 --with pandas==3.1.2 --with matplotlib==3.10.9 python -m checks.public_api --report dispatch.json
```

The first check verifies that all 260 names resolve to callables in
both packages, tests the selection rules and rejects incomplete results.
Resolution alone says nothing about the behavior of a call.

The [runner](__main__.py) collects examples for all 260 recorded
names. Each comparison calls the Astropy reference and repeats the operation
using Rastropy in automatic or forced-reference mode. A successful run
requires exactly 520 passing comparisons. A failed setup, failure,
skip, expected failure, missing case, duplicate, or unrecognized target
invalidates the comparison. The function names reported by pytest must
agree with the independent [inventory](survey.py) from the
[recorded call locations](../../docs/benchmarks/development229/raw/calls.json).
A changed input digest stops the check.

| Group | Names | Examples |
|---|---:|---|
| [Core](test_direct.py) | 24 | Units, time, coordinates, tables, convolution and FITS |
| [Additional public interfaces](test_consumers.py) | 7 | Table readers, joins, a fixed clock, pandas and block reductions |
| [Other recurring names](test_recurrent.py) | 54 | I/O registry changes, FITS output, models and transforms |
| [Frequent in one project](test_tail.py) | 22 | Time conversions, visualization and coordinate representations |
| [Per-project additions](../../docs/benchmarks/development256/test_project_calls.py) | 21 | Cosmology, CCD data, masks, uncertainties and WCS slicing |
| [Remaining names](test_remaining.py) | 132 | [Fitting, time series and units](science.py), [frames and plots](frames.py), [FITS, tables and state](catalogs.py) |

The optional `--report` file lists each comparison's dispatch events as
`[operation, backend, reason, count]`. The [recorded run](dispatch.json) on
CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5 recorded Rust events in
six automatic examples covering five operations. These were
`block_reduce`, `block_replicate`, `hstack`, the two aliases for `overlap_slices` and
`WCS` construction. This run used the release extension without enabling
optional acceleration blocks.
A Rust event may come from a nested call. An empty list means no events
were recorded. Shared functions can run with no instrumentation. The
runner rejects Rust events in forced-reference comparisons. This small
input suite has no timing criterion. Use the [larger workloads](../../README.md#measurements-and-parity)
to study specific accelerated domains.

These are examples on selected inputs. Observations vary by case and
include returned data, types, units, mutations, warnings and exception
messages. The additional examples include a local site registry, a
substitute name resolver, the bundled Earth orientation table, temporary
files and negative cases. Private helpers used by downstream projects
remain in the inventory. The comparisons for `SkyCoord` class methods
accept subclasses while checking frame and coordinate data. The HTML
table test normalizes its object identifier. Shared reference objects,
delegated implementations and native kernels can all pass. The checks
do not prove universal equivalence.

The [selection study](../../docs/benchmarks/development254/CALLS.md)
explains the denominator. The original 128 names appear at 2,659 of
2,848 recognized direct call sites. The remaining 132 appear at 189 sites.
Each name has an example. We have not replayed all 2,848 call sites.
Holding one project out at a time
and rebuilding the original ranking from the other nine gives 61.7%
mean site coverage in the omitted project. The ten packages are not
weighted by runtime or population. Neither value estimates end-to-end
speedups. See the [survey](../../docs/benchmarks/development229/SURVEY.md)
for source versions and the limits of static analysis.

## Including public notebooks

The [tutorial survey](../../docs/benchmarks/development368/README.md) contributes
30 additional call spellings. Use the same project installation as above with
Dask added temporarily to test the parallel fitter. The tests use in-memory
data, local files, synchronous Dask and a simulated address lookup.

```bash
tools=(uv run --locked --no-sync --with numpy==2.5.5 --with pandas==3.1.2 --with matplotlib==3.10.9 --with 'dask[array]==2026.11.0' python)
"${tools[@]}" -m pytest -q checks/public_api/test_survey.py checks/public_api/test_notebooks.py
"${tools[@]}" -m checks.public_api --tutorials --report combined.json
```

This covers the union of the 260 package names and 99 notebook names.
The runner requires one passing automatic and one passing forced-reference
comparison per name, for 580 in total. Each spelling shared by both samples
is checked once in each mode. The original 260-name command is unchanged.
The recorded [combined dispatches](../../docs/benchmarks/development368/dispatch.json)
identify the paths exercised by these particular example inputs.
