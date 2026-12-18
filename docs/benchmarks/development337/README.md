# How much faster is the Crab spectrum analysis?

[Download the offline comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development337/compare.html) ·
[See all times](REPORT.md) · [Try the scan](../../scripts.md#scanning-a-shared-source-normalization) ·
[Check the parity limits](PROOF.md)

## Four H.E.S.S. observations

Gammapy with Astropy took **99.64 s** to run all 107 tutorial statements.
Rastropy took **10.60 s**. The median paired speedup was **9.27×**
with a 95% bootstrap interval of 9.17–9.52× across eight hosts.
Compare the bars within a row. Shorter is faster.

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy with Astropy versus Rastropy. The full tutorial ran 9.27× as fast. Both flux estimators together ran 14.19× as fast, the original bins 14.40× and the regrouped bins 13.89×.">
</picture>

The **two estimator calls** took 92.20 s with Gammapy and 6.46 s
with Rastropy. Both times are included in the full tutorial. The first
call measures flux in 27 energy bins. The second uses 14 regrouped bins.

* **Gammapy** chooses each trial and evaluates observations separately.
* **Prior** enables shared covariance, sensitivity, per-observation WStat,
  flux fitting and [joint spectrum fitting](../development333/README.md).
* **Rastropy** adds `batch=True` to the fit scope. Gammapy still chooses
  the trials. [Rust](../../../rust/src/wstat.rs) combines observations
  for a common trial while applying each mask and summing each row separately.

Batching alone measured **1.028×** against Prior for the tutorial. This
falls below the [5% threshold](METHOD.md). Of the nested timings, only
the regrouped bins cleared that threshold. The larger gain over stock
comes from using the scopes together. Each bar shows a median time.
Ratios are computed within each host before taking the median, so the
bar labels need not divide to the displayed ratio.

## Varying the number of spectra

Each call scans 25 values of one shared normalization. The two larger
sizes repeat the four responses. They measure scaling on the same data.
Each size ran on a separate host with eight paired rounds.

<picture>
  <source media="(max-width: 640px)" srcset="scans-mobile.svg">
  <img src="scans.svg" alt="Scanning 25 normalizations with Gammapy and Rastropy. Four spectra ran 7.89× as fast. Stock repeats were unstable at 32 spectra. At 256 spectra the ratio was 4.74×.">
</picture>

At four spectra batching provided another **1.18×** over Prior.
For 32 spectra the stock repeat interval reached 1.296, so the bars
show elapsed times only. For 256 spectra the prior path had a lower
median time than the batched path. The paired interval of 0.52–1.23×
includes a tie. Batching stays opt-in.

## Verification

All 64 tutorial visits matched their within-host reference at
[19 checkpoints](METHOD.md), including the selected state and aliases,
plus warnings, streams, fit statistics, eight plots and five normalized
products. All 108 [scan visits](SCALING.md) matched within each size.
A separate [trial audit](PROOF.md) compared 3,155 likelihood evaluations.
The full tutorial contributes once to the [ten-project comparison](../../workflow-timings.md).

From a clone with both measured revisions in its history, run the
following to verify files, clocks, chart labels and model lemmas.

```sh
study=docs/benchmarks/development337
export PYTHONPATH="$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```
