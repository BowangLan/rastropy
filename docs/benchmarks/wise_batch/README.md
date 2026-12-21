# Can peak selection keep up with Bayesian Blocks?

On [57,154 fits](../infrared_alerts/TIMING.md), switching to the Rust
solver brought CPU time from 47.79 to 0.42 seconds for fitting. The
whole experiment still took 3.28 seconds. The next question is how
much time we can save **after fitting**.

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

The [launcher](measure.sh) uses uv 0.13.13 and the public Linux
x86-64 wheel. Each command needs a new directory. For a smaller
untimed rehearsal, append `practice` to either command.

```sh
bash docs/benchmarks/wise_batch/measure.sh /tmp/review-hosts hosts
bash docs/benchmarks/wise_batch/measure.sh /tmp/review-injections injections
```

[Worker code](worker.py) · [Execution order](study.py) ·
[Regression tests](../../../tests/test_wise_batch.py) ·
[WISE host observations](../infrared_survey/METHOD.md) ·
[Matched fields and data credit](../infrared_controls/METHOD.md)
