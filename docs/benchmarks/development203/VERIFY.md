# Verify development203 evidence

The packet verifies saved bytes and recomputes diagnostic observations. It does
not reexecute astronomy, prove all-domain parity, or qualify speed/coverage.
All14 A/A screens failed and the strict full-state gate remains unresolved.

Expected manifest SHA256:
`c4d9530923e24b2d4efc2a00e7aad6484d29f73b8d1941d34fa333933a1fc944`

Expected verifier source SHA256:
`668374d9bb6bb0677d8b0cceabdde0835ad4c342ff484f12db74bb417b696e51`

From this directory (or after extracting the bundle), run:

```sh
uv run --no-project --python 3.12 python -B -S packet02/tools/verify.py \
  --packet packet02 \
  --expected-manifest-sha256 c4d9530923e24b2d4efc2a00e7aad6484d29f73b8d1941d34fa333933a1fc944 \
  --output /tmp/rastropy203-fresh-verification.json
```

The output must be fresh and outside the immutable packet. Python's standard
library is sufficient; no Astropy/NumPy import or original workspace is needed.
The expected hashes require a trusted external source; a malicious replacement
verifier cannot authenticate itself. Actually used support files are also bound
to archived hashes before import. The bundle includes the exact official Kepler
FITS input, core lockfiles and optional Lightkurve uv profile as CAS bodies.

The local `verification.json`, `publication-check.json` and posthoc controller
records retain the successful relocated run, Python-level file-access audit,
three deliberate corruptions, and earlier failed packaging/cache configuration.
All failed packet01 object bodies occur in packet02; its exact earlier manifest
is retained in posthoc. Runtime/dependency binaries are historical locators,
not a bundled execution environment. Scope/function/native execution and live
object observations remain source-bound producer evidence.
