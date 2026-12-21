# Install Rastropy without compiling Rust

Use the [full preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-730d964)
on **Linux x86-64, Linux ARM64 or Apple Silicon**. A single
[requirements file](https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964/timeseries.txt)
chooses the wheel by operating system, CPU and Python version. It
pins the wheel URL and SHA-256, Astropy 7.2.4 and NumPy 2.4.6 on
CPython 3.11 or 2.5.5 on CPython 3.12 and 3.13. Other dependencies
can vary. Record a lockfile to reproduce a particular environment.

For a project using Astropy 8, go to [Use Astropy 8.0.3](#use-astropy-803).
The two builds have the same package name. Use a separate environment
for each one.

The two previews are built from
[`730d964`](https://github.com/BowangLan/rastropy/tree/730d964e29db5f0040efd771f47c5f72b6d80781). Both include
`doctor --probe` and a local timing chart. Compare the
[18 checked builds](benchmarks/demo_local/v2/README.md).
The full wheel includes the [repair to experimental mean preparation](default-mean.md#declining-a-late-invalid-value).
Full floating-point state parity for that path is still open.

## Use Astropy 8.0.3

Choose the [Astropy 8 time-series preview](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-730d964)
for **Bayesian Blocks** and fast **`BoxLeastSquares.power`**. All
other calculations use Astropy. In an empty directory, run

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/timeseries8-20261221-730d964/timeseries.txt
.venv/bin/rastropy doctor --probe
```

Check for `rastropy 0.13.0+astropy8` and `astropy 8.0.3`.
Try the [same example](#check-the-selected-implementation) in either
environment. You can use the [Astropy 8 requirements file](https://github.com/BowangLan/rastropy/releases/download/timeseries8-20261221-730d964/timeseries.txt)
in place of the Astropy 7 URL in the uv commands below. The same
platform and NumPy constraints apply. Building from the repository
root installs the **Astropy 7** package. Read the
[compatibility study](benchmarks/astropy8_replay/README.md) and
[build instructions](../scripts/astropy8/README.md) for details of checks against the original methods.

The [preview timing chart](benchmarks/astropy8_cost/README.md) covers both
methods on the earlier [`7e4200f` wheels](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-7e4200f).
With 317,755 infrared
exposures, the end-to-end CPU speedups ranged from 3.87× to 5.05×.
Eclipse performance depends strongly on the processor and build.
Use the row for your platform, then measure your own script.

## Try it once

This uses uv in a temporary environment. Your current project is
unchanged. The first run needs a network connection.

```sh
req=https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964/timeseries.txt
uv run --no-project --isolated --python 3.12 --no-build --with-requirements "$req" rastropy doctor --probe
```

Look for three `rust` rows and two `astropy` rows. The small event and
period samples deliberately exercise the reference paths. The
[diagnostic guide](profile.md#verify-the-installed-build) explains
failures and how to collect the same records as JSON. Inputs are
checked again on every call. To use
an existing script, [profile it in its own environment](profile.md)
with all of its dependencies. Profiling runs the script, including
file writes.

## Keep an environment

In an empty directory with uv, run

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964/timeseries.txt
.venv/bin/rastropy doctor --probe
```

Use `.venv/bin/python` for calculations. With pip in a new, active
virtual environment, the corresponding commands are

```sh
python -m pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964/timeseries.txt
python -m rastropy doctor --probe
```

### Compare on your computer

After installing either preview with uv, run these commands in the
same directory. Use a new name for each comparison.

```sh
.venv/bin/rastropy demo --out my-times
.venv/bin/rastropy demo --check my-times
```

Open `my-times/compare.html` locally. The [offline exercise](benchmarks/demo_local/README.md)
runs the same two Astropy methods with and without Rastropy. Its
[installation chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local/installations.html) includes the results for the full
build and the time-series edition on all three platforms. Save the
HTML file and open it in a browser. Choose a platform, Python, Astropy
and clock. The comparison covers one star at a known period.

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
uv add --python 3.12 --no-build --raw-sources -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964/timeseries.txt
uv run --python 3.12 --locked --no-build rastropy doctor --probe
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
  includes the fix. Dense eclipse searches have separate implementations
  for [Linux x86-64 with AVX2 and FMA](benchmarks/bls_screen/README.md)
  and [ARM64 with NEON](benchmarks/arm_bls/README.md). Other acceleration depends
  on the input and processor. Benchmark on your system before
  allocating observing or analysis time.

## Which release did I install?

Match the **Native SHA-256** printed by `rastropy doctor --probe` to the
`native` field for your OS, architecture and CPython version. The `sha`
field identifies the complete wheel download. Different previews can
share a package version. A fresh environment avoids retaining an older build.

| Installed version | Reference | Native and wheel digests | Download checksums |
|---|---|---|---|
| `0.13.0` | Astropy 7.2.4 | [Full builds](releases/preview-20261221-730d964/builds.json) | [SHA256SUMS](releases/preview-20261221-730d964/SHA256SUMS) |
| `0.13.0+astropy8` | Astropy 8.0.3 | [Time-series builds](releases/timeseries8-20261221-730d964/builds.json) | [SHA256SUMS](releases/timeseries8-20261221-730d964/SHA256SUMS) |

## Reproduce the earlier ZTF and WISE checks

The previews from [`c4cadf2`](https://github.com/BowangLan/rastropy/tree/c4cadf29df8933ca400925d7597bca636fa50e4f) include
`doctor --probe` and predate `rastropy demo`. Use separate environments
to reproduce the [build records](benchmarks/doctor_check/README.md)
and [18 fresh installations](benchmarks/doctor_check/DOWNLOADS.md).

```sh
# In a new Astropy 7 environment
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-c4cadf2/timeseries.txt
```

```sh
# In a new Astropy 8 environment
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/timeseries8-20261221-c4cadf2/timeseries.txt
```

The two libraries agreed on each machine. The same published wheel
could return different WISE scores on different machines.
See the [common-input experiment](benchmarks/wise_platform/README.md)
for the role of NumPy and the input magnitudes.

## Reproduce the earlier 97-star replay

The [`b6811fd` preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd)
and the [previous Linux build](linux-wheels.md) (`preview-20261220-282d7c7`)
also report `0.13.0`. For the earlier study choose the first of these,
identified by its [source revision](https://github.com/BowangLan/rastropy/tree/b6811fd329935f35aeb3ea7221e571f1f678d418)
and [wheel checksums](releases/preview-20261221-b6811fd/SHA256SUMS).
Use its pinned command in a separate environment.

```sh
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
```

The corresponding uv project command is

```sh
uv add --python 3.12 --no-build --raw-sources -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
```

All [nine earlier downloads](benchmarks/release_replay/README.md#results-from-the-public-downloads)
passed installation checks. On each system the Python 3.12 build
matched the installed Astropy on a 6,535,967-period ZTF search.
Moving the calculation from x86-64 to ARM64 changed the transit-time
array for **both** libraries. The [largest difference was about
1.2 picoseconds](benchmarks/release_replay/README.md#how-big-was-the-arm-difference)
on this grid. The power and winning mask agreed.

The [97-star replay](benchmarks/release_replay/README.md#check-many-stars-on-linux-x86-64)
tested the Linux x86-64 CPython 3.12 build on 1,219,725,855 periods.
All results matched the recorded Astropy comparisons. Rust handled
193 of 194 grids. One grid with 2,398 invalid fits ran in Astropy.
The table below identifies the earlier builds.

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
