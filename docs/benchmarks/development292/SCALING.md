# Cost of predicting counts in packed arrays

This secondary diagnostic measures the arithmetic used by the scope.
It leaves out Gammapy's map construction, model management and likelihood
evaluation. Use the full tutorial to assess user-visible performance.

[scaling.py](scaling.py) executes statements 0 through 63 of the same
verified script, ending at the joint fit. It reads predicted signals
and nominal backgrounds from all four fitted observations. It repeats the
observation and energy axes periodically, truncating the last block.
These are deliberately repeated public values for a memory and throughput
test. The extra rows are neither new observations nor a higher-resolution
measurement of the same sky.

| Batch | Observations × bins | Values per prediction | Calls per sample |
|---|---:|---:|---:|
| Medium | 32 × 32 | 1,024 | 16,384 |
| Large | 128 × 128 | 16,384 | 2,048 |
| Super | 1,024 × 1,024 | 1,048,576 | 16 |

Both implementations receive prepacked arrays at anchor one and cycle
through eight positive normalizations. NumPy broadcasts row scales into
one new output allocation, adds positive zero and fills the second half
with expected counts. Rust also returns one packed output and includes
its input guards and owned copies. Compare every output byte for all
eight norms at every size, then recheck input digests after each sample.
Include the call, allocation and disposal of outputs in the timed loop.

Use a single pinned CPU and one thread per numerical runtime, after the
untimed qualification processes exit. Record wall and CPU nanoseconds.
Exclude one complete warm-up triplet and keep all 12 timed triplets in
the six orders from the [main protocol](METHOD.md), repeated twice.
A and B both use NumPy, C runs Rust. Use the same paired medians, 10,000
resamples of 12 ratios with seed 2922026, percentile intervals and stock
repeat stability rule. Each per-call time is a batch average. Processes
are shared within this diagnostic. Results can be sensitive to allocator
state, caches and host interference. This is not an independent workflow
or a comparison to stock Astropy.

After setting the [trial replay environment](README.md#checking-the-evidence)
and installing the project, run from the repository root.

```sh
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" "$profile/.venv/bin/python" -sB "$study/scaling.py" "$out/packed"
```

## Follow-up on public runners

The first local size test had unstable NumPy repeats. The revised kernel
borrows validated input buffers for the duration of the call under the
GIL and fills both output blocks in one pass. It uses no owned copies of
the three inputs. Keep the same diagnostic and controls. Follow each of
the six new whole-workflow slots with [batches.sh](batches.sh) in a
fresh process, using the same pinned CPU, inputs and release as that slot.

For each size, reduce the 12 timed triplets on each host to the median
of the within-triplet ratios. Report the median of six host estimates
and bootstrap the six host estimates with the same seed, replication
count and decision rules as the full tutorial. Report median per-call
times across hosts after taking the median within each host. Treat
local runs as separate diagnostics. The old and new releases ran at
different times. No direct paired comparison between releases is claimed.
