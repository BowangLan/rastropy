# How much does the signal change Bayesian Blocks performance?

Searching 434,164 Kepler measurements of **GJ 1243** for flares took
**56.59 s with Astropy and 0.228 s with Rastropy**. Both wrote the
same 5,974 candidate intervals. Across 12 paired rounds the speedup
was 247.29× (95% interval 245.44–251.02×). The same code on a
different series can be much closer. Reading NEOWISE exposures,
fitting 22 visits in each band and saving the intervals took
7.49 ms and 4.03 ms.

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/populations/compare.html)
to switch between fitting and total time, inspect peak memory,
or change the flare matching rule. [Timing and recovery tables](REPORT.md) ·
[Study design and source data](METHOD.md) · [Code](../../../examples/stellar_blocks.py)

<picture>
  <source media="(max-width: 640px)" srcset="elapsed-mobile.svg">
  <img src="elapsed.svg" alt="Time from input to saved table for ten workloads. GJ 1243 flare search 247.29×, Kepler-69 34.46×, GJ 1243 long cadence 16.35×, eclipsing binary 16.09×, active galaxy 37.74×, Chandra 4.75×, NEOWISE 1.88×. Simulations with noise only 10.50×, one excursion 22.66× and frequent changes 339.06×.">
</picture>

Each pair starts at zero with its own scale. Timings include the
Python loop, reading local data or generating the simulations,
preparation, segmentation, candidate selection where applicable and
writing a new ECSV. Both methods used one logical CPU. Every accelerated
call used Rust. For each task all four workers agreed on the inputs,
output arrays, layout, file bytes and any detection scores. Repetitions
on one host measure timing stability. They add no independent sources.

## Are the flare detections useful?

In [Davenport et al.'s catalog](https://arxiv.org/abs/1411.3723),
6,107 intervals were marked as flares. We compared a
[block detector](../../../examples/flare_recovery.py) and a simpler
threshold on the same short-cadence data. Both subtract a running
median and require consecutive bright samples. Neither sees the
labels. The threshold checks each point independently of the fit.
The authors used a different detection procedure.

| Result | Blocks with either solver | Simple threshold |
|---|---:|---:|
| Candidates | 5,974 | 8,070 |
| At least two samples shared with a label | 4,527 (74.13%) | 4,835 (79.17%) |
| Also at least 50% intersection over union | 1,347 (22.06%) | 1,134 (18.57%) |
| Fraction of candidates with a two-sample match | 75.78% | 59.91% |
| Two-sample matches after rotating by half the data | 1,851 | 2,054 |

The threshold took **0.199 s** and recovered more catalog entries
under the loose rule. Blocks placed more intervals with substantial
overlap and returned 2,096 fewer candidates to inspect. Both methods
had many chance overlaps in the rotation check. An unmatched candidate
could also be an unlabeled event. These counts do not establish a
false-alarm rate on real stars. The [labeled simulation](../variability/METHOD.md)
answers a different question under known noise.

## Why the range is so wide

Astropy evaluates every possible start of each new block.
[The Rust solver](../../../rust/src/measure_blocks.rs) keeps a suffix
of candidate starts. Frequent changes can rule out most early
starts. All ten matched pure-noise curves required the full scan.

| Same 10 noise realizations, 5,000 samples each | Scores evaluated | Known boundaries recovered | Extra |
|---|---:|---:|---:|
| Noise only | 100% | No signal | 0 |
| One excursion | 46.27% | 20 of 20 | 0 |
| Alternating every 50 samples | 1.06% | 990 of 990 | 5 |

These work counts come from an [independent NumPy reconstruction](pruning.py)
outside the clocks. Its edge fingerprints match every corresponding hosted
fit. For the GJ 1243 search it visited 12,702,100 of 2,486,485,310
possible scores. The proof covers the
[conditions for discarding starts](../development293/PROOF.md).
Agreement on particular observations is empirical.
The elapsed time still depends on what else a job does. For Chandra,
fitting alone improved 196.22×. With decompression, aperture selection
and saving the result, the gain fell to 4.75×.

<details>
<summary>Show the fitting stage alone</summary>

<picture>
  <source media="(max-width: 640px)" srcset="fitting-mobile.svg">
  <img src="fitting.svg" alt="Only the calls to Bayesian Blocks. GJ 1243 short cadence 1209.74×. The eclipsing binary failed the repeat check. Noise alone 10.56×.">
</picture>

For the eclipsing binary the Rastropy repeat interval reached
1.0587, beyond the 1.05 stability limit. Its fitting-only comparison
is withheld. The full file-to-table comparison passed.

</details>

## Try the same calculation

From a [locked uv installation](../../../README.md#install-with-uv),
download the public inputs and verify their SHA-256 digests. Use
a supported release build for the native path.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.populations.archive "$out"
uv run --locked --no-sync python -m examples.stellar_blocks "$out" low
uv run --locked --no-sync python -m examples.stellar_blocks "$out" low --rust
for method in stock rust threshold
do
    uv run --locked --no-sync python -m examples.flare_recovery "$out" --method "$method"
done
```

The segmentation calls differ only by the function passed into
`fit`. With the downloaded directory in `folder`, use the same
prepared series in either case.

```python
import numpy as np
from astropy.stats import bayesian_blocks
from rastropy.stats import bayesian_blocks as fast_blocks
from examples import stellar_blocks

series = stellar_blocks.load("xray", folder)
original = stellar_blocks.fit("xray", series, blocks=bayesian_blocks)
accelerated = stellar_blocks.fit("xray", series, blocks=fast_blocks)
for a, b in zip(original, accelerated, strict=True):
    np.testing.assert_array_equal(a, b)
```

## Reproduce the evidence

The [sample and scoring rules](https://github.com/BowangLan/rastropy/commit/f8e05476053743c4de8d3278820d3ec18485ff6c)
were fixed before scoring. The measured commit was
[0e9b5720](https://github.com/BowangLan/rastropy/commit/0e9b57207621d33ce7bc39fd45dfc9215ad8e384).
The [observations and citations](METHOD.md) cover Kepler, Chandra,
NEOWISE, the Davenport catalog and the archive queries.
Raw [hosted records](https://github.com/BowangLan/rastropy/actions/runs/50659093138)
are linked per task from the [report](REPORT.md). Verify records
and charts offline. The optional `--git` requires the measured
commit in Git history. With the downloaded data, replay the
Rastropy fits, file writes and both flare detectors.

```sh
study=docs.benchmarks.populations
uv run --locked --no-sync python -m "$study.verify" --git --replay "$out"
uv run --locked --no-sync python -m "$study.pruning" "$out"
uv run --locked --no-sync python -m "$study.charts" --check
```

For fresh measurements use an unmodified checkout of the measured
commit, which contains the [driver](run.py) and the
[three hosted groups](../../../.github/workflows/stellar-blocks.yml).

```sh
root=$(mktemp -d)
bash docs/benchmarks/populations/measure.sh "$root/observed" low flare binary agn xray wise
bash docs/benchmarks/populations/measure.sh "$root/controlled" noise excursion frequent
bash docs/benchmarks/populations/measure.sh "$root/recovery" gj1243
```
