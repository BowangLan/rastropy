# Do both public previews reproduce Astropy?

**Yes, on all 18 fresh installations in this check.** Both editions
ran the ZTF and WISE Bayesian Blocks searches. On Python 3.12 we
also ran two complete eclipse grids on each of the three platforms
with each edition. Each result matched the Astropy installed in that
environment. Moving between machines can change results with either
library. These runs checked correctness without measuring speed.

## Find the record for your installation

Follow a Python version for the individual inputs, outputs and dispatch
counts. The system links open the installation logs. The final column
is the start of the SHA-256 of the WISE candidate file in all three
Python environments in that row.

| Astropy | System | CPython 3.11 | 3.12 | 3.13 | WISE CSV |
|---|---|---|---|---|---|
| 7.2.4 | [Linux x86-64](https://github.com/BowangLan/rastropy/actions/runs/50770878894/job/156672991026) | [3.11.18](downloads/7/x86311.json) | [3.12.3](downloads/7/x86312.json) | [3.13.18](downloads/7/x86313.json) | `23c4e2f06909` |
| 7.2.4 | [Linux ARM64](https://github.com/BowangLan/rastropy/actions/runs/50770878894/job/156672991238) | [3.11.18](downloads/7/arm311.json) | [3.12.3](downloads/7/arm312.json) | [3.13.18](downloads/7/arm313.json) | `47eb5b59de03` |
| 7.2.4 | [Apple Silicon](https://github.com/BowangLan/rastropy/actions/runs/50770878894/job/156672991239) | [3.11.9](downloads/7/apple311.json) | [3.12.10](downloads/7/apple312.json) | [3.13.17](downloads/7/apple313.json) | `3c687ebf5c70` |
| 8.0.3 | [Linux x86-64](https://github.com/BowangLan/rastropy/actions/runs/50770878894/job/156672990653) | [3.11.18](downloads/8/x86311.json) | [3.12.3](downloads/8/x86312.json) | [3.13.18](downloads/8/x86313.json) | `23c4e2f06909` |
| 8.0.3 | [Linux ARM64](https://github.com/BowangLan/rastropy/actions/runs/50770878894/job/156672991005) | [3.11.18](downloads/8/arm311.json) | [3.12.3](downloads/8/arm312.json) | [3.13.18](downloads/8/arm313.json) | `47eb5b59de03` |
| 8.0.3 | [Apple Silicon](https://github.com/BowangLan/rastropy/actions/runs/50770878894/job/156672991003) | [3.11.9](downloads/8/apple311.json) | [3.12.10](downloads/8/apple312.json) | [3.13.17](downloads/8/apple313.json) | `3c687ebf5c70` |

[Download the summary CSV](downloads.csv) ·
[Check the installed binary](README.md) · [Install with uv](../../wheels.md)

## Which results travel across machines?

**Bayesian Blocks on ZTF.** The [example script](../../../examples/ztf_blocks.py)
wrote the same boundaries on all 84 light curves. The profile recorded
82 Rust calls and two calls handled by Astropy. Keeping those two
fallbacks in the comparison checks the script as a user runs it.

**Bayesian Blocks on WISE.** Each installation started from the same
317,755 exposures, selected 144,188 good rows and made 11,076 visits
for 823 sources. All 1,610 fits gave the same 13,349 boundaries across
all hosts. Within each installation, Astropy, the direct Rust import
and the acceleration scope also agreed on the baseline summaries,
predictions and CSV bytes.

The prepared fluxes and output files differed across systems. Even
the **same** Astropy 8 preview wheel on Linux x86-64 Python 3.11 gave
`47eb5b59…` in its [build job](8/x86311-science.json) and `23c4e2f0…`
in its [download job](downloads/8/x86311.json). These correspond to
the two previously reproduced
[NumPy conversions](../infrared_survey/README.md#why-can-a-replay-differ-on-another-computer).
The complete [comparison](downloads.py) checks those two exact results
and treats any other change as a failure. The earlier jobs did not
record which CPU instructions NumPy selected. A matching wheel hash
alone cannot guarantee an identical science file.

In a [follow-up with saved inputs](../wise_platform/README.md),
substituting either archived conversion reproduced the corresponding
file on all three platforms. Stock Astropy also reproduced the third
file using the saved Apple conversion. All 238 candidates kept their
rank. We cannot infer the earlier jobs' active instructions from this
experiment.

**Box least squares on ZTF J1637+4917.** We used the reported
uncertainties, depth signal-to-noise and all 897 observations. The
short and long grids contain 1,820,011 and 10,920,062
periods. The same 57 and 16 measurements
fell in the winning short and long windows respectively on every host.
The long grid won at **0.042707752997 days**.
This is 4.19 frequency steps from the published period and
misses the one-step criterion. Changing weights and the observing
interval changes the scientific question. See the
[first-year search](../keller-bls/README.md) with 837 observations
and the [equal-weight search](../keller_sample/README.md) with 897.

On each host, stock and scoped calls matched across every returned
array. Both ARM64 systems also agreed with each other. Comparing x86
with ARM, the trial periods and best durations agreed. Power, depth,
depth uncertainty, depth SNR, log likelihood and center time each
differed somewhere in both grids. The winning short center differed
by 1.7e-18
days. The long winner and the first-maximum decisions were identical.
The [trial-by-trial comparison](PHASE.md) traces 449 other changed
masks to the choice of phase bin. Inspect the individual exposures
in the [interactive diagram](compare.html).

## Reproduce or audit

The [six jobs](https://github.com/BowangLan/rastropy/actions/runs/50770878894) ran the
[download script](https://github.com/BowangLan/rastropy/blob/8d09f709452e9870aaeea016a94c4ec5b4695a87/docs/benchmarks/doctor_check/download.sh)
in new uv environments. Each checked the public URL, downloaded wheel
and installed files except the installer-written `RECORD`, both
binary fingerprints and the enabled and disabled probes. The
[inventory](downloads/index.json) binds the jobs to their archived
reports and the file hashes printed by each worker.

From the locked checkout, check the reports and regenerate the tables
offline. See the [live replay instructions](README.md#recheck-the-evidence)
to rerun the calculations. Rechecking hashes and invariants cannot
establish equivalence outside these calls.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.doctor_check.downloads --check
uv run --locked --no-sync python -m pytest -q tests/test_verified_preview_downloads.py
```
