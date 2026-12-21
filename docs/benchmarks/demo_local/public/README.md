# Did the timing advantage repeat after a fresh install?

We downloaded the two [previews](../../../wheels.md) and ran the
[same offline demo](../README.md) with the Astropy beside each
installation. All **18 downloads** matched their local Astropy
and the corresponding [wheel check](../v2/README.md). CPU speedups
repeated for **8 of 18** builds on Bayesian Blocks and
**12 of 18** on the eclipse search.

[Open the comparison offline](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local/installations.html) by saving
the file and selecting **Fresh install**. Use **Wheel check** for the
same binary on its build machine. Change **CPU time** to **Elapsed**
to compare both clocks. The timing checks are applied separately on
each machine. The two results can differ with hardware and load.

## How many installations were faster?

| Method | Clock | Wheel check | Download | Both | Check only | Download only | Neither |
|---|---|---:|---:|---:|---:|---:|---:|
| Bayesian Blocks | CPU | 8 | 12 | 8 | 0 | 4 | 6 |
| Bayesian Blocks | Elapsed | 8 | 12 | 8 | 0 | 4 | 6 |
| Box least squares | CPU | 12 | 12 | 12 | 0 | 0 | 6 |
| Box least squares | Elapsed | 12 | 12 | 12 | 0 | 0 | 6 |

Each count uses the same 18 combinations of Python, platform and
Astropy edition. The columns show where a speedup passed the
[repeat and interval checks](../METHOD.md). A failed repeat check
leaves the ratio unknown. We keep both measurements even if they disagree.

## Which comparisons held up?

Each number compares Astropy with Rastropy on the **same machine**.
We report the median of eight paired ratios. Noisy means a repeat
control exceeded the allowed range. The [download CSV](results.csv)
and [build CSV](../v2/results.csv) include the actual times and both
repeat intervals, including the noisy runs.

| Platform | Python | Astropy | Blocks at build | Fresh | Eclipse at build | Fresh |
|---|---:|---:|---:|---:|---:|---:|
| [Linux x86-64](demo-7-ubuntu-24.04/3.11.json) | 3.11 | 7.2.4 | 180.8× | 167.8× | 10.78× | 10.51× |
| [Linux x86-64](demo-7-ubuntu-24.04/3.12.json) | 3.12 | 7.2.4 | 238.8× | 151.2× | 15.41× | 10.43× |
| [Linux x86-64](demo-7-ubuntu-24.04/3.13.json) | 3.13 | 7.2.4 | Noisy | 154.6× | 14.68× | 10.82× |
| [Linux x86-64](demo-8-ubuntu-24.04/3.11.json) | 3.11 | 8.0.3 | 216.9× | 166.5× | 15.21× | 10.45× |
| [Linux x86-64](demo-8-ubuntu-24.04/3.12.json) | 3.12 | 8.0.3 | 146.9× | 152.0× | 11.37× | 10.90× |
| [Linux x86-64](demo-8-ubuntu-24.04/3.13.json) | 3.13 | 8.0.3 | Noisy | 154.0× | 14.13× | 10.83× |
| [Linux ARM64](demo-7-ubuntu-24.04-arm/3.11.json) | 3.11 | 7.2.4 | 162.3× | 157.7× | 4.71× | 4.71× |
| [Linux ARM64](demo-7-ubuntu-24.04-arm/3.12.json) | 3.12 | 7.2.4 | Noisy | 171.5× | 4.67× | 4.67× |
| [Linux ARM64](demo-7-ubuntu-24.04-arm/3.13.json) | 3.13 | 7.2.4 | 166.4× | 160.3× | 4.69× | 4.70× |
| [Linux ARM64](demo-8-ubuntu-24.04-arm/3.11.json) | 3.11 | 8.0.3 | 160.5× | 159.6× | 4.70× | 4.69× |
| [Linux ARM64](demo-8-ubuntu-24.04-arm/3.12.json) | 3.12 | 8.0.3 | 173.7× | 174.8× | 4.69× | 4.69× |
| [Linux ARM64](demo-8-ubuntu-24.04-arm/3.13.json) | 3.13 | 8.0.3 | Noisy | 160.3× | 4.70× | 4.69× |
| [Apple Silicon](demo-7-macos-15/3.11.json) | 3.11 | 7.2.4 | Noisy | Noisy | Noisy | Noisy |
| [Apple Silicon](demo-7-macos-15/3.12.json) | 3.12 | 7.2.4 | Noisy | Noisy | Noisy | Noisy |
| [Apple Silicon](demo-7-macos-15/3.13.json) | 3.13 | 7.2.4 | Noisy | Noisy | Noisy | Noisy |
| [Apple Silicon](demo-8-macos-15/3.11.json) | 3.11 | 8.0.3 | Noisy | Noisy | Noisy | Noisy |
| [Apple Silicon](demo-8-macos-15/3.12.json) | 3.12 | 8.0.3 | Noisy | Noisy | Noisy | Noisy |
| [Apple Silicon](demo-8-macos-15/3.13.json) | 3.13 | 8.0.3 | Noisy | Noisy | Noisy | Noisy |

This is a timing check on one known binary with identical inputs.
The eclipse grid covers a window of 8,193 periods around a published
period. It does not estimate how many systems a blind search can find.

## What did a clean install reproduce?

Six [jobs](https://github.com/BowangLan/rastropy/actions/runs/50839543044) each installed
the three Python versions from the public requirements file. The
[workflow](https://github.com/BowangLan/rastropy/blob/b4df5feccf20ed6810a41db49351a9b59db198c6/.github/workflows/installed-demo.yml)
checked the three release manifests against Git, the URL and wheel hash,
and every installed file from the wheel except the installer-rewritten
`RECORD`. The matching native extension and Astropy reference hashes
are in the reports listed in the [index](records.json). Interpreter patch versions may differ.

GitHub canceled the first [macOS job for Astropy 7](https://github.com/BowangLan/rastropy/actions/runs/50839543044/job/156907761516)
in the queue. No runner was assigned and no step started. We requested
another runner for that job alone and kept the other five original
measurements, including all inconclusive results.

Each job ran `doctor --probe` and the demo with acceleration on and off.
With Rust available the two demo calls ran in Rust. With
`RASTROPY_DISABLE_ACCELERATION=1` the diagnostic reported no native
calls. Both demo answers still matched, the demo exited with code 3
and skipped timing, and `demo --check` verified each saved chart and
returned zero. Compare the 33 boundaries, eight periodogram vectors,
winning trial and 11 in-eclipse observations **on the same platform**.
The [rounding check](../README.md) explains why a fitted time may differ
between processor families.

Recheck the public records offline from a checkout with the project
environment installed.

```sh
uv run --locked --no-sync python -m docs.benchmarks.demo_local.installed
uv run --locked --no-sync python -m docs.benchmarks.demo_local.report --check
```
