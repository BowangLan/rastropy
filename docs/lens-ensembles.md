# Sampling independent lens cosmologies

For an emcee sampler using the two-parameter hierArc flat cosmology,
wrap the calls that evaluate proposals. The original sampler still
chooses moves and writes to its backend.

```python
import rastropy

with rastropy.capture_dispatch() as calls:
    with rastropy.accelerate_lens_ensembles(workers=1):
        state = sampler.run_mcmc(start, 100)

print(calls)
```

Use the ensemble scope on its own. The default is one worker. Set
`workers=4` to let Rust use the calling thread and three private
worker threads. The permitted range is 1 through 8. Scope entry
builds the pool and exit clears its cache, so keep a single scope
around the sampling loop. Use one thread for BLAS to reproduce the
[experiment](benchmarks/development298/METHOD.md).

The scope shares quadrature nodes within a batch. For a scan at fixed
matter fraction, it also reuses the unscaled integrals. Each Hubble
constant still has its own running distance sum.

Even one worker can evaluate several density queries per instruction.
On supported Linux x86-64 systems the Rust code first compares its
exponential against the system function. It uses a scalar implementation
when the CPU or math library is unsuitable. The [numerical checks](benchmarks/development298/PROOF.md)
explain where rounding differences could still affect an inference.
Compare a representative chain with acceleration disabled before
relying on a new environment.

For an existing script with the optional dependencies installed, run

```sh
uv run python -m rastropy --scope lens-ensembles --audit sample.py
```

The command uses the default one worker. An audit entry for
`emcee.EnsembleSampler.compute_log_prob` with `rust` and
`flat lens ensemble` indicates a processed batch. An `emcee` entry
means the ordinary implementation ran. If the profile cannot be
activated there can be no entries. Use `RASTROPY_DISABLE_ACCELERATION=1`
to leave the sampler alone.

## Inputs

Use the ordinary `emcee.EnsembleSampler` with `CosmoLikelihood.likelihood`
bound directly, positional pairs of Hubble constant and matter fraction,
and 1–32 independent `DdtDdKDE` lenses. The model must be interpolated
`FLCDM` with the default nuisance parameters, zero additional scatter
and no extra likelihoods, custom prior, pool or vectorization.

The main-thread scope temporarily replaces a class method. Use it in
a synchronous region with no other users changing the method,
likelihood state, sample arrays or NumPy RNG during a call. Changes
to sample contents or weights **between** calls are supported.
Outside the [admission conditions](benchmarks/development297/PROOF.md)
the implementation can defer a complete batch. Other emcee models
and Astropy code outside the batch retain their usual behavior.

## Try a public distance chain

The example fits an unweighted density and scores 32 cosmologies for
[J1206](https://github.com/shsuyu/H0LiCOW-public/tree/57cf97357e16a94ba0065472bd4185cfbc604aa3/h0licow_distance_chains).
It is a software comparison. Reproducing the collaboration's inference
would require its scientific analysis and weighting choices.

From a checkout on Linux x86-64 with Bash, Rust, uv and curl, build
the extension and install the optional packages from the study lock.

```bash
set -euo pipefail
study=docs/benchmarks/development297
consumer=docs/benchmarks/development275/consumer
uv sync --locked --python 3.12.16 \
  --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
py="$consumer/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
out=$(mktemp -d)
read -r url file hash < <("$py" -Bs "$study/study.py" medium)
curl --proto '=https' -fLsS --retry 3 "$url" -o "$out/$file"
echo "$hash  $out/$file" | sha256sum --check
"$py" -Bs examples/lens_ensemble.py J1206 "$out/$file" "$out/stock.npy"
"$py" -Bs -m rastropy --scope lens-ensembles --audit \
  examples/lens_ensemble.py J1206 "$out/$file" "$out/ensemble.npy"
cmp "$out/stock.npy" "$out/ensemble.npy"
```

The [example](../examples/lens_ensemble.py) writes a new NumPy file.
The columns are H₀ in km/s/Mpc, Ωₘ and log likelihood. For the two
larger inputs use `large` and `RXJ1131` or `super` and `PG1115` in
place of `medium` and `J1206`, with a fresh output directory.
The [protocol](benchmarks/development298/METHOD.md) explains why the
complete benchmark includes parsing the data.
