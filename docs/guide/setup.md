# Build from source and compare preview releases

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

Run your script with `.venv/bin/python`, or profile it with
`.venv/bin/rastropy profile analysis.py`. The profile runs the script,
including any file writes. See [installation options](../wheels.md)
for `pip`, a one-off `uv run` or adding the wheels to a locked project.

The wheels require glibc 2.28+ on Linux or macOS 11+ on Apple Silicon.
Dependencies can require a newer system. On unsupported platforms
the requirements file may skip every wheel. Check the output of
`rastropy doctor` before running your script.

<details>
<summary><strong>Build from Git or run the repository examples</strong></summary>

Building from Git requires Rust and a C compiler. To follow the
current branch in an existing project, run

```sh
uv add --python 3.12 "rastropy[timeseries] @ git+https://github.com/BowangLan/rastropy.git"
uv run rastropy doctor --probe
```

To try the repository examples from a checkout, run

```sh
git clone --depth 1 https://github.com/BowangLan/rastropy.git
cd rastropy
uv sync --python 3.12 --locked --extra timeseries
uv run --locked --no-sync rastropy doctor --probe
```

Keep the uv lockfile to reproduce the revision. Use a full clone for
historical benchmark checks that read earlier commits. Add
`--extra parquet` for optional Parquet examples.

</details>

The full source build supports Astropy 7.2 through 7.x. Its
`timeseries` extra selects **Astropy 7.2.4**. Both preview builds
use **NumPy 2.5.5** (2.4.6 on Python 3.11). The separate
[Astropy 8 build](../benchmarks/astropy8_replay/README.md)
uses stock Astropy for everything outside the two time-series
methods. Use standard floating-point settings.
Some paths also require particular CPU features.

Both previews use [`730d964`](https://github.com/BowangLan/rastropy/tree/730d964e29db5f0040efd771f47c5f72b6d80781).
They include the weighted and ARM64 eclipse optimizations. The
full build includes the [state restoration fix](../default-mean.md#declining-a-late-invalid-value)
for experimental binning. Full floating-point state parity remains open.

<details>
<summary>Reproduce the earlier preview measurements</summary>

To repeat the ZTF and WISE download checks with
[`c4cadf2`](https://github.com/BowangLan/rastropy/tree/c4cadf29df8933ca400925d7597bca636fa50e4f), use the earlier wheels
in a separate environment. They predate `rastropy demo`.

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-c4cadf2/timeseries.txt
.venv/bin/rastropy doctor --probe
```

Both previous builds matched the local Astropy in [18 fresh installations](../benchmarks/doctor_check/DOWNLOADS.md).
The WISE search found identical block boundaries on every machine.
Some candidate scores varied across machines even with the same wheel.
The [portable WISE example](../benchmarks/wise_platform/README.md)
lets you fit the same 11,076 visits with both libraries. Sharing the
prepared inputs reproduced the same file across all three platforms.

Use the [earlier Astropy 7 build](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd)
in a separate environment to repeat the 97-star comparison.

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
.venv/bin/rastropy doctor
```

All [nine earlier Astropy 7 downloads](../benchmarks/release_replay/README.md#results-from-the-public-downloads)
passed installation checks. On Python 3.12 each platform also
matched its installed Astropy on 6,535,967 periods
for J1637+4917. Transit times differed by at most
[1.2 picoseconds on this grid](../benchmarks/release_replay/README.md#how-big-was-the-arm-difference)
between ARM64 and x86-64. Both selected the same 15 observations. The linked wheels
include the [ARM64 correction](../benchmarks/arm_timeseries/README.md).
On Linux x86-64 the [Python 3.12 wheel replay](../benchmarks/release_replay/README.md#check-many-stars-on-linux-x86-64)
also matched the archived Astropy results on **97 stars and 1.22 billion
periods**. Rust handled 193 of 194 grids. One grid with invalid fits
went to Astropy. The timings above used Linux x86-64.

The [comparison on three platforms](../benchmarks/astropy8_cost/README.md)
used the [earlier Astropy 8 preview](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-7e4200f).
It ran the same infrared
search **4.32× faster on Linux x86-64**, **5.05× on Linux ARM64**
and **3.87× on Apple Silicon** by CPU time. For the same 6.54 million
eclipse periods, the gains were 13.34× and 1.09× on the two Linux
hosts. The Apple eclipse repeats were too variable to quote a ratio.
All nine installations agreed with their local Astropy references.

</details>

**Running on ARM64?** The [ARM64 Rust optimization](../benchmarks/arm_bls/README.md)
skips windows that cannot beat the best eclipse fit. In a separate test
on Linux ARM64 the same search took **202.76 CPU seconds with Astropy**,
**186.50 with the earlier preview** and **50.15 with the new build**
(**4.04× faster** than Astropy). Both tied peaks and the same 15
observations survived. The new Apple Silicon times varied too much
to quote a speedup.

<details>
<summary>Compare Astropy, the earlier preview and the new ARM64 build</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/arm_bls/comparison-mobile.svg">
  <img src="../benchmarks/arm_bls/comparison.svg" alt="The ARM64 search took 202.76, 186.50 and 50.15 CPU seconds on Linux and 135.67, 128.97 and 28.30 on Apple Silicon. The Apple repeats were unstable.">
</picture>

[Compare rounds and clocks](../benchmarks/arm_bls/README.md) ·
[Check the peak, intervals and memory](../benchmarks/arm_bls/REPORT.md)

</details>

<details>
<summary>Would moving the same search to another CPU change which observations fall inside an eclipse?</summary>

In a separate weighted search of **897 observations**, the same 16
fell inside the winning eclipse on all three platforms. Astropy and
Rastropy matched on every trial on each host. Comparing x86 and ARM,
**449 of 12,740,073 trials** changed which observations fell inside.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/doctor_check/windows-mobile.svg">
  <img src="../benchmarks/doctor_check/windows.svg" alt="At one trial, 43 measurements fall in both windows, four appear only on x86 and three only on ARM. Both fits used the same 48 observations.">
</picture>

[What changed and why](../benchmarks/doctor_check/PHASE.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/doctor_check/compare.html)

</details>
