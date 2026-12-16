# Hubble scales and lensing distances

The [three-lens notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
took a median **216.24 s with the original packages and 28.86 s with
four Rastropy scopes**. The timed section includes simulation, posterior
sampling and figure rendering. It excludes startup, imports and downloads.
Sampling still took 28.71 s. The scope changes reduce time per evaluation
while preserving the notebook's draws, grid resolution and sampling budget.

In eight paired rounds on one logical CPU, the median speedup was
**7.485×** with a 95% bootstrap interval of 7.363–7.524×. The
independent stock control gave 0.998× (0.996–1.001×). The previous
configuration with flat models and lensing grids took 35.30 s in
this experiment. Adding Hubble scales and scalar angular distances
gave **1.221×** (1.215–1.229×) over that configuration. This comparison
includes changes to lenstronomy and Astropy. It cannot establish the
benefit of any one scope on its own.

With the [locked consumer dependencies](../development275/consumer/pyproject.toml)
and Rastropy installed, a Python script using the same APIs can use
the four scopes together. The audit records routing and adds overhead.

```sh
uv run python -m rastropy --scope flat-models --scope lensing \
  --scope hubble-scales --scope lensing-distances --audit script.py
```

All 36 notebook processes matched the stock observations on the
measurement host. The first round also compared ordered distance
grids. In the instrumented run, Rust handled 17,939 model
constructions, 17,939 Hubble distances, 17,939 grids, 215,268
single-redshift queries and 53,817 redshift pairs. The first
model and Hubble distance went through Astropy.

## Reproducibility across machines

The [earlier stock notebook](../development280/lens.json) on an AMD
EPYC 7763 and the [new stock notebook](lens.json) on an Intel Xeon
Platinum 8573C have different log probability hashes. The mock data,
posterior samples, percentiles, labels, final random state, warnings,
rendered pixels and recorded grid trace all matched. We kept exact
comparisons within each measurement job.

The original records held hashes. To quantify the discrepancy,
[an observer](recover.py) copied the 10,000 binary64 log probabilities
after each unscored replay. A local accelerated replay reproduced the
earlier stock hash. The first local attempt terminated with status 143
and left no record. It was repeated once. On each of two additional
public runners, [AMD](https://github.com/BowangLan/rastropy/actions/runs/49749087303/job/153255755910)
and [Intel](https://github.com/BowangLan/rastropy/actions/runs/49749087303/job/153255757067),
stock and accelerated results both reproduced the new stock hash.
No timed job was repeated for this comparison.

* Between the two vectors identified by the historical hashes, **3,393
  values differed**. The largest absolute difference was 2⁻⁴⁶, about
  1.42 × 10⁻¹⁴, or two binary64 steps at those values.
* On each runner [restricting NumPy dispatch](recover.sh) to the
  reported `X86_V3` level changed just one value at zero-based
  position 4,356 by one step. That produced a third hash. The local
  host also reported `X86_V3`.
* A [stock-only follow-up](BLAS.md#results) reproduced both historical
  vectors on one host by switching the OpenBLAS kernels used by NumPy
  and SciPy. NumPy's CPU dispatch setting stayed unchanged. This
  identifies a sufficient change. The original jobs did not log
  the BLAS kernel names, so their precise settings remain unknown.

[Verify the replays](check_replays.py) reconstructs the seven original
records from [their metadata and three distinct arrays](replays.json).
The comparison assumes SHA-256 collision resistance. The observed
maximum is specific to this experiment. It provides no error bound for
future runs or evidence of identical results on arbitrary hardware.

## DESI expansion rates

The [DESI DR1 chain](https://data.desi.lbl.gov/doc/releases/dr1/vac/full-shape-cosmo-params/)
provided measured parameter samples. The timed loop constructs a model
for each row and reads h, Hubble distance and Hubble time. At 16,384
rows the full loop took a median **183.72 s with Astropy** and **1.76 s
with the new scopes**. The paired median was 104.498× with a 95%
bootstrap interval of 103.207–108.600×. Adding just the Hubble
properties to the existing constructor gave 2.419×. The intermediate
2,048-row sample had a 101.025× median but its lower limit was 96.938×.
Only the largest timed prefix qualified for a 100× result.

All three columns also agreed on the [complete chain](all.json).
That job checked the full 215,280 samples once per configuration and
has no timing decision. When the only desired result is the three
columns, direct vector calculations avoid creating models entirely.
On the largest timed prefix the NumPy computation took 0.083 ms
on prepared rates. This is a separate algorithm with different work.

## SDSS source distances

The [SDSS DR7 catalog](https://arxiv.org/abs/1004.1167) supplied
105,783 quasar redshifts. With a hypothetical foreground plane at
redshift 0.05, compute the source and foreground-to-source distances
for each quasar. For the complete catalog the two scalar calls per
source plus grid setup took a median 4.47 s in lenstronomy and 2.02 s
with the new scopes. The speedup was 2.200×. For a batch of sources
the vector API on an existing grid was much faster at 13.91 ms.

[Independent recomputation](recompute.py) used Astropy Quantity
arithmetic for the DESI results. For SDSS it called SciPy quadrature
directly and located each interval with Python's bisect. The
[reference hashes](science.json) cover every input and result column
at each size. Interpolation preserves lenstronomy's approximation.
Across the entire catalog, maximum relative errors against direct
Astropy distances were 0.00259% for source distances and 0.01356%
for distances from the foreground plane. Both maximum absolute
differences were below 0.008 Mpc. Those bounds describe this catalog
and grid only.

Both vector timings followed scalar cases and reused prepared data.
They had no randomized order or speed decision. Smaller samples are
prefixes of the same files. Neither catalog is an additional project
in the [ten-project mix](../../workflow-mix.md#lensing-and-radio-observations).

## Usage and verification

For the DESI example, follow [the script guide](../../scripts.md#cosmological-distances-from-desi-samples).
The optional `--include-scales` flag adds the three Hubble columns.
Read [the API guide](../../cosmology.md#lazy-hubble-quantities) before
applying these scopes to an existing analysis. The [proof record](PROOF.md)
documents the eleven arithmetic and index checks, assumptions,
upstream tests and unresolved equivalence obligations.

The [public jobs](https://github.com/BowangLan/rastropy/actions/runs/49736318760)
printed the checksums for these records.

| Job | Processes | Data |
|---|---:|---|
| [Lensing notebook](https://github.com/BowangLan/rastropy/actions/runs/49736318760/job/153214149983) | 36 | [lens.json](lens.json) |
| [DESI prefixes](https://github.com/BowangLan/rastropy/actions/runs/49736318760/job/153214149554) | 36 | [desi.json](desi.json) |
| [DESI full chain](https://github.com/BowangLan/rastropy/actions/runs/49736318760/job/153214150069) | 2 | [all.json](all.json) |
| [SDSS queries](https://github.com/BowangLan/rastropy/actions/runs/49736318760/job/153214149932) | 36 | [sdss.json](sdss.json) |

Rebuild [all tables](REPORT.md) and verify the
[interactive comparison](results.html) from the installed project.

```sh
study=docs/benchmarks/development281
export PYTHONPATH="$PWD:$PWD/docs/benchmarks/development280"
uv run --locked --no-sync python -B "$study/analyze.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/verify_archive.py"
uv run --locked --no-sync python -B "$study/check_replays.py"
uv run --locked --no-sync python -B "$study/check_blas.py"
node "$study/check_chart.mjs"
```

The [measurement protocol](METHOD.md) includes commands for fresh runs.
On the measured revision, copy each job's `measurements.json` to a
common folder under the filenames above. Pass that folder to
[analyze.py](analyze.py). The [archive checks](verify_archive.py)
are specific to the published jobs.
