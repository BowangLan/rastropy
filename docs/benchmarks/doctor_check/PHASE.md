# Does a different CPU change which observations fall inside an eclipse?

**The winning eclipse did not change.** With the same 897 ZTF
measurements of J1637+4917, Linux x86-64, Linux ARM64 and Apple
Silicon selected the same period and the same 16 observations. On
each machine Astropy and Rastropy matched across both complete
periodograms. But changing CPU shifted the window enough to change
which observations were inside **449 other trials out of 12,740,073**.

[Open the interactive figure locally](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/doctor_check/compare.html)
by saving it as HTML. Choose any of the 460 trials where the selected
phase bin changed. Inspect the exposures or jump to the largest time
shift. The viewer runs offline.

<picture>
  <source media="(max-width: 640px)" srcset="windows-mobile.svg">
  <img src="windows.svg" alt="A shift of 2.98 seconds moves seven observations. Both binned fits use 48 points. The x86 time window includes 47 and ARM includes 46. They share 43 points.">
</picture>

## What the two windows mean

The first such trial on the short grid has a period of 0.009934481913
days. Both fits used the same 48 measurements to score a box 43.2
seconds wide. On x86 the center fell 21.600 seconds after the start
of a cycle. On ARM it fell 18.621 seconds after the start. Applying
`BoxLeastSquares.transit_mask` to the actual observation times put
43 points inside both windows, four inside only the x86 window and
three inside only the ARM window. A comparison of counts alone
would show a difference of just one.

When comparing machines, **save the period, center, duration, ties
and exposure IDs** with the photometry, CPU, NumPy configuration and
Astropy and Rastropy binary digests. Recompute the mask before relying
on an individual peak. For candidate follow-up, inspect the original
times near the edges. The score uses bins, while the public mask tests
a strict interval on the unbinned times.

## How often did the fit move?

We used the [public installation study](DOWNLOADS.md), a depth
signal-to-noise search with the measured uncertainties. Both versions
of Astropy agreed on a given platform. The CPU comparison here uses
the [Linux x86-64](downloads/7/x86312.json),
[Linux ARM64](downloads/7/arm312.json) and [Apple Silicon](downloads/7/apple312.json)
records. The two ARM64 systems produced identical arrays. Time and
mask comparisons below are **between platforms**. These are
correctness checks with no timing claim.

| Across the two grid ranges | Short | Long |
|---|---:|---:|
| Trial periods | 1,820,011 | 10,920,062 |
| Different SNR in binary64 | 546,939 | 1,757,899 |
| Largest absolute SNR difference | 9.33 × 10⁻¹⁵ | 2.84 × 10⁻¹⁴ |
| Different center times | 394,040 | 2,310,912 |
| Explained by rounding the final center alone | 393,718 | 2,310,774 |
| Different starting bins | 322 | 138 |
| Trials with different public masks | 316 | 133 |
| Observation memberships that changed | 2,989 | 594 |
| Largest center shift | 4.31 s | 8.55 s |
| Identical ranks among the first 1,000 | 1,000 | 904 |

The top 100 ranks agreed exactly on both grids. Both top 1,000
**sets** were identical, using input order to break ties. All
3,583 individual changes occurred in trials with different
starting bins. An exposure can count again at a different period.
The short-grid peak differed in center time by 1.73 × 10⁻¹⁸ days
and kept the same 57 exposures. The long-grid peak won the search.
It [missed the external one-step criterion](DOWNLOADS.md#which-results-travel-across-machines)
by returning a period 4.19 frequency steps from the published one.
Agreement between libraries does not guarantee recovery.

## Why did the starting bin change?

In [Astropy 7.2.4's C implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c#L138-L222),
the fast search groups the observations by phase. It copies values
from near the beginning of the cycle into the cells at the end, then
uses differences of cumulative sums to score each possible window.
For these grids one cell spans 4.32 seconds.

The [inspected ARM binaries](../arm_timeseries/README.md#why-can-the-rounded-values-differ)
use a fused multiply-add in four places. This rounds the exact product
plus the addend once. Separately rounding the product before adding it
can give a different answer. The first hypothesis was that only the
final calculation of the center mattered. It left 460 trials unexplained.

For those 460 trials we [tested all 16 combinations](switches.py) of
fused or separate operations in a temporary copy of the pinned C
source. Each row below covers eight builds. All other operations were
held fixed within a pair.

| Accumulation of weighted brightness inside a bin | x86 start | ARM start | Another start |
|---|---:|---:|---:|
| Multiply and then add | 460 | 0 | 0 |
| Fused multiply-add | 0 | 460 | 0 |

The other three switches controlled the full-curve sum, folding an
observation time and computing the reported center. None changed the
selected start on these 460 trials. **All 460 used identical sets of
binned measurements** on the two systems. Differing last digits in
the cumulative sums can still change which start wins. The centers
for two starts can differ even when their binned contents are identical.

For a period `p` and bin width `h`, write `e = ceil(p / h) − 1`. Use
zero-based bins. The first copy starts at `e`, overwriting the last
original cell. For a ten-cell window the starts 0 and `e` use the
same ten bins by construction. This explains 445 pairs. Fourteen
pairs used starts 1 and `e + 1`. The final pair used 0 and `e − 1`.
These last 15 pairs had the same members for these observations.
The [trial table](phase_choices.csv) records the special 445 pairs as
`copied=True` and lists the zero-based observation indices that changed.
The interactive figure matches them to [exposure IDs](../keller_sample/epochs.csv).

## What the checks establish

* **Conditional identities.** Under IEEE binary64 round-to-nearest,
  a fused multiply-add has the single rounding of the exact product
  plus addend. For fixed inputs and identical period, duration and
  center, the same strict mask expression and arithmetic give the
  same mask. Copying ten cells preserves their membership. It does
  not guarantee that two differences of floating-point prefix sums
  are exactly equal.
* **Full finite comparison.** [Rebuild the x86 arrays](centers.py)
  and [reconstruct the other arithmetic](arithmetic.py). All eight
  arrays on both grids matched their respective published digests.
  [Rebuild the centers](round_grid.py) with a rational lookup and
  independently with scalar `math.fma`. Each x86 center gave a unique
  start in this search. For all 2,704,952 different times, compare
  all 897 observation decisions using the
  [mask expression](../release_replay/rounding.py). Of these,
  2,704,492 were explained by final rounding with no membership change.
  [Replay the remaining fits](phase_choice.py) in scalar Python and
  call the original Astropy mask for both windows. The separate
  [membership check](phase_data.py) directly assigns observation IDs
  to bins and verifies all changed indices.
* **Open questions.** Hashes identify the saved arrays subject to the
  usual integrity assumption. The compiler experiment is a reconstruction
  on x86. It does not trace each instruction on the original hosts.
  CPU effects can differ on other stars, builds, grids, priors or
  weights. No extrapolation here estimates survey prevalence or the
  effect on eclipses that were never observed.

[All field comparisons](rounding.json) · [All arithmetic combinations](switches.json) ·
[Installation results](downloads.csv) · [Parity tests](../../../tests/test_weighted_platform_windows.py)

## Reproduce the figure

From the [locked checkout](../../../README.md#install-with-uv), verify
the results and re-evaluate the 460 periods with both implementations.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.doctor_check.windows --check
uv run --locked --no-sync python -m pytest -q tests/test_weighted_platform_windows.py tests/test_bls_window_replay.py
```

For the full reconstruction use a Linux x86-64 machine with FMA,
a C compiler, CPython 3.12 and 3.13, and at least 2 GB of free disk
space. These commands use the full public preview and new temporary
directories. Compiling a private copy of `bls.c` leaves the installed
Astropy files unchanged. This can take tens of minutes. The exact
record check includes the compiler identification in [rounding.json](rounding.json).

```sh
root=$PWD
dir=$(mktemp -d)
req="$root/docs/releases/preview-20261221-c4cadf2/timeseries.txt"
for minor in 3.12 3.13; do
    uv venv --python "$minor" "$dir/$minor"
    uv pip install --python "$dir/$minor/bin/python" --only-binary :all: -r "$req"
done
export PYTHONPATH="$root" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
"$dir/3.12/bin/python" -BPs -m docs.benchmarks.doctor_check.centers "$dir/separate"
py="$dir/3.13/bin/python"
"$py" -BPs -m docs.benchmarks.doctor_check.arithmetic "$dir/fused" --fuse sum fold bin center
"$py" -BPs -m docs.benchmarks.doctor_check.round_grid "$dir/separate" "$dir/fused" --scalar --check
"$py" -BPs -m docs.benchmarks.doctor_check.switches --check
```
