# Install a Linux preview without a compiler

This page preserves the earlier `282d7c7` build used in the
[three-way comparison](benchmarks/bls_screen/README.md).
For the current preview on Linux and Apple Silicon, see
[Install Rastropy](wheels.md).

Use standard CPython 3.11, 3.12 or 3.13 on **Linux x86-64 with
glibc 2.28 or newer**. The [GitHub preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261220-282d7c7)
contains three Python-specific wheels with Rust already compiled.
The package metadata is `0.13.0`. Identify this build by the
[revision](https://github.com/BowangLan/rastropy/tree/282d7c7ab518daa4b544e36a3b1893454c7a4a98)
and wheel hash. The preview is distributed through GitHub Releases.

## Pick an installation

The [requirements file](https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/timeseries.txt)
selects the wheel by Python version. The `timeseries` extra pins
Astropy to 7.2.4 and NumPy to 2.4.6 on CPython 3.11 or 2.5.5 on
3.12 and 3.13. Other dependencies such as SciPy can vary with
resolution. Use a clean environment if your project needs different
versions or Astropy 8. Check `python --version` first if installing
into an existing environment. On other Python versions the file's
markers skip every Rastropy wheel.

### Try it once

This uses a temporary environment, separate from an existing uv
project. It downloads the dependencies on the first run.

```sh
req=https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/timeseries.txt
uv run --no-project --isolated --python 3.12 --no-build --with-requirements "$req" rastropy doctor
```

To run a trusted script that only needs these packages, replace
`rastropy doctor` with `rastropy profile analysis.py`. The profiler
executes the script. It reports supported calls and their cost.
[Compare results without profiling](profile.md) before relying on
a speedup.

### Create a new virtual environment

Use an empty directory. Substitute `3.11` or `3.13` if needed.

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/timeseries.txt
.venv/bin/rastropy doctor
```

For `pip` in an active virtual environment, run

```sh
python -m pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/timeseries.txt
python -m rastropy doctor
```

### Add it to an existing uv project

Run this in a **consumer project** that supports the chosen Python
version and the dependency pins. The commands update `pyproject.toml`
and `uv.lock`.

```sh
uv add --python 3.12 --no-build --raw-sources -r https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/timeseries.txt
uv run --python 3.12 --locked --no-build rastropy doctor
```

Keep `--raw-sources`. In our test with uv 0.13.13 this preserved
the three version markers and URL hashes in the dependency list.
The default conversion to `tool.uv.sources` failed to resolve the
three different URLs for the same package. We tested one lockfile
with `requires-python = ">=3.11,<3.14"` in separate 3.11, 3.12
and 3.13 environments. `--no-build` prevents source builds for all
dependencies. A project with other source dependencies may need a
separate environment.

## Confirm an actual calculation

`doctor` checks the runtime. A particular input may still go to
Astropy. Use the interpreter of the environment you installed into.

```python
import numpy as np
from astropy.stats import bayesian_blocks as original
from rastropy import capture_dispatch
from rastropy.stats import bayesian_blocks as accelerated

t = np.arange(120, dtype=float)
y = np.repeat([1.0, 0.98, 1.0], 40)
expected = original(t, y, 0.003, fitness="measures")
with capture_dispatch(details=True) as calls:
    result = accelerated(t, y, 0.003, fitness="measures")

np.testing.assert_array_equal(result, expected)
print(result.tolist(), dict(calls))
```

The dip boundaries are `[0.0, 39.5, 79.5, 119.0]`. On our tested
systems the record was `{('stats.bayesian_blocks', 'rust', 'measures'): 1}`.
If the backend is `astropy`, read the reason in the third field.
[Inspect calls with existing imports](scripts.md#why-did-astropy-handle-this-call).

## Downloads and verification

| CPython | Wheel | SHA-256 |
|---|---|---|
| [3.11 build](https://github.com/BowangLan/rastropy/actions/runs/50680631245/job/156385165906) | [cp311](https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/rastropy-0.13.0-cp311-cp311-manylinux_2_28_x86_64.whl#sha256=f6bacb6dc9799fe62cae9d8d6e7e5fb39f2ff62798cc1a6316b0c02092d2169a) | `f6bacb6dc9799fe62cae9d8d6e7e5fb39f2ff62798cc1a6316b0c02092d2169a` |
| [3.12 build](https://github.com/BowangLan/rastropy/actions/runs/50680631245/job/156385165628) | [cp312](https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl#sha256=8599e64a681edaf2b5549c31f7d8dec02f6dd4b7e538abb3c178673054907153) | `8599e64a681edaf2b5549c31f7d8dec02f6dd4b7e538abb3c178673054907153` |
| [3.13 build](https://github.com/BowangLan/rastropy/actions/runs/50680631245/job/156385165842) | [cp313](https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/rastropy-0.13.0-cp313-cp313-manylinux_2_28_x86_64.whl#sha256=41a76776360bc0b470114810bb3087594a3a5d7b565660876fb14aacfb8b8835) | `41a76776360bc0b470114810bb3087594a3a5d7b565660876fb14aacfb8b8835` |

The [checksums](https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/SHA256SUMS)
cover the three wheels and the requirements file. To check the
requirements file before using it, run these commands in a fresh
directory.

```sh
curl -fsSL https://github.com/BowangLan/rastropy/releases/download/preview-20261220-282d7c7/timeseries.txt -o timeseries.txt
echo '638aa6f3ecb676c3d55b8d0367d4899bd5956f5e6b184e199b401c1c7b36249b  timeseries.txt' | sha256sum -c -
uv venv --python 3.12
uv pip install --only-binary :all: -r timeseries.txt
```

The hashes pin the wheel bytes. The repository keeps copies of
the [requirements](releases/preview-20261220-282d7c7/timeseries.txt)
and [checksums](releases/preview-20261220-282d7c7/SHA256SUMS) for
comparison. Keep the lockfile if you need exact dependency versions.

Each [hosted build](https://github.com/BowangLan/rastropy/actions/runs/50680631245)
ran 1,751 tests with the installed wheel. We also downloaded the
five public files without credentials, compared them byte for byte
with the tested artifacts, installed each wheel into a fresh uv
environment and ran 171 dispatch checks per interpreter. The
[ZTF profile](profile.md#try-it-on-public-ztf-observations) reproduced
the same 3,346 boundaries from 84 light curves on all three versions.
The [time-series checks](../scripts/check_timeseries_wheel.py) exercised
two 4,096-point Gaussian signals, a 100,009-period search and a
grid with no valid model at one trial. The latter delegated to Astropy.

These are empirical checks. A successful installation does not
establish support for every Astropy input or a particular running
time. [See the supported inputs and limitations](robust-statistics.md#bayesian-blocks-contract).
To build from source, follow the [checkout instructions](../README.md#install-with-uv).
