# Astropy 8 and Rastropy on your platform

How much time can you save by changing the code around an existing
Astropy call? We used the [public preview for Astropy 8.0.3](../../wheels.md#use-astropy-803)
on two searches. Both programs kept their original Astropy imports.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="CPU time with Astropy 8 and Rastropy. Linux x86-64 took 165.1 and 12.4 seconds for the eclipse search. Linux ARM64 took 201.8 and 185.2 seconds. On Apple Silicon the repeats were unstable. The whole infrared search was 4.32×, 5.05× and 3.87× faster respectively.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/astropy8_cost/compare.html)
and open it locally to switch between CPU and elapsed time, isolate
the fit or inspect any round. See the [full report](REPORT.md) for
intervals, memory, independent repeats and numerical agreement.

## What did the times include?

| Same inputs and output on each host | Astropy | Rastropy |
|---|---|---|
| [ZTF white dwarf J1637+4917](../keller-bls/README.md) | `model.power` on 6,535,967 periods, first maximum and eclipse mask | Same work inside `rt.accelerate_transit_search(workers=1)` |
| [Infrared flare hosts](../infrared_survey/README.md) | Read 317,755 exposures from FITS, prepare visits, fit both bands and write the CSV | Same job with `rt.accelerate_bayesian_blocks()` around the fits |

The [worker](worker.py) includes scope entry and exit. The eclipse
timer starts with the periods and model in memory. The infrared timer
includes local I/O. Neither timer includes installation, imports, remote
queries or the additional checks.

- **Eclipses.** For this one grid, the x86-64 preview can reject
  uncompetitive windows before calculating every score. The published
  ARM64 preview uses the scalar scorer. On Linux ARM64, we saved a
  median 16.61 CPU seconds per search. The Apple Astropy repeat fell
  outside our tolerance. The [new ARM64 study](../arm_bls/METHOD.md)
  compares a different Rust implementation against both originals.
- **Infrared.** The 1,610 calls to Bayesian Blocks alone ran 64.29× faster
  on Linux x86-64 and 68.33× faster on Linux ARM64. The whole program
  saved about 0.72 and 1.25 CPU seconds respectively. The Apple fit
  timer failed the repeat check. The full Apple job passed for CPU time
  only. In particular, 3.87× is a CPU ratio.

## How much agreement was observed?

Each implementation found the same two equal eclipse peaks and the same
15 selected observations. The first peak missed the published period
by 1.22 grid steps. The other peak lay 0.22 steps away. We use the
[original one-step criterion](../eclipse_grid/METHOD.md) on the first peak.

The [nine public installation checks](REPORT.md#downloads-and-provenance)
covered three Python versions and three platforms. All 13,349 boundaries
and the same 238 leads agreed. On each installation the accelerated CSV
matched the local Astropy CSV exactly. Across installations **only scores
differed** in these CSVs, by at most 1.06 × 10⁻¹² on up to 77 of the 823
rows. The earlier [magnitude conversion check](../infrared_survey/README.md#why-can-a-replay-differ-on-another-computer)
explains why inputs prepared from the same file can vary in the low bits.
The [wheel checks](../astropy8_replay/README.md) cover more inputs for
correctness. Only CPython 3.12.16 supplied timings here.

These are empirical checks on the specified workloads and machines. A
valid speed estimate for one process, CPU and input gives no lower bound
for a different environment. The two searches cannot measure the share of
astronomers who would see a speedup.

## Check or repeat the comparison

Use a full clone with the measured commit in its history. From the
repository root, the following commands verify the records and regenerate
the tables in memory without downloading survey data or running timers.

```sh
uv sync --locked --python 3.12
uv run --locked --no-sync python -B -m docs.benchmarks.astropy8_cost.charts --check --git
uv run --locked --no-sync pytest -q tests/test_astropy8_cost{,_results}.py
```

[The verifier](verify.py) checks the archived wheel receipts and input
hashes, visit order, process identity, timing components, matching
results and repeat controls. The archive contains [216 visits](visits.csv)
including warm-ups. See [all estimates](estimates.csv) and use the
decision column before quoting a ratio. We checked each of the 30
archived outputs against the [job checksums](downloads.json) before
computing the summaries. Hash agreement checks recorded observations.
A new calculation tests the code on a fresh host.

To repeat the original experiment use a clean checkout of
[the measured revision](https://github.com/BowangLan/rastropy/tree/bbc9e4f602ef00c17d73f287f457ffd6c625b9e0)
on a supported host with uv, Bash, curl and network access. Reserve
one CPU and allow several hours. This creates a new output directory
outside the repository.

```sh
out=$(mktemp -d)
bash docs/benchmarks/astropy8_cost/measure.sh "$out/run"
```

Use `--install-only` after the output path to stop before timing.
The [plan](METHOD.md), [workflow](../../../.github/workflows/astropy8-cost.yml)
and [recorded run](https://github.com/BowangLan/rastropy/actions/runs/50726042084)
describe the environment and the limits of the comparison. See the
[ZTF credits](../keller-bls/README.md) and [WISE and NEOWISE credits](../infrared_survey/METHOD.md#data-credit).
