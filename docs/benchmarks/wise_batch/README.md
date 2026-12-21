# Can peak selection keep up with Bayesian Blocks?

With Astropy, the single-visit experiment took **50.47 CPU seconds**.
Changing the fitting function to Rastropy cut that to **3.34 seconds**.
Reviewing the resulting light curves in batches brought the total to
**1.36 seconds**. All four combinations of solver and review code
matched on every fitted boundary and every recovery decision.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="Switching only the solver was 4.75× faster on observed hosts and 15.08× faster on the injection experiment. With both sides using the batched review those ratios were 5.70× and 35.71×.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_batch/compare.html)
and open it locally to select a step, clock or implementation.
[All estimates and controls](REPORT.md) · [Timings in nanoseconds](visits.csv) ·
[Observed detections](evidence/hosts/hosts.csv)

**What can I get with one import?** Compare the two bars inside any
pair. They use identical review code. For example, with batched review
the experiment took 48.86 s with Astropy and 1.36 s with Rastropy.
The median paired speedup was **35.71×** (95% interval 35.38–35.99×).
The 36.96× comparison changes both the solver and the review program.

```diff
-from astropy.stats import bayesian_blocks
+from rastropy.stats import bayesian_blocks
```

**What does batching add?** Keeping Rastropy for all the fits, the
median paired saving was 1.97 seconds on the simulated experiment
and 75 milliseconds on observed hosts. With Astropy for all the fits,
the total change fell below the 5% threshold on both jobs. The
[previous fit-only comparison](../infrared_alerts/TIMING.md) used
another runner. All ratios here use contemporaneous pairs.

The remaining costs differ. In the FITS-to-CSV search, preparing the
observations took 235 of the 292 ms after both changes. In the
experiment on prepared pairs, the batched review took 846 ms of
the 1.36 seconds. That experiment includes simulated flares on real
observation dates. It does not count independent discoveries.

[The batch example](../../../examples/wise_batch.py) processes up
to 2,048 short light curves at once. It computes the same medians,
block boundaries, baseline estimates and excess masks. It leaves
each fit independent. [See the numerical assumptions and limits](PARITY.md).

## Run it on observations

From the root of a [prepared checkout](../../../README.md#install-with-uv),
create a local file of 317,755 measurements of 823 WISE flare hosts.
The following commands use the archived data and write new files.
Use a directory where these names are free.

```sh
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.convert hosts.fits
uv run --locked --no-sync python -m examples.wise_followup hosts.fits original.csv
uv run --locked --no-sync python -m examples.wise_batch hosts.fits batched.csv
uv run --locked --no-sync python -m examples.wise_batch hosts.fits rust.csv --rust
cmp original.csv batched.csv
cmp original.csv rust.csv
```

All three files matched in local checks, including the peak dates
and scores of **238** original candidates and **38** isolated visits
flagged for review. The latter have a separate `kind` in the file.
A review alert by itself is not evidence of a flare.
Compare the files on one computer because [conversion to flux
can vary by processor](../wise_platform/README.md).

If the Bayesian Blocks fits are ready, reuse them directly.

```python
from examples import wise_batch

choices, baselines, alerts = wise_batch.review(visits, edges)
```

## Separate the two changes

[The timing design](METHOD.md) compares both review methods with
both solvers. One job measures the observed FITS-to-CSV example.
A separate job measures the [single-visit experiment](../infrared_alerts/README.md)
on prepared observations with injected signals. Its counts include
artificial flares. Changing the review method requires editing the
pipeline. Only the comparisons with the same review code isolate a
drop-in change to the solver.

The [launcher](measure.sh) at the [measured revision](https://github.com/BowangLan/rastropy/tree/7886f296b7b6b1925f7932868c8e4882a3754941)
uses uv 0.13.13 and the public Linux
x86-64 wheel. Each command needs a new directory. For a smaller
untimed rehearsal, append `practice` to either command.

```sh
bash docs/benchmarks/wise_batch/measure.sh /tmp/review-hosts hosts
bash docs/benchmarks/wise_batch/measure.sh /tmp/review-injections injections
```

## Verify the results

Use a full clone for the Git checks. The chart command checks the
two saved jobs, all 280 workers, controls and displayed numbers.
The second command also reconstructs the observation file, fits
all three stored photometry conversions and repeats all 57,154
injection fits with Astropy and Rust.

```sh
uv run --locked --no-sync python -m docs.benchmarks.wise_batch.charts --check --git
uv run --locked --no-sync python -m docs.benchmarks.wise_batch.replay --check --git --refit --native
```

The [replay](REPORT.md#replay-of-the-276-observed-candidates) reproduced
identical decisions on all three sets of fluxes. Compared with the
archived CSV, two conversions shifted 77 candidate scores and 18
review scores each. The largest relative change was below 6 × 10⁻¹⁵.
This is evidence about the recorded inputs. See the
[conditional argument and remaining gaps](PARITY.md) for other inputs.

[Worker code](worker.py) · [Execution order](study.py) ·
[Regression tests](../../../tests/test_wise_batch.py) ·
[WISE host observations](../infrared_survey/METHOD.md) ·
[Matched fields and data credit](../infrared_controls/METHOD.md)
