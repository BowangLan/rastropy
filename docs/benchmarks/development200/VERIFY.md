Verify the immutable packet with Python's standard library. This command imports no scientific package and performs no scientific rerun:

```sh
uv run --locked --no-sync python -B -S docs/benchmarks/development200/verify.py \
  --packet docs/benchmarks/development200 \
  --outer-manifest-sha256 9ee7271d31efe600321cf1ad300e845241593991b86e2e528ffc9709b90b2f58 \
  --output /tmp/rastropy-development200-verification.json
```

Choose a fresh output path. The verifier rejects an existing output. It checks
all 1,816 logical aliases and 953 unique bodies,
515 NPY aliases / 64 unique NPY bodies, all
28 closed phase outcomes and five complete 42-call measurements. Every retained
primitive array header/payload and all exact bootstrap statistics are checked.
Failures, inconclusive A/A screens and the reference memory refusal stay intact.

The local accepted verification is [verification.json](verification.json).
It completed in 6.94 seconds with sampled owned RSS 82,526,208 bytes under the
separate 384 MiB / 300-second posthoc controller. Sampling is not a continuous
allocation bound. This result adds no scientific execution, whole-state proof,
new wheel acceptance, project vote or population claim.

| Artifact | SHA256 |
| --- | --- |
| MANIFEST.json | `9ee7271d31efe600321cf1ad300e845241593991b86e2e528ffc9709b90b2f58` |
| evidence.tar.gz | `9c6a2370c9f0112c02e63a843b4a006c35b60711f2cd0f1ddf70e1e9c00abe12` |
| verify.py | `bb89ce660fabf37c6cd908ee540467fe13e0c58d6c5202fccb554d9dcbfc36ce` |
| common.py | `57c5ec909ebcd720e3d4abfee61a9b4794201e8736b8b13c94aa169d7437761e` |
| verification.json | `21f94532d9892d314e624d92825c508d1824ddd8be872661ba1eb59da38169ab` |

The standalone verifier/helper are exact copies of the reviewed archived source
bodies. Trust in those stdlib readers and SHA256 collision resistance are
explicit assumptions. The packet retains original external-runtime locators;
verification does not require the old environments to exist. Live classes,
flags, aliases, warnings, counters, historical execution and hardware state
remain producer observations. See [REPORT.md](REPORT.md) for the boundaries.
