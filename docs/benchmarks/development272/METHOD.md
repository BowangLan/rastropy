# Transit measurements

Use commit `7c893463580d958e445da0f87c549bbc86d46ef3` for the new algorithm
and `34ec8b1eace23553885a3880d6a54222f24544a6` for the previous algorithm.
Run in a full clone, with Linux, Rust, a linker, uv and CPython 3.12.
Reproduction uses the current checkout for the new wheel so later changes
can be compared. Record the actual driver digest, checkout and native
hashes. The [implementation argument](PROOF.md) applies to that new
algorithm. This study does not retune or replace the [project mix](../../workflow-mix.md).

## The selected project

Replay the [Lightkurve example](https://github.com/lightkurve/lightkurve/blob/3d79898eff31b261189bd936d4fad8d2f2e4610a/docs/source/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.ipynb)
using the [existing notebook driver](../development215/notebook/measure.py).
The [offline reader](../development215/notebook/replay.py) checks all 17
Kepler FITS files and the saved search table. It runs the original 17
code cells, intercepts the single query and rejects unexpected HTTP calls.
Keep the installed IPython, Agg and inline display setup. Use the locked
[notebook environment](../development215/notebook/pyproject.toml).
The existing candidate uses transit search, clipping, and binning including
indexing. These scopes cover more than the new kernel.

One discarded correctness round and five timed rounds use fresh
stock, second stock and accelerated processes in shuffled order,
seed 20261218. Enforce one logical CPU and one numerical thread. Both
stock observations must match the candidate under the existing
[observer](../development215/notebook/check_saved.py). Check all numerical
payloads, selected scientific state, errors, streams, warnings, display
records and nine PNGs. Addresses, all possible alias relations, hidden
library state, other frontends and live services remain outside the claim.

The primary notebook clock includes process launch, imports, reading,
observation and serialization, and shutdown. Retain summed cell executions
and cells 15 and 32 as overlapping diagnostics. The two search cells
also include plotting. Use the driver's paired bootstrap and control
screen. Even a stable ratio here is diagnostic for the observed replay.
It does not establish universal parity or warrant a workflow vote.

## Survey searches

The [ZTF DR24 light curves](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
are a separate sparse workload. Select the first 1, 8 and 32 r-band
[objects](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html) in the first 4,096 rows with at least 64 retained visits each.
Keep visit order. Require finite HMJD, magnitude and magnitude error,
positive errors and zero flags. The [loader](../../../benchmarks/ztf.py)
verifies the file layout, and the runner checks the complete SHA-256.
Use the same eligibility rule at every size. The three tiers overlap.

[Astropy describes](https://docs.astropy.org/en/stable/timeseries/bls.html)
the fast box least squares method for detecting periodic dips.
[El-Badry et al.](https://academic.oup.com/mnras/article/517/4/4916/6762222)
used r-band ZTF light curves and a search extending to ten days.
[Kosakowski et al.](https://arxiv.org/abs/2205.03431) reported eclipses
lasting about five minutes. These motivate a computational check of
short dips. We choose 2,048 periods equally spaced from 1 to 10 days,
five durations of 5, 10, 20, 40 and 80 minutes, and Astropy's default
oversampling of 10. This is a diagnostic period slice. It cannot resolve
all narrow signals over a multi-year baseline. The stars have no imposed
classification and some trial windows contain just one observation.
No detection, significance, completeness or population claim follows.

The [driver](../../../benchmarks/transit_survey.py) measures one batch,
including scope entry and exit, the grid, conversion to relative flux
`10**(-0.4*(mag-median(mag)))`, propagated error `flux*ln(10)*0.4*magerr`,
model construction, public `power`, selection of the first highest peak,
`transit_mask` and `model`. Exclude imports, file decoding, serialization
and output checks. Retain wall time, process CPU time, process peak RSS,
source counts and every selected index. Output hashes cover all numeric
arrays of the periodogram, names, objective, units, types, flags, layout,
mask and fitted light curve. Compare input bytes before and after, require
unchanged bindings and compare warnings. Each native batch must accept
every public call, restore the binding and use one worker. Counts of
reference window positions are algebraic grid counts, not observations
or numbers of individual executed instructions.

Use a fresh process per arm. Run one unscored gate per arm followed by
eight rounds, seed 20261219 plus target count, each arm twice in each
order position. The two stock arms, prior Rust scope and current Rust
scope have identical inputs. A small pilot tested the public call before
freezing these rounds. Keep all timed runs. Fail on drift or missing rows.
Pin one CPU. Run the survey separately from the notebook.

Use ratios of medians. Resample entire paired rounds 10,000 times with
NumPy default_rng(20261219) and report percentile 95% intervals.
Only label an improvement if the entire stock/control interval is inside
[0.95, 1.05], the ratio exceeds 1.05 and the lower endpoint exceeds one.
A 100× result would require the lower endpoint to reach 100 as well.
These intervals assume exchangeable rounds on one machine, without a
multiple-testing correction. The sparse survey has no project weight.

## Native qualification

[Paired test summaries](compatibility.json) retain the common outcomes
of the installed Astropy BLS tests and aggregate dispatch counts. The
[existing upstream driver](../development215/upstream.py) ran once in
each mode on both profiles. The [differential driver](../development215/differential.py)
compared the seven raw arrays with Astropy, independently for each
objective. The skipped comparisons in that driver are native declines,
not evidence of equality for uninitialized C results. The CPython 3.11
run used a staged version of the NumPy admission change subsequently
committed here. The CPython 3.12 runs used the release code at 7c89346.
Adding NumPy 2.4.6 to the allowlist leaves the 2.5.5 branch unchanged.

Run in a locked project with Python 3.11 or 3.12. Set `D` to a new
output directory. These comparisons use the local binary.

```sh
mkdir -p "$D"
uv run --locked --no-sync python -m pytest tests/test_transit*.py -q
for mode in stock accelerated; do
    extra=""
    if [ "$mode" = accelerated ]; then extra="--candidate"; fi
    uv run --locked --no-sync python docs/benchmarks/development215/upstream.py "$D/$mode.json" $extra
done
uv run --locked --no-sync python docs/benchmarks/development215/differential.py "$D/differential.json"
```

## Separate memory check

During the medium runs the Linux resource counter stayed close to the
launcher's 163 MiB resident size even for workers with far smaller resident
sets. The original timing rows keep these raw values for inspection. We
added an independent [memory measurement](memory.py) after seeing that
floor. A small launcher starts one process per tier and arm. Capture the
Linux per-executable VmHWM after the search and result checks, including
interpreter, imports, inputs and outputs. Compare every output, warning
and route to the corresponding timing case. These twelve additional
workers contribute no timing samples. The individual memory observations
do not estimate a distribution or memory used by the kernel alone.

## Follow-up on individual stars

After the unstable medium and large controls, freeze one additional
experiment. This does not replace any result. Use all 32 targets of the
largest batch and the [same public calls](../../../benchmarks/transit_survey.py)
inside one warm process, with the same affinity and thread limits.
[The runner](individual.py) first executes three untimed checks on the first
object. Shuffle targets with seed 20261220. For each target shuffle two
stock arms and one Rust arm, then rotate through all three order positions
in randomized order. Keep all 288 timed calls. Match the per-object
outputs across arms and repetitions, then verify the combined result
against the original unscored stock batch. Record any warnings.

For each object take the median of three times per arm and compute the
two stock/control and stock/Rust ratios. Report the median of each set
of 32 ratios. Use paired resampling of whole objects with replacement
for 10,000 replicates with NumPy default_rng(20261220), followed by
the 2.5 and 97.5 percentiles. Use the same ±5% control and gain rules
as before. This measures typical per-object work in this fixed sample.
It does not predict batch throughput or the frequency of these calls
among astronomers. The first 32 qualifying stars need not be independent
or representative. The resampling interval is descriptive.
