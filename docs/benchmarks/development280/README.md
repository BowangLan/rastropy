# Constructing flat cosmologies in lensing and DESI analyses

## Three-lens notebook

The [lenstronomy tutorial](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
simulates three lenses, samples a cosmological posterior and draws
a figure. With both the constructor and lensing scopes enabled, the
median runtime fell from **256.58 s to 41.18 s**. The median paired
speedup was **6.241×** with a 95% bootstrap interval of 6.211–6.403×.
The two Astropy controls agreed within the prespecified 5% band.
The result is below the 100× target for the
[ten-project mix](../../workflow-mix.md#lensing-and-radio-observations).

The [previous configuration](../development275/README.md) reused CGS
unit conversions and batched the distance grids inside lenstronomy.
Replaying that configuration in this experiment took a median 49.92 s.
Replacing just the unit reuse scope with `accelerate_flat_models()`
gave a further 1.212× gain. The combined speedup includes a downstream
change to lenstronomy. Sampling still took a median 41.01 s.

Across the 36 processes all recorded scientific outputs matched,
including the 10,000 posterior samples, log probabilities, figure
pixels and final RNG state. Four unscored runs also recorded all
17,939 interpolation grids in call order. The new scope sent one
initial model through Astropy and the next 17,939 through Rust.
The [earlier stock run](../development275/plan.json) on another host
agreed on the recorded outputs and grid trace. Other inputs, machines
and random seeds can behave differently.

## DESI DR1 posterior samples

On the [DESI full-shape chain](https://data.desi.lbl.gov/doc/releases/dr1/vac/full-shape-cosmo-params/)
the new constructor met the 100× threshold for an existing Python loop
that constructs a model per draw, saves two density columns and computes
weighted percentiles. With 16,384 draws the stock median was **118.29 s**
and the new median was **0.515 s**. The paired speedup was 229.484×
with a 95% interval of 228.360–230.481×. The previous unit-reuse scope
took 4.407 s. The process high water mark was exactly 295,088 KiB for
every timed DESI case, so the extra memory required by each method
remains unresolved.

The 256, 2,048 and 16,384 draws are overlapping prefixes. These results
apply to constructing model objects. For just the densities and
quantiles, the direct vectorized formula took a median **0.587 ms**
at the largest size. This separate measurement always followed the
object calculation. It has no independent timing control. Prefer that
formula when the quantities, model instances and their methods are
unnecessary.

The [complete chain](all.json) is an unscored correctness check. Stock
Astropy and the new constructor agreed on both arrays of 215,280
densities, the weighted percentiles and the recorded final model state.
The [standard library calculation](chain_check.py) separately reads the
original file, packs scalar binary64 results and sorts the samples. Its
[byte digests and quantiles](chain-science.json) matched for each prefix
and the complete chain. The default flat model omits radiation. This
calculation makes no claim about the original DESI likelihood.

## Try the constructor

The [example](../../../examples/desi_models.py) has ordinary Astropy
imports. It also computes angular diameter distances and writes an ECSV
table. Follow the [script guide](../../scripts.md#cosmological-distances-from-desi-samples)
to get the input. For a script that already constructs many flat models,
run

```sh
uv run python -m rastropy --scope flat-models --audit analysis.py
```

Or wrap the loop in `rastropy.accelerate_flat_models()`. The
[API guide](../../cosmology.md#constructing-many-flat-models) covers
the exact two-argument domain. The first eligible model still runs
through Astropy. The [proof and test record](PROOF.md) explains the
solver checks, assumptions, scalar comparisons and remaining gaps.

## Audit and replay

The public run used three Linux hosts and one logical CPU per job.
Each job logged the SHA-256 of its complete records. The
[archive checks](verify_archive.py) pin those digests.

| Job | Processes | Records |
|---|---:|---|
| [Three-lens notebook](https://github.com/BowangLan/rastropy/actions/runs/49716805785/job/153150414987) | 36 | [lens.json](lens.json) |
| [DESI prefixes](https://github.com/BowangLan/rastropy/actions/runs/49716805785/job/153150415014) | 36 | [desi.json](desi.json) |
| [DESI full chain](https://github.com/BowangLan/rastropy/actions/runs/49716805785/job/153150414684) | 2 | [all.json](all.json) |

Rebuild the [tables](REPORT.md) and verify the
[interactive comparison](results.html) from an installed checkout.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development280
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/verify_archive.py"
node "$study/check_chart.mjs"
```

The [method](METHOD.md) defines the balanced order, eligibility rule,
timing scope and replay commands. For a fresh replay on the measured
revision, copy each task's `measurements.json` to a common directory
as `lens.json`, `desi.json` and `all.json`. Pass that directory to
[report.py](report.py). The publication digests apply only to the
archived observations.
