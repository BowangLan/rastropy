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
uv run --locked --no-sync --with numpy==2.5.5 --with pandas==3.1.2 --with matplotlib==3.10.9 python -m checks.public_api
```

The first check verifies that all 260 names resolve to callables in
both packages, tests the selection rules and rejects incomplete results.
Resolution alone says nothing about the behavior of a call.

The [runner](__main__.py) separately collects examples for 128 selected
names. Each example calls the Astropy reference and repeats the operation
using Rastropy in automatic or forced-reference mode. A successful run
requires exactly 256 passing comparisons. A failed setup, failure,
skip, expected failure, missing case, duplicate, or unrecognized target
invalidates the comparison. The function names reported by pytest must
agree with an independent [selection](survey.py) from the
[recorded call locations](../../docs/benchmarks/development229/raw/calls.json).
A changed input digest stops the check.

| Group | Names | Examples |
|---|---:|---|
| [Core](test_direct.py) | 24 | Units, time, coordinates, tables, convolution and FITS |
| [Additional public interfaces](test_consumers.py) | 7 | Table readers, joins, a fixed clock, pandas and block reductions |
| [Other recurring names](test_recurrent.py) | 54 | I/O registry changes, FITS output, models and transforms |
| [Frequent in one project](test_tail.py) | 22 | Time conversions, visualization and coordinate representations |
| [Per-project additions](../../docs/benchmarks/development256/test_project_calls.py) | 21 | Cosmology, CCD data, masks, uncertainties and WCS slicing |

These are examples on selected inputs. Observations vary by case and
include returned data, types, units, mutations, warnings and exception
messages. Shared reference objects, delegated implementations and native
kernels can all pass. The checks do not prove universal equivalence.

The [selection study](../../docs/benchmarks/development254/CALLS.md)
explains the denominator. The selected 128 names appear at 2,659 of
2,848 recognized direct call sites. Holding one project out at a time
and rebuilding the original ranking from the other nine gives 61.7%
mean site coverage in the omitted project. The ten packages are not
weighted by runtime or population. Neither value estimates end-to-end
speedups. See the [survey](../../docs/benchmarks/development229/SURVEY.md)
for source versions and the limits of static analysis.
