# Does the wheel you download reproduce the searches?

[Install with uv](../../wheels.md) · [Public files](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd)
· [Build checks](https://github.com/BowangLan/rastropy/actions/runs/50703734838)
· [SHA-256 manifest](../../releases/preview-20261221-b6811fd/SHA256SUMS)

## What has been checked

We fetched all nine wheels, `timeseries.txt` and `SHA256SUMS` from the
public download URLs without credentials. All eleven files matched the
build artifacts and local release files byte for byte. On Linux x86-64
we installed the public URLs with uv 0.13.13 on standard CPython 3.11.18,
3.12.16 and 3.13.18. Each interpreter passed `doctor`, the installed
file checks, the [84-series ZTF example](../../../examples/ztf_blocks.py)
and the [long-series and grid checks](../../../scripts/check_timeseries_wheel.py).
One shared consumer lockfile selected the correct wheel on each Python
version. The [build records](../../releases/preview-20261221-b6811fd/builds.json)
identify each [source](https://github.com/BowangLan/rastropy/tree/b6811fd329935f35aeb3ea7221e571f1f678d418),
native job, ZIP archive and public download.

For [J1637+4917 in the first year](../eclipse_grid/README.md), the
Linux x86-64 CPython 3.12 download reproduced the entire
[archived result](../eclipse_grid/j1637.json), including the two
equal peaks on its 6,535,967-period grid and their identical 15-epoch
masks. That comparison uses the earlier Astropy fingerprints.
The separate checks below also run Astropy on the installation host.

## Public install on each platform

The [workflow](../../../.github/workflows/public-wheels.yml) runs on
Linux x86-64, Linux ARM64 and Apple Silicon. The
[installation script](public.sh) compares the public requirements file
with the committed bytes, installs each matching URL without building
from source and checks all 175 files apart from the regenerated RECORD
against a second download of that wheel. The
[verification code](public.py) compares the download digest with the
independently recorded digest. This verifies file identity relative
to the recorded artifacts. It assumes the build and records are trusted.

The pass conditions are fixed before the hosted replay.

- For each Python version, check the runtime, two 4,096-sample
  Gaussian curves, the two 100,009-trial grids and both routes
  of the observed Blocks job. Require the 3,346 original boundaries
  and the two single-epoch delegations among 84 calls.
- On Python 3.12 run stock Astropy in a fresh interpreter without
  importing Rastropy. Run the scoped call separately with the
  installed wheel. Use all unflagged measurements from
  [the same first year](../keller-bls/README.md) and the original
  long-period grid and durations. Require native dispatch, restoration,
  unchanged model and inputs, complete period and fitted field agreement
  by SHA-256, including layouts, decision, winning mask and every
  equally high maximum on that host. Require the published one-step
  score and tied membership from the earlier record.
- Compare the scientific fingerprints between platforms separately.
  The original Astropy binaries can use different rounding on ARM.
  See the [contraction example](../arm_timeseries/README.md).
  A mismatch across processors does not by itself establish a mismatch
  with the installed reference. Do not infer timing or universal
  binary64 equivalence from these checks.

## Check many stars on Linux x86-64

[run.py](run.py) checks an installed wheel against its file contents,
then repeats both ranges for each of the
[33 known binaries](../bls_screen/README.md) and the
[64 Gaia stars](../eclipse_selection/METHOD.md) with their original
photometry. Each completed source adds one row to a new journal.
Check all 97 before reporting a result. The second study ignores
only Astropy's six unwritten entries at a trial without a valid fit
and checks the exact indices of those trials. All applicable
whole-band fallbacks remain part of the run.

This run is for checking answers. For paired measurements use the
[three-way comparison](../bls_screen/REPORT.md) or the
[CSV budget protocol](../eclipse_budget/METHOD.md).
