# H.E.S.S. Crab analysis and image cutouts

**The complete Gammapy tutorial showed no conclusive speedup.** The median
of six prepared runs fell from 336.81 s to 330.88 s, a ratio of 1.018×
with a paired 95% interval of 0.979–1.059×. Both the scoped and local
copy paths improved the separate cutout workloads on this host. None
met the 100× criterion. The project-balanced result remains 0 of 10
qualified workflows against a target of nine.

[Interactive comparison](timings.html) · [Full timings](METRICS.md) ·
[Design and sources](design.md) · [Parity and assumptions](INTEGRATION.md) ·
[Reproduce](REPRODUCE.md) · [Machine-readable audit](AUDIT.json)

## Measurements

The [source tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
reads four original H.E.S.S. observations, fits joint and stacked spectra,
writes and reads back products, estimates flux points and makes figures.
The 107-statement elapsed time includes the authored operations and the
scope. It excludes interpreter startup, environment preparation, the
observer between statements and rendering figures to PNG after execution.
The scaled cutout operation times extraction, summing the full copied
stamps and recording their geometry on an already constructed image.

| Calculation | Astropy | Scoped | Median ratio and 95% interval | Local WCS |
| --- | ---: | ---: | ---: | ---: |
| Complete tutorial | 336.81 s | 330.88 s | 1.018× [0.979, 1.059] | — |
| 512 cutouts | 270 ms | 210 ms | 1.284× [1.054, 1.402] | 210 ms |
| 4,096 cutouts | 2.166 s | 1.764 s | 1.228× [1.150, 1.388] | 1.685 s |
| 30,129 cutouts | 16.241 s | 13.293 s | 1.222× [1.169, 1.351] | 13.737 s |

The complete [18-worker journal](raw/measure/crab.jsonl) and
[96 cutout trials](raw/measure/cutouts.jsonl) cover every planned role.
The stock repeat interval was 0.958–1.036× for the tutorial. All
cutout comparisons against stock met the directional rule. Their
stock repeat intervals extended outside 0.95–1.05, so none passes
the stricter repeatability requirement. Ratios are workload-specific.
No measurement implies a typical gain for astronomers.

**What limits the tutorial.** Even if both flux-point estimator
statements took zero time, the median stock A time left in other
statements and scope edges would be 24.71 s. That gives 13.63×
under this assumption. Reaching 100× would require 3.37 s for the
entire run. This post hoc calculation takes the median of each
worker's `wall - estimators` in [the audit](AUDIT.json) and holds
everything else fixed. It rules out a strategy confined to those
two statements under that model. Broader changes can also affect
work outside them.

## Correctness and limitations

The candidate gate recorded **160,349 Rust ICRS metadata copies** and
80,431 direct Python WCS initializations. Copying preserves a shared
memo for repeated references and retains Astropy's numerical transforms
and scientific payload handling. Read [the domain argument](../../frame-copies.md)
before enabling the optional scope. It temporarily changes process-wide
bindings and is intended for a synchronous main-thread region.

All timed tutorial workers reproduced the previously frozen selected
science and alias observations at 19 checkpoints. All eight rendered
plots, fit statistics, warnings and streams agreed. All 112 FITS HDUs
per worker passed checksum checks, with matching data blocks and padding.
Each timed run differed from stock gate A in 15 raw checkpoints and all
five product hashes, with the same 414 metadata differences observed
between stock controls. The [classification](INTEGRATION.md) is limited
to the retained fields. Full-state equivalence remains unproved.

The [independent cutout calculation](oracle.py) used extended-precision
TAN arithmetic and direct image slices for 127,295,025 pixels at the
largest size. Its stamps, totals and original offsets match. The largest
observed projection error was 1.65 × 10⁻¹² pixels. The nearest rounding
boundary was 7.87 × 10⁻⁶ pixels away. This check applies to the four
selected event lists.

## Verification on this release

| Check | Outcome |
| --- | --- |
| Wheel test suite | 20,514 passed, 389 additional subtests, two CCDProc module skips |
| Separate CCDProc environment | 772 passed |
| Rust | 224 passed |
| Copy, WCS, coordinate, buffer, import and related focus | 1,688 passed, including 203 new copy tests |
| Finite alias model | 10,872 comparisons agreed |
| Selected upstream Astropy tests per mode | 1,108 passed, three skipped, two expected failures, three remote tests deselected |
| Experimental verifier | 54 tests passed |
| Rebuilt package from sdist | 77 package payloads identical |

The upstream test paths have different reach. The scoped run used 388
direct WCS initializations and 19 Rust frame copies. The test-module
local WCS substitution used 353 direct WCS initializations and did not
record native frame copies. The hot-cache cutout gates independently
show one Rust copy per stamp in both candidate modes.

An initial launcher invocation produced a uv environment warning and
was rejected before any time was accepted. [Reproduction notes](REPRODUCE.md)
identify the retained failure and clean invocation. The frozen plan
was unchanged. The table above covers the complete subsequent series.

The [public-code sample](INTEGRATION.md#coverage-denominator) covers
2,659 of 2,848 identified direct call sites with 128 names, including
109 shared Astropy bindings. Mean coverage when holding a project out
was 61.7%. Compatibility, acceleration and population coverage are
separate questions. The library continues to require Astropy.

