# An ARM64 eclipse search with three implementations

[Compare the builds](README.md) · [All 84 timings](visits.csv) · [All 12 comparisons](estimates.csv)

Astropy is the unmodified reference. The public preview is the
[earlier wheel](../../releases/timeseries8-20261221-7e4200f/timeseries.txt).
The NEON build uses the [ARM64 window filter](../../../rust/src/bls/unit/arm.rs).
The grid and search settings are identical.

## CPU time

Median seconds for the primary visits. Each row measures the entire BLS
search on an already prepared grid. Downloads, imports, preparation and
verification are excluded.

| Platform | Astropy | Public preview | NEON build | NEON vs. Astropy |
|---|---:|---:|---:|---:|
| Linux ARM64 | 202.757 | 186.503 | 50.151 | 4.04× faster |
| Apple Silicon | 135.675 | 128.970 | 28.298 | Unstable repeats |

Within a pair, divide the first time by the second or subtract the
second from the first. Entries show the median of six paired values
and a 95% bootstrap interval. The repeat test determines whether a
comparison qualifies for interpretation. Unstable estimates remain
in [the CSV](estimates.csv) for audit.

| Platform | First / second | Time ratio | Seconds saved | Result |
|---|---|---:|---:|---|
| Linux ARM64 | Astropy 8.0.3 / NEON build | 4.043 (4.032 to 4.044) | 152.609 (152.102 to 152.671) | Faster |
| Linux ARM64 | Public preview / NEON build | 3.719 (3.711 to 3.724) | 136.358 (135.991 to 136.613) | Faster |
| Linux ARM64 | Astropy 8.0.3 / Public preview | 1.087 (1.083 to 1.089) | 16.306 (15.488 to 16.625) | Faster |
| Apple Silicon | Astropy 8.0.3 / NEON build | — | — | Withheld |
| Apple Silicon | Public preview / NEON build | — | — | Withheld |
| Apple Silicon | Astropy 8.0.3 / Public preview | 1.057 (1.025 to 1.079) | 7.169 (3.315 to 10.164) | Faster |

### Repeat check for cpu time

Each method runs twice per round in fresh processes. Divide its primary
time by its repeat time. The entire 95% interval must land inside
[0.95, 1.05] for **both** methods in the pair. Each other comparison
is decided separately.

| Platform | Method | Repeat ratio | Inside limits |
|---|---|---:|---|
| Linux ARM64 | Astropy 8.0.3 | 1.005 (1.003 to 1.005) | Yes |
| Linux ARM64 | NEON build | 1.000 (1.000 to 1.001) | Yes |
| Linux ARM64 | Public preview | 0.999 (0.996 to 1.008) | Yes |
| Apple Silicon | Astropy 8.0.3 | 1.005 (0.979 to 1.025) | Yes |
| Apple Silicon | NEON build | 1.036 (0.994 to 1.091) | **No** |
| Apple Silicon | Public preview | 1.013 (0.980 to 1.036) | Yes |

## Elapsed time

Median seconds for the primary visits. Each row measures the entire BLS
search on an already prepared grid. Downloads, imports, preparation and
verification are excluded.

| Platform | Astropy | Public preview | NEON build | NEON vs. Astropy |
|---|---:|---:|---:|---:|
| Linux ARM64 | 202.775 | 186.519 | 50.156 | 4.04× faster |
| Apple Silicon | 135.866 | 129.126 | 28.376 | Unstable repeats |

Within a pair, divide the first time by the second or subtract the
second from the first. Entries show the median of six paired values
and a 95% bootstrap interval. The repeat test determines whether a
comparison qualifies for interpretation. Unstable estimates remain
in [the CSV](estimates.csv) for audit.

| Platform | First / second | Time ratio | Seconds saved | Result |
|---|---|---:|---:|---|
| Linux ARM64 | Astropy 8.0.3 / NEON build | 4.043 (4.032 to 4.044) | 152.622 (152.114 to 152.683) | Faster |
| Linux ARM64 | Public preview / NEON build | 3.718 (3.711 to 3.724) | 136.369 (135.999 to 136.625) | Faster |
| Linux ARM64 | Astropy 8.0.3 / Public preview | 1.087 (1.083 to 1.089) | 16.308 (15.489 to 16.629) | Faster |
| Apple Silicon | Astropy 8.0.3 / NEON build | — | — | Withheld |
| Apple Silicon | Public preview / NEON build | — | — | Withheld |
| Apple Silicon | Astropy 8.0.3 / Public preview | 1.057 (1.025 to 1.080) | 7.174 (3.251 to 10.237) | Faster |

### Repeat check for elapsed time

Each method runs twice per round in fresh processes. Divide its primary
time by its repeat time. The entire 95% interval must land inside
[0.95, 1.05] for **both** methods in the pair. Each other comparison
is decided separately.

| Platform | Method | Repeat ratio | Inside limits |
|---|---|---:|---|
| Linux ARM64 | Astropy 8.0.3 | 1.005 (1.003 to 1.005) | Yes |
| Linux ARM64 | NEON build | 1.000 (1.000 to 1.001) | Yes |
| Linux ARM64 | Public preview | 0.999 (0.996 to 1.008) | Yes |
| Apple Silicon | Astropy 8.0.3 | 1.005 (0.978 to 1.025) | Yes |
| Apple Silicon | NEON build | 1.037 (0.996 to 1.091) | **No** |
| Apple Silicon | Public preview | 1.012 (0.980 to 1.037) | Yes |

## Process memory

The process high-water mark in MiB includes imports and setup.
Read it immediately after the search. These values describe the six
primary visits per method. A fresh process also runs each repeat.

| Platform | Method | Median | Maximum |
|---|---|---:|---:|
| Linux ARM64 | Astropy 8.0.3 | 519.88 | 521.00 |
| Linux ARM64 | Public preview | 581.48 | 582.55 |
| Linux ARM64 | NEON build | 581.51 | 584.76 |
| Apple Silicon | Astropy 8.0.3 | 532.28 | 534.34 |
| Apple Silicon | Public preview | 618.38 | 623.83 |
| Apple Silicon | NEON build | 617.10 | 617.97 |

## Did the answer change?

Every one of the 84 visits used 837 ZTF measurements, 6,535,967 trial
periods and 13 durations. All returned fields, membership masks and peak
indices matched the local Astropy result. They also reproduced the
[previous results](../astropy8_cost/REPORT.md) for each platform.
The inputs and bindings survived the calls, with no warnings. The
Rust visits each dispatched once to one native worker.

| Zero-based index | Period in days | Frequency steps from Table 1 | Inside eclipse |
|---:|---:|---:|---:|
| 974,220 | 0.042707720702 | 1.222 | 15 |
| 974,221 | 0.042707695586 | 0.222 | 15 |

Both peaks had exactly equal power and selected the same 15 observations.
The first peak misses the one-step cutoff despite the matching answer
from Astropy. The adjacent peak passes. We keep the first maximum.
The two ARM64 hosts agreed with each other. Compared with the earlier
x86-64 result, the `transit_time` array hash differs. Timing comparisons
stay on the same host.

### Differential tests before timing

Each row covers one Astropy binary and one objective. A grid containing
any undefined period must delegate. The valid subgrid is checked again.
Defined counts include that subgrid. No-fit slots are never compared
as numerical predictions. Both Astropy versions used the NEON code.
Only the Astropy 8 likelihood call was timed.

| Platform | Astropy | Objective | Grids | Defined periods | No fit | Delegated grids |
|---|---|---|---:|---:|---:|---:|
| Linux ARM64 | 7.2.4 | likelihood | 8,192 | 168,064 | 4,744 | 364 |
| Linux ARM64 | 7.2.4 | snr | 8,192 | 168,064 | 4,744 | 364 |
| Linux ARM64 | 8.0.3 | likelihood | 8,192 | 168,064 | 4,744 | 364 |
| Linux ARM64 | 8.0.3 | snr | 8,192 | 168,064 | 4,744 | 364 |
| Apple Silicon | 7.2.4 | likelihood | 8,192 | 168,064 | 4,744 | 364 |
| Apple Silicon | 7.2.4 | snr | 8,192 | 168,064 | 4,744 | 364 |
| Apple Silicon | 8.0.3 | likelihood | 8,192 | 168,064 | 4,744 | 364 |
| Apple Silicon | 8.0.3 | snr | 8,192 | 168,064 | 4,744 | 364 |

## Where the numbers came from

[Measured source](https://github.com/BowangLan/rastropy/tree/6d8a25ef2e84129b116ddec75e820c4e47de8886) · [Workflow run](https://github.com/BowangLan/rastropy/actions/runs/50739137288) · [Download fingerprints](downloads.json) · [Plan](METHOD.md)

CPython 3.12.16, NumPy 2.5.5, Astropy 8.0.3. Linux used one pinned
logical CPU. macOS allowed the scheduler to move the process.
Versions and build hashes are recorded in each journal header.
Both Rastropy wheels report the same package version.
Their wheel and extension digests distinguish them.

### Linux ARM64

CPU implementer 0x41 / CPU architecture 8 / CPU variant 0x0 / CPU part 0xd49 / CPU revision 0 · Kernel 7.0.0-1020-azure · [Native job](https://github.com/BowangLan/rastropy/actions/runs/50739137288/job/156570060694)

[Astropy 7 check](arm/api7.json) · [Astropy 8 check](arm/api8.json) · [42 visits](arm/journal.jsonl)

Measured from 2026-12-21T06:30:24.790400+00:00 through 2026-12-21T08:13:55.553045+00:00.

### Apple Silicon

Apple M1 (Virtual) · Kernel 24.6.0 · [Native job](https://github.com/BowangLan/rastropy/actions/runs/50739137288/job/156570060393)

[Astropy 7 check](apple/api7.json) · [Astropy 8 check](apple/api8.json) · [42 visits](apple/journal.jsonl)

Measured from 2026-12-21T06:13:53.873768+00:00 through 2026-12-21T07:23:26.760673+00:00.

## Interpretation

One unscored warm-up round and six scored rounds put each arm once in
each position and each ordered pair once in neighboring positions in
the scored rounds. The 10,000 matched resamples use seed 4172026.
The very small number of rounds limits interval resolution. A stable
ratio above 1.05 needs a lower endpoint above 1 to count as a gain.
A stable ratio below 0.95 needs an upper endpoint below 1 to count
as a loss. Other stable comparisons are inconclusive.

This test covers one prepared, unweighted likelihood search on two
hosted machines. Performance on weighted inputs, other chips, whole
surveys and the Astropy 7 build remains a separate question. The
[arithmetic proof](PROOF.md) concerns rejection of windows. The
end-to-end comparisons establish empirical agreement on these inputs.
See [the original data and credits](../keller-bls/README.md).
