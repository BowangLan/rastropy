# What did Rastropy accelerate in a real script?

[Example](../../../examples/ztf_blocks.py) ·
[Input and credits](../keller_sample/METHOD.md) ·
[Using the profiler](../../profile.md) ·
[Raw clocks and checksums](report.json) ·
[Download the report](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/adoption/compare.html)

The script reads **20,879 public ZTF observations** of 33 published
eclipsing binaries. It groups them by target and filter, fits Bayesian
Blocks to each series and writes the edges to a new CSV. There is no
variability cut. Each pass calls the same public Astropy function
84 times. The script contains no Rastropy imports.

![Median process time was 4.129 s on Astropy, 0.855 s with the suggested scope and 4.080 s on a second Astropy run. The control interval was too wide for a stable speedup claim.](comparison.svg)

**The benchmark withheld a speedup claim.** The median ratio of the
two stock times was 1.005. Its 95% paired bootstrap interval was
0.919–1.071, outside our required 0.95–1.05 range. The chart shows
the observed process medians. It would be unsafe to promise that
ratio on another run. This demonstration uses a shared virtual CPU.

## What ran?

The initial profile suggested `bayesian-blocks`. The candidate warmup
recorded 82 Rust fits and two Astropy calls. Each of those two light
curves had only a single observation. The reference returns only its
timestamp. The [test](../../../tests/test_profile_script.py) checks
this split and the saved CSV. Scored processes run without tracing.

All 40 executions returned the same stdout, empty stderr and one
105,063-byte CSV containing 3,346 edge values. Its SHA-256 is
`bb853c2ed13e8c9339792169587155ec4d94691a09205668322fc47988a6a6ff`.
The report checks the path and file digest together. It also checks
the original script file and the absolute input file before and
after timing.

The fits assume independent Gaussian magnitude errors within each
filter. Boundaries describe a piecewise constant fit. No eclipse
periods or detections are inferred in this example. The
[full-grid search](../eclipse_grid/README.md) addresses a different
question on the same survey.

## Reproduce the steps

The installed command used a release build from the checkout,
CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4 on Linux x86-64.
The run was pinned to logical CPU 1. Choose an available CPU.
The result directory must be new.

```sh
uv sync --locked --python 3.12.16 --extra timeseries \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
taskset -c 1 .venv/bin/rastropy profile --compare example-report --rounds 12 \
  "$PWD/examples/ztf_blocks.py" "$PWD/docs/benchmarks/keller_sample/epochs.csv" edges.csv
uv run --locked --no-sync python -m rastropy.benchmark --check example-report
```

One untimed profile and three warmups precede two balanced sets of
six rounds. Every round launches three processes in a different order.
The charts use wall time from spawn to exit. This includes Python and
imports. The separately profiled times include instrumentation and
can overlap between functions. Use them only for locating work.

The [verification rules](../../script-benchmark.md#what-is-verified)
cover observable results in each fresh working directory. They cannot
establish equivalence for unseen inputs, intermediate states or side
effects outside the directory. Recheck the archived files without
running the example using the following command.

```sh
uv run --locked --no-sync python -m rastropy.benchmark --check docs/benchmarks/adoption
```
