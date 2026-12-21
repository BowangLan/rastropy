# Does AVX-512 save time on a complete eclipse search?

On **33 ZTF binaries**, the wider Rust code saved **120 CPU seconds**
for likelihood and **102 seconds** for depth signal-to-noise (SNR)
when we supplied the reported magnitude errors. Neither equal-weight
search cleared our 5% threshold. The two builds picked the same
eclipses, including the same missed periods.

Both columns below use Rastropy. For the separate comparisons against
stock Astropy, see [equal-weight likelihood](../bls_screen/README.md),
[equal-weight SNR](../bls_objective/README.md) and [both scores with
errors](../weighted_bls/README.md). The machines differ between
studies, so their ratios cannot be multiplied.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="AVX2 to AVX-512 in CPU minutes. Equal weights gave 19.18 to 19.19 for likelihood and 20.28 to 19.55 for depth SNR. With reported errors the same comparisons were 23.17 to 21.17 and 23.46 to 21.77.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_complete/compare.html)
and open it locally. Choose the CPU or elapsed clock, switch scores,
inspect one machine or look up the change on an individual star.

[Full report](REPORT.md) · [528 visits](visits.csv) ·
[Estimates and repeat checks](estimates.json) · [Design](METHOD.md) ·
[Six-system plan](SIX.md) · [Numerical argument](../bls_wide/PROOF.md)

## Which results justify a wider path?

The [initial run](https://github.com/BowangLan/rastropy/actions/runs/50807644294)
covered **27 systems**. The fifth machine lacked AVX-512F and ran
no searches. We kept its [hardware record](evidence/host4/hardware.json)
and measured the six missing systems in [one separate allocation](https://github.com/BowangLan/rastropy/actions/runs/50814477333).
Every measured system appears once in the combined sample. Each cell
shows CPU minutes with AVX2 → AVX-512 on exactly the same stars.

| Score and weights | Original 27 | Separate 6 | Combined 33 | Combined speedup and 95% interval |
|---|---:|---:|---:|---:|
| Likelihood, equal | 15.83 → 15.91 | 3.35 → 3.28 | 19.18 → 19.19 | 0.999× (0.992–1.006) |
| Depth SNR, equal | 16.65 → 16.14 | 3.63 → 3.41 | 20.28 → 19.55 | 1.038× (1.030–1.045) |
| Likelihood, errors | 18.44 → 16.92 | 4.73 → 4.25 | 23.17 → 21.17 | **1.094×** (1.087–1.103) |
| Depth SNR, errors | 18.46 → 17.14 | 5.00 → 4.63 | 23.46 → 21.77 | **1.078×** (1.069–1.087) |

The [decision rule](METHOD.md#decision-rule) requires stable repeats,
a ratio above 1.05 and a lower bound above one. No individual machine
showed a qualified slowdown for a weighted setting. On the Xeon 6973P-C
both weighted totals were inconclusive. Only the two weighted settings
advance to a [separate check of CPU dispatch](../bls_dispatch/METHOD.md).
The setting still comes
from the user's model. Changing weights can [change which period
wins](../weighted_bls/README.md).

We resampled whole stars within machine 10,000 times. The intervals
describe these stars on these CPUs. The original and additional
allocations share the [measurement commit](https://github.com/BowangLan/rastropy/tree/d201c7f052232023ec630c3dbac08a110137a917),
input files, visit order and clock definitions. Each process used one
CPU. The measurement includes reading, preparation, grid construction,
both fits and their winning masks. Peak process memory including setup
and checks was about 1.05 GiB with either build.

## How do we know the answers still agree?

Each search covered **428,950,215 periods** across 33 stars.
Of these, 426,930,321 were eligible for the dense solver. The rest
kept the sparse path. The [shorter trial](../bls_wide/README.md)
used just 8,192 periods per star and band.

We checked four settings, two builds and one repeat per build.
The 528 processes evaluated 6,863,203,440 periods in all. For each
system and setting, the eight periodogram arrays, tie order, masks,
chosen band and decisions matched [the archived Astropy results](reference.py).
We checked array layout, input state, restored functions, warnings
and the actual number of periods using the wider instructions.
We also recomputed **394** band maxima with Astropy, including ties.
The array comparisons use SHA-256 digests. This is empirical evidence
on these inputs. The [bounds](../bls_wide/PROOF.md) have separate
floating-point assumptions, and other CPUs can have different costs.

## Check the comparison

Use a full Git clone so that the [original inputs](records.json) and
[supplement](six.json) can be checked against their respective commits.
These commands regenerate both grids and replay the maxima. They read
the original time measurements.

```sh
uv sync --locked --python 3.12 --extra timeseries
uv run --locked --no-sync python -m docs.benchmarks.bls_complete.charts --check --git --grids --refit
uv run --locked --no-sync python -m pytest -q tests/test_bls_complete_*.py
```

To measure new visits on hardware you control, use the
[measurement commands](METHOD.md#reproduce) at the timed revision.
