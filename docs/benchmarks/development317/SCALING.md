# Scaling a normalization scan

## What the samples represent

Take the first six-bin H.E.S.S. observation with an active bin in
[the trial audit](audit.json). Its ON and OFF counts, acceptance
ratio 1/12, mask and response at unit normalization were captured
during [the complete tutorial](METHOD.md). The observation comes from
the [H.E.S.S. public test release](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/).
The other sizes are **synthetic stress tests**. They cycle the six
entries, truncating the last cycle at 8,192, 131,072 and 1,048,576
bins. They represent workloads for the likelihood operation only.
The repeated counts carry no additional astronomical information.

Use one `SpectrumDatasetOnOff`, one `ScaleSpectralModel` and a prepared
response. The benchmark sets Gammapy's template and both parameter
caches directly. A region exposure keeps the template active. The
arbitrary 1–10 TeV axis supplies a valid geometry for the prescribed
length. No instrument response or energy dispersion is calculated.
All arms receive the same twelve normalization values from 1.01 to 2.
The original six-bin result at 1.01 must match the audit.

## Prespecified measurement

Run [the script](scaling.py) in a separate interpreter per configuration
on one hosted logical CPU with the [environment](../../../.github/workflows/crab-scans.yml)
and [consumer lock](../development292/consumer/uv.lock). Use two
unmodified Gammapy processes, one with the Rastropy fit scope and
one with direct `gammapy.stats.fit_statistics.wstat` calls on prepared
arrays. The direct version includes multiplication, the statistic,
replacement of nonfinite results, masking and summation. It skips
the fitter, parameter changes, map copies and geometry checks.

Time one complete `Fit.stat_profile` per visit, including scope entry
and exit when applicable. Exclude input preparation, imports, GC
before each visit and output comparisons. Include one warm-up with
dispatch logging, then 12 paired rounds per size with the
[balanced four-way schedule](../development275/schedule.py).
Record elapsed and CPU nanoseconds and process high-water RSS. Earlier
tiers and setup contribute to that high-water mark.

Require every visit to match the digest of the profile and last prediction
and use identical prepared inputs. The three public fits also check
parameter restoration, the final cache, non-aliasing with the template
and absence of unexpected fit results. Require one original evaluation
and eleven accelerated evaluations in the traced fit. Compare medians
of within-round ratios with the same bootstrap and decision rules as
the [tutorial](METHOD.md). The denominator for the direct comparison
is the scoped fit. A speedup below one there favors direct array calls.
These measurements do not change the project count.

## Reproduce

On a clean checkout follow the setup in the workflow. Pass an empty
output filename to `scaling.py`. The script checks affinity and thread
settings and refuses to overwrite an existing result.
