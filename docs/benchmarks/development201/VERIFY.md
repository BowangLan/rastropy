# Verify the development201 evidence

From the project root, run the copied standalone stdlib verifier. It imports no
Astropy, NumPy or native extension and launches no scientific calls or timings.

```sh
uv run --offline --locked --no-sync python -B -S docs/benchmarks/development201/verify.py \
  --packet docs/benchmarks/development201 \
  --outer-manifest-sha256 ae94b3b28f139ed1874168bd95ea793a83f43384f7f4a001adc9e7942f2377a6 \
  --output /tmp/rastropy-development201-verification.json
```

The output path must be new. The verifier reads the archive alone and checks all
CAS bytes, 383 NPY aliases / 80 unique NPY bodies, all 35 closed phase outcomes,
five modern whole-output cases and four complete 42-call timing matrices. It
recomputes every saved-output comparison, all 36 samples per timing case and
2,000 exact-rational bootstrap resamples, retaining failed A/A screens.

| Artifact | SHA256 |
| --- | --- |
| evidence.tar.gz | `1c8c2fd9355b1c860dcd2dce01b6b0f7f3d996e07940ff4d177f2dbddbf53996` |
| MANIFEST.json | `ae94b3b28f139ed1874168bd95ea793a83f43384f7f4a001adc9e7942f2377a6` |
| verification.json | `08b0f3a146d28f513cbd0be727c8360fd4aaea21d643e788293f1034f1056217` |

The archive contains the original reviewed verifier/helper bodies and Root config.
The adjacent four Python files are byte-identical copies for this entry point.
Posthoc process receipts are retained under posthoc/. The saved live-class,
ownership, native-reach, warning and sampled hardware facts remain producer
observations. Old200 gold/runtime locators are not reexecuted by offline replay;
new A/A/R comparisons retain all modern fields without the legacy projection.

SHA collision resistance and trust in the reviewed stdlib readers are explicit
premises. This verifies saved evidence, not universal behavioral equivalence,
new wheel/full-suite acceptance or the overall 100×/90% goal.
