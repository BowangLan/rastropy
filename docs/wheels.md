# Install Rastropy without compiling Rust

Use the [full preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd)
on **Linux x86-64, Linux ARM64 or Apple Silicon**. A single
[requirements file](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt)
chooses the wheel by operating system, CPU and Python version. It
pins the wheel URL and SHA-256, Astropy 7.2.4 and NumPy 2.4.6 on
CPython 3.11 or 2.5.5 on CPython 3.12 and 3.13. Other dependencies
can vary. Record a lockfile to reproduce a particular environment.

For a project using Astropy 8, go to [Use Astropy 8.0.3](#use-astropy-803).
The two builds have the same package name. Use a separate environment
for each one.

All [nine public downloads](benchmarks/release_replay/README.md#results-from-the-public-downloads)
passed installation checks. On each system the Python 3.12 build
also matched the installed Astropy on a 6,535,967-period ZTF search.
Moving the calculation from x86-64 to ARM64 changed the transit-time
array for **both** libraries. The [largest difference was about
1.2 picoseconds](benchmarks/release_replay/README.md#how-big-was-the-arm-difference)
on this grid. The power and winning mask agreed. For reproducibility,
record your platform and CPU as well as the wheel and Python versions.

The [97-star replay](benchmarks/release_replay/README.md#check-many-stars-on-linux-x86-64)
tested the Linux x86-64 CPython 3.12 build on 1,219,725,855 periods.
All results matched the recorded Astropy comparisons. Rust handled
193 of 194 grids. One grid with 2,398 invalid fits ran in Astropy.

## Use Astropy 8.0.3

Choose the [Astropy 8 time-series preview](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-7e4200f)
for **Bayesian Blocks** and fast **`BoxLeastSquares.power`**. All
other calculations use Astropy. In an empty directory, run

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/timeseries8-20261221-7e4200f/timeseries.txt
.venv/bin/rastropy doctor
```

Check for `rastropy 0.13.0+astropy8` and `astropy 8.0.3`.
Try the [same example](#check-the-selected-implementation) in either
environment. You can use the [Astropy 8 requirements file](https://github.com/BowangLan/rastropy/releases/download/timeseries8-20261221-7e4200f/timeseries.txt)
in place of the Astropy 7 URL in the uv commands below. The same
platform and NumPy constraints apply. Building from the repository
root installs the **Astropy 7** package. Read the
[compatibility study](benchmarks/astropy8_replay/README.md) and
[build instructions](../scripts/astropy8/README.md) for details of checks against the original methods.

The [preview timing chart](benchmarks/astropy8_cost/README.md) covers both
methods on the published CPython 3.12 wheels. With 317,755 infrared
exposures, the end-to-end CPU speedups ranged from 3.87× to 5.05×.
Eclipse performance depends strongly on the processor and build.
Use the row for your platform, then measure your own script.

## Try it once

This uses uv in a temporary environment. Your current project is
unchanged. The first run needs a network connection.

```sh
req=https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
uv run --no-project --isolated --python 3.12 --no-build --with-requirements "$req" rastropy doctor
```

Both `bayesian-blocks` and `transit-search` should report that the
runtime checks passed. Inputs are checked again on every call. To use
an existing script, [profile it in its own environment](profile.md)
with all of its dependencies. Profiling runs the script, including
file writes.

## Keep an environment

In an empty directory with uv, run

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
.venv/bin/rastropy doctor
```

Use `.venv/bin/python` for calculations. With pip in a new, active
virtual environment, the corresponding commands are

```sh
python -m pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
python -m rastropy doctor
```

### Check the selected implementation

Run the same function with and without a scope. For this simulated
dip, the expected output is `[0.0, 39.5, 79.5, 119.0]` and a
dispatch record for one Rust fit.

```python
import numpy as np
from astropy.stats import bayesian_blocks
import rastropy as rt

t = np.arange(120, dtype=float)
y = np.repeat([1.0, 0.98, 1.0], 40)
original = bayesian_blocks(t, y, 0.003, fitness="measures")
with rt.capture_dispatch(details=True) as calls, rt.accelerate_bayesian_blocks():
    fast = bayesian_blocks(t, y, 0.003, fitness="measures")

np.testing.assert_array_equal(original, fast)
print(fast.tolist())
print(dict(calls))
```

If the record says `astropy`, the third field explains why. See the
[scope and fallback guide](scripts.md#why-did-astropy-handle-this-call).

## Use an existing uv project

These commands update the project's `pyproject.toml` and `uv.lock`.
Use a separate environment if the project's dependency pins conflict.

```sh
uv add --python 3.12 --no-build --raw-sources -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
uv run --python 3.12 --locked --no-build rastropy doctor
```

Keep `--raw-sources` for the nine conditional wheel URLs. With
uv 0.13.13 we tested a project declaring `requires-python = ">=3.11,<3.14"`
on Linux x86-64. The lock contained all nine wheel URLs and their
hashes. We ran all three Python versions without changing that lock.
`--no-build` also applies to other dependencies in your project.

## Check your platform

- Use standard CPython 3.11, 3.12 or 3.13. Linux needs x86-64 or
  aarch64 and glibc 2.28 or later. On Apple Silicon use native
  arm64 Python. The macOS wheel targets 11.0 and later. The binary
  dependencies can require a newer operating system.
- Other platforms and Python versions can skip all nine lines.
  A successful dependency command alone does not establish the
  installation. Run `python -m rastropy doctor` using the same
  interpreter you will use for analysis. For source instructions
  see the [repository setup](../README.md#install-with-uv).
- The [ARM64 comparison](benchmarks/arm_timeseries/README.md) covers
  the two time-series paths and the recorded Astropy binaries.
  Earlier source builds could disagree on a close peak. This preview
  includes the fix. The [dense BLS optimization](benchmarks/bls_screen/README.md)
  requires Linux x86-64 with AVX2 and FMA. Other acceleration depends
  on the input and processor. Benchmark on your system before
  allocating observing or analysis time.

## Which release did I install?

This GitHub preview and the [previous Linux build](linux-wheels.md)
(`preview-20261220-282d7c7`) both report `0.13.0`. Identify this one
by its [source revision](https://github.com/BowangLan/rastropy/tree/b6811fd329935f35aeb3ea7221e571f1f678d418),
`preview-20261221-b6811fd` URL and exact
[wheel checksums](releases/preview-20261221-b6811fd/SHA256SUMS).
A new virtual environment avoids accidentally retaining another build.

| CPython | System | Download | Tests passed | SHA-256 prefix |
|---|---|---|---:|---|
| 3.11 | Apple Silicon | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp311-cp311-macosx_11_0_arm64.whl#sha256=34c07479f60e94f694be6d77ae7ca20f7d8ff9dadfbc67505633b1a293ad58eb) | [1,519](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458323677) | `34c07479f60e94` |
| 3.11 | Linux ARM64 | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp311-cp311-manylinux_2_28_aarch64.whl#sha256=8760e8042ab280cc98650312041602786e4573ad64ea75950a75029efcf6a986) | [1,519](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458324050) | `8760e8042ab280` |
| 3.11 | Linux x86-64 | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp311-cp311-manylinux_2_28_x86_64.whl#sha256=5c5eebbee4a6444229c2a1d3ce8959c286a275b3144d5fcca20288992989205a) | [2,169](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458323962) | `5c5eebbee4a644` |
| 3.12 | Apple Silicon | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp312-cp312-macosx_11_0_arm64.whl#sha256=8e71e95ec4cab62fe814f35fc28f2e5601e4535cd3e87e7a0d2b85170ac0f72d) | [1,519](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458323985) | `8e71e95ec4cab6` |
| 3.12 | Linux ARM64 | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp312-cp312-manylinux_2_28_aarch64.whl#sha256=cabf40b449460394a04e9a11927b68557b766ce4a128e18ff6bd268c50a5de47) | [1,519](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458324059) | `cabf40b4494603` |
| 3.12 | Linux x86-64 | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl#sha256=27780a853804d9e98f5abf89cb1096b1d478f8974a103f248be68c7a69535d2c) | [2,169](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458324150) | `27780a853804d9` |
| 3.13 | Apple Silicon | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp313-cp313-macosx_11_0_arm64.whl#sha256=2fc3fe4b6c4e92fb5c1a2f1db5d0d92ec0d0ec34704cab4b660320de9703d8fc) | [1,519](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458324002) | `2fc3fe4b6c4e92` |
| 3.13 | Linux ARM64 | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp313-cp313-manylinux_2_28_aarch64.whl#sha256=3b3210c9bbe34ea9386372a730d103289848d2ef7a02ae8aec97b92319a9c6f3) | [1,519](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458323956) | `3b3210c9bbe34e` |
| 3.13 | Linux x86-64 | [Wheel](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/rastropy-0.13.0-cp313-cp313-manylinux_2_28_x86_64.whl#sha256=1c2cbbeb8bbfa4cbfc677bb442fbf66b955d84c1a96ee5a0bf2d162b99a9ee31) | [2,169](https://github.com/BowangLan/rastropy/actions/runs/50703734838/job/156458324005) | `1c2cbbeb8bbfa4` |

The [build jobs](https://github.com/BowangLan/rastropy/actions/runs/50703734838)
compiled the locked source distribution and checked the installed
files, wheel metadata and native target. They compared 84 observed
ZTF series, two 4,096-point Gaussian series, and two 100,009-period
grids with Astropy. On one grid the invalid fit triggered whole-call
delegation. The recorded tests include different CPU-specific cases
on different platforms. See the [artifact IDs, source and digests](releases/preview-20261221-b6811fd/builds.json)
and [verification steps](benchmarks/release_replay/README.md).

To inspect the requirements file before installing, use the checked-in
[copy](releases/preview-20261221-b6811fd/timeseries.txt)
or download and hash it. Its SHA-256 is

```text
e8bcdf71540fba38ee9ef9e7cc0a4e42ae9b8da8d877d5f79c692ec3ea6a0e4e  timeseries.txt
```
