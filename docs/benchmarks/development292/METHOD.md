# H.E.S.S. spectral analysis measurement plan

Run all 107 statements of the [Gammapy spectral analysis tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
with observations 23523, 23526, 23559 and 23592 from the
[H.E.S.S. public test release](https://arxiv.org/abs/1810.04516).
[inputs.json](inputs.json) fixes the script, both index files and four
observations by SHA-256. Only those inputs are downloaded. Use them under
the terms of the [release](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/).
The tutorial is trusted executable Python. A local dry run is for debugging
only. The following rules apply to the subsequent six public runner jobs.

## Protocol

Each slot runs a complete warm-up triplet and a timed triplet in the same
order. ABC, BCA, CAB, CBA, ACB and BAC cover the six permutations. A and
B are independent stock processes without Rastropy imports. C uses the
new sensitivity scope and records dispatch counts within the timing.
No other scope is selected. Every process starts in an empty directory.
A slot shares one release wheel, host, CPU affinity, locked uv environment
and thread limits. Systems can differ between slots. The fit solver, WStat,
root search and energy binning are Gammapy's. Every process runs with
automatic Astropy downloads off and the Matplotlib Agg backend.

Time the original statements individually with monotonic wall and process
CPU clocks. Sum all 107 intervals and both scope edges for the primary
endpoint. Statements 71 and 104, indexed from zero, are the two flux-point
estimates. Report their sum and the rest separately as diagnostics.
Exclude startup, imports used to prepare each interpreter, input verification,
compilation, interstatement observations, final image rendering and file
verification. Include file creation and reading by the script. Peak RSS
is the high-water mark of the complete worker in KiB.

Within each slot require matching selected values, types, array bytes,
layout and recorded aliases at 19 checkpoints, joint and stacked fit
statistics, success flags, stdout and stderr digests, warnings, eight
rendered figures, and normalized products across all six processes.
Check all FITS HDU checksums, data blocks and cards and the YAML checksum.
Exclude creation dates, checksum timestamps and dependent checksum values
from product equality. Store raw file hashes. Exclude generated names and
volatile metadata from the checkpoint projection. The [observer](capture.py)
uses the earlier [Crab study](../development255/REPORT.md) projection.
Require positive Rust dispatch in every C run and restored method bindings.
Keep failures visible. Do not remove slow trials or replace an individual
slot after examining its speed.

Compute the median of six within-host A/C ratios. Use 10,000 paired
bootstrap draws with replacement and percentile endpoints 2.5 and 97.5,
NumPy default_rng seed 2922026. The A/B interval must lie inside
[0.95, 1.05] to classify the controls as stable. A median above 1.05
with lower endpoint above 1 supports a directional gain. A median below
0.95 with upper endpoint below 1 supports a regression. Require stable
controls and agreement for a confirmed result. The engineering target
requires the full workflow's lower endpoint to reach 100 and all parity
requirements to hold. Six slots give limited precision. This measurement
adds no new project to the ten-project mix.

## Reproduction

Use a clean checkout on Linux x86-64 with uv, Rust, a C toolchain, unzip
and curl. Give each slot a separate checkout or run slots sequentially.
From the repository root, run the following for slot zero, then repeat
for slots one to five with distinct output directories.

```sh
bash docs/benchmarks/development292/measure.sh 0 /tmp/rastropy-crab-0
```

Set `CRAB_INPUTS` to an absolute directory to reuse verified downloads.
The driver creates `measurements.json` containing warm and timed records,
source digests, wheel identity, environment and CPU. A failed execution
can leave partial records in `raw/`. The [workflow](../../../.github/workflows/crab-sensitivity.yml)
launches the six jobs and archives the records.
