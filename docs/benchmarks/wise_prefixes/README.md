# Which change speeds up a WISE alert replay?

With the same batched review code, switching one import reduced
the time for **8,989 decisions from 9.113 to 0.364 CPU seconds**.
The median paired speedup was **25.43×** (95% interval 25.10–25.70×).
All four programs flagged **1,181 visits on 237 sources**. Their
decision files matched byte for byte.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="Astropy versus Rastropy for the same WISE visits. Individual review fell from 9.434 to 0.654 CPU seconds, 14.44× faster. Batched review fell from 9.113 to 0.364 CPU seconds, 25.43× faster.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_prefixes/compare.html)
and open it locally. Switch between CPU time and elapsed time, compare
any of the five changes or inspect all 16 rounds including the repeats.
[Full results](REPORT.md) · [Timing rows](timings.csv) · [Estimates](costs.json)

## What changes in the code?

For the **25.43×** comparison, both programs call the same
[Python code](../../../examples/wise_prefixes.py). Rust handles the
17,978 Bayesian Blocks fits. Every fit uses only the visits before
the one under review. The decision needs both infrared bands to
brighten. Changing the solver preserved all 81,398 boundary values,
the fitted baselines, masks, individual flags and joint decisions.

```diff
-from astropy.stats import bayesian_blocks
+from rastropy.stats import bayesian_blocks
```

**Batching** is a second change. The [original program](../../../examples/wise_history.py)
builds the baseline for one visit at a time. The batched version
packs several histories into arrays, groups earlier flux measurements
by their fitted blocks and checks the results in the original order.
It still refits both bands before every decision. The [domain and
equivalence argument](PARITY.md) explain when the two reviews agree.

| Change to the full replay | Before | After | Paired CPU ratio |
|---|---:|---:|---:|
| Use Rust with batched review | 9.113 s | 0.364 s | **25.43×** |
| Use Rust with individual review | 9.434 s | 0.654 s | **14.44×** |
| Batch the review with Astropy | 9.434 s | 9.113 s | 1.03×, inconclusive |
| Batch the review with Rastropy | 0.654 s | 0.364 s | **1.80×** |
| Use Rust and batch the review | 9.434 s | 0.364 s | **26.16×** |

Why does batching matter more with Rastropy? Fitting with Astropy
took about nine seconds either way. With Rastropy it took about
150 ms. The review step then dominated, and batching reduced it
from **492 ms to 200 ms**. Batching with Astropy also cut review
time, but the full replay missed the study’s 5% threshold.

The comparison starts with [prepared WISE visits](../wise_history/METHOD.md)
from 582 catalog hosts and 582 nearby field sources. It includes
validation, fitting, review and writing the CSV. The highest process
peaks across batched programs and their repeats were 89.33 MiB with
Astropy and 97.45 MiB with Rastropy. Loading and grouping exposures
take additional time. These results describe throughput on one host.
They cannot estimate latency for an incoming alert or the cost of
a complete survey.

## Do the alerts find more flares?

All four implementations make the same decisions. Changing the
[scientific baseline](../wise_history/README.md#does-the-baseline-matter)
or [which alerts are sent for review](../wise_notice/README.md)
does change the results. Of these 1,181 alerts, 1,180 were on
catalog hosts. The remaining alert came from one field source.
Neither group establishes the false alarm rate in a live stream.

## Check the answers

Run these commands from a [built checkout](../../guide/setup.md).
Each writes a new decision file. The comparison loop produces no
output on agreement.

```sh
d=$(mktemp -d)
uv run --locked --no-sync python -m examples.wise_history --paired "$d/stock.csv"
uv run --locked --no-sync python -m examples.wise_history --paired --rust "$d/rust.csv"
uv run --locked --no-sync python -m examples.wise_prefixes "$d/batch.csv"
uv run --locked --no-sync python -m examples.wise_prefixes --rust "$d/both.csv"
for f in "$d"/*.csv; do
  cmp docs/benchmarks/wise_history/evidence/astropy.csv "$f"
done
```

The [measurement plan](METHOD.md) specifies the eight process
assignments, order, clocks, controls and criteria. See also the
[earlier setup failure](ATTEMPTS.md). The 16 rounds here used a
different machine from the [previous replay](../wise_history/README.md).
All five comparisons in this chart use only the new measurements.

```sh
uv run --locked --no-sync python -m docs.benchmarks.wise_prefixes.charts --check --git
uv run --locked --no-sync python -m pytest -q tests/test_wise_prefix*.py
```

Omit `--git` in a shallow checkout. The [verifier](verify.py)
checks the [journal](journal.jsonl), [artifact hashes](record.json),
package, inputs, every worker and the earlier reference. It reconstructs
the [Astropy fits](../wise_history/evidence/edges.json.xz), reruns
both reviews and compares the [decision bytes](../wise_history/evidence/astropy.csv).
For fresh measurements on a compatible Linux host, run
`bash docs/benchmarks/wise_prefixes/measure.sh NEW_DIRECTORY`
from a clean checkout of the [measured revision](https://github.com/BowangLan/rastropy/tree/64a38c480e573a067e15925a754838ec97853cf7).
Keep those new records separate.
