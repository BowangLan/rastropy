# Identify a Rastropy preview

Run `rastropy doctor --probe` in the environment you use for analysis.
Find your **native SHA-256 prefix** below, then follow it to compare
the entire 64-digit `enabled.native_sha256`. The wheel digest covers
the whole package. Two wheels can report the same version yet contain
different code. Record both digests, the CPU and your lockfile.

See the [18 fresh installations](DOWNLOADS.md) for results with
the public downloads, including three different WISE candidate files
and a full-grid check of both eclipse searches on Python 3.12.

The [five offline tests](../../profile.md#verify-the-installed-build)
compare Astropy results and binding restoration. A normal installation
uses Rust for measured data, a likelihood grid and a weighted SNR grid.
Astropy handles ten events and seven trial periods. Each build job also
set `RASTROPY_DISABLE_ACCELERATION=1` and required zero native calls,
matching results and CLI status 3. These probes check the two time-series
paths. They cannot qualify all Astropy calls on your computer.

## Full preview with Astropy 7.2.4

[Install](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2) · [All hashes](../../releases/preview-20261221-c4cadf2/builds.json) · [Checksums](../../releases/preview-20261221-c4cadf2/SHA256SUMS) · [Requirements](../../releases/preview-20261221-c4cadf2/timeseries.txt)

| CPython | System | Native SHA-256 prefix | Tests | Equal | Weighted |
|---|---|---|---:|---:|---:|
| 3.11 | Linux x86-64 | [`080c573aa0b8bfac`](7/x86311.json) | [2,355](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640616144) | 168,068 | 168,161 |
| 3.11 | Linux ARM64 | [`758012847e5465b0`](7/arm311.json) | [1,586](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640615954) | 168,064 | 168,159 |
| 3.11 | Apple Silicon | [`7649e0cad70b7794`](7/apple311.json) | [1,586](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640615634) | 168,064 | 168,172 |
| 3.12 | Linux x86-64 | [`9d33847d5946044f`](7/x86312.json) | [2,355](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640615857) | 168,068 | 168,161 |
| 3.12 | Linux ARM64 | [`24f8195daeecfa9f`](7/arm312.json) | [1,586](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640615963) | 168,064 | 168,159 |
| 3.12 | Apple Silicon | [`627eaa8755348239`](7/apple312.json) | [1,586](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640615838) | 168,064 | 168,172 |
| 3.13 | Linux x86-64 | [`c7126a21dc50ca13`](7/x86313.json) | [2,355](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640615879) | 168,068 | 168,162 |
| 3.13 | Linux ARM64 | [`5939627cea22e5d0`](7/arm313.json) | [1,586](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640615976) | 168,064 | 168,159 |
| 3.13 | Apple Silicon | [`f74d0ad96d253a85`](7/apple313.json) | [1,586](https://github.com/BowangLan/rastropy/actions/runs/50761153304/job/156640616029) | 168,064 | 168,172 |

## Time-series preview with Astropy 8.0.3

[Install](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-c4cadf2) · [All hashes](../../releases/timeseries8-20261221-c4cadf2/builds.json) · [Checksums](../../releases/timeseries8-20261221-c4cadf2/SHA256SUMS) · [Requirements](../../releases/timeseries8-20261221-c4cadf2/timeseries.txt)

| CPython | System | Native SHA-256 prefix | Tests | Equal | Weighted |
|---|---|---|---:|---:|---:|
| 3.11 | Linux x86-64 | [`8df036724648d052`](8/x86311.json) | [2,298](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723371) | 168,068 | 168,162 |
| 3.11 | Linux ARM64 | [`2ac747236c24f1bc`](8/arm311.json) | [1,605](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723618) | 168,064 | 168,159 |
| 3.11 | Apple Silicon | [`596e4847ac84be79`](8/apple311.json) | [1,605](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723462) | 168,064 | 168,172 |
| 3.12 | Linux x86-64 | [`b6041c69874fa4f4`](8/x86312.json) | [2,298](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723237) | 168,068 | 168,161 |
| 3.12 | Linux ARM64 | [`d1f58f10da6a0493`](8/arm312.json) | [1,605](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723545) | 168,064 | 168,159 |
| 3.12 | Apple Silicon | [`f3ed94aeab725223`](8/apple312.json) | [1,605](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723426) | 168,064 | 168,172 |
| 3.13 | Linux x86-64 | [`74592c9a0d7568f4`](8/x86313.json) | [2,298](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640722857) | 168,068 | 168,161 |
| 3.13 | Linux ARM64 | [`396ad5b3533a3948`](8/arm313.json) | [1,605](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723217) | 168,064 | 168,159 |
| 3.13 | Apple Silicon | [`a245dda66bc1dfcb`](8/apple313.json) | [1,605](https://github.com/BowangLan/rastropy/actions/runs/50761181366/job/156640723247) | 168,064 | 168,172 |

## What the numbers mean

**Tests** counts passing tests in the installed wheel job. Cases
vary by architecture and edition. Each job also ran 8,192 randomized
grids with equal weights and 8,192 with nonuniform or non-unit weights.
**Equal** and **Weighted** count the periods with a defined fit out of
172,808 per set. These counts apply separately to likelihood and depth
SNR, which share the inputs. The processors and numerical libraries can
produce different fixtures at a boundary even from the same seed.

The [grid checks](../../../scripts/check_preview_routes.py) compare
all seven fitted arrays byte for byte with the local Astropy C
implementation on defined periods. A missing fit requires rejecting
the **whole** native call. When the grid also contains defined periods,
the checker makes another call on those periods to compare them.
The JSON records distinguish missing periods (`no_fit`) from rejected
grids (`delegated`). The counts are finite observations, with no
frequency or speed inference for a user's data.

## Recheck the evidence

The [workflow](../../../.github/workflows/preview-wheels.yml) built
the [pinned source](https://github.com/BowangLan/rastropy/tree/c4cadf29df8933ca400925d7597bca636fa50e4f)
on each host. [Preparation](prepare.py) checks the archived job
files, their digests, the contents and `RECORD` of each wheel, the
source distribution, platform tags and the digest printed by
`doctor`. The public requirements and checksum files were generated
from those records. We downloaded all 24 release assets again,
including 18 wheels. All bytes agreed. The new releases leave
[earlier builds](../../wheels.md#reproduce-the-earlier-97-star-replay)
available. The full preview predates the
[mean restoration change](../../default-mean.md#declining-a-late-invalid-value).

From a checkout with the [locked environment](../../../README.md#install-with-uv),
check the published manifests and tables offline.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.doctor_check.catalog
uv run --locked --no-sync python -B -m docs.benchmarks.doctor_check.records --check
uv run --locked --no-sync python -m pytest -q tests/test_verified_preview_downloads.py
```

To check the public distribution on a supported host, give each edition a
new directory. Allow time and memory for both full period grids. The
script installs all three Python versions and validates installed bytes.
It compares Bayesian Blocks on 84 ZTF series and on 823 WISE sources.
On Python 3.12 it also runs [two complete ZTF grids](eclipses.py)
with `objective="snr"` and the reported errors of J1637+4917.
Separate processes run stock Astropy and the one-worker scope. Checks
cover all returned arrays, the first peak, ties, membership, dispatch
and unchanged input and binding state. The 897 observations in
[epochs.csv](../keller_sample/epochs.csv) cover a longer window than
the 837-point [first-year study](../keller-bls/README.md). There is no
timing comparison in this check.

```sh
mkdir -p benchmark-results
bash docs/benchmarks/doctor_check/download.sh 7 benchmark-results/check-7
bash docs/benchmarks/doctor_check/download.sh 8 benchmark-results/check-8
```
