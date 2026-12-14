# Running checks from a public checkout

The Python and Rust sources, unit tests, primary benchmark harness, locked
dependencies, and selected study results live in this repository. Some
historical notes link into local experiment archives. The public repository
omits those large archives, machine-specific logs, wheels, local environments,
third-party source snapshots, and survey data. Historical commands which
expect an original frozen wheel or an absolute local path require the
original recording environment.

## Offline checks

The main Linux CI profile runs the complete suite on CPython 3.12.
On 3.11 and 3.13 use `uv run --no-sync python -m pytest tests -q --portable`.
The [profile list](../tests/conftest.py) reports entire native qualification
modules outside their interpreter or NumPy contract as skips. This also
excludes negative cases in those modules. These jobs exercise less than
the complete suite. Without the flag, several thousand historical
dispatch requirements fail outside the main profile. The
[portable science checks](../tests/test_portable_science.py) compare
public results, failure behavior and warnings with the actual installed
Astropy on all three interpreters. The unfiltered suite is still the
default. A green portable job cannot certify every fallback.

Global median absolute deviation has a stricter binary and system math
library allowlist. With a different build the ordinary public operation
must use Astropy. Register-level validation cases require a qualified
pair and are explicitly skipped elsewhere. An explicitly pinned release
validation still fails if its native identity is unknown.

After installing the locked environment from the [README](../README.md),
run the following commands from the repository root.

```sh
uv run --locked --no-sync python -m pytest -q
uv run --locked --no-sync python -m benchmarks.downstream_imports --output import-audit.json
uv run --locked --no-sync python -m benchmarks.run --tier smoke --repeats 3 --output benchmark-results/smoke.json
```

The import audit uses a [hash-pinned extraction](workflow-evidence/import-sites.json)
of 256 imports in 49 files. It resolves them again in the installed
environment. When all three original source archives are present, it
parses those files and checks their hashes. Partial archives are an
error. The larger [direct-call survey](benchmarks/development229/SURVEY.md)
has its own [package pins](benchmarks/development229/releases.json).

## Observations

The [SDSS DR7 catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
is an optional external fixture. See [provenance](sdss-dr7-quasar-benchmarks.md).
The real-data extraction test verifies the compressed SHA-256 before reading it.

```sh
mkdir -p benchmark-results/inputs
export RASTROPY_BENCHMARK_SDSS_DR7="$PWD/benchmark-results/inputs/sdss-dr7qso.dat.gz"
curl --fail --location --proto '=https' 'https://das.sdss.org/va/qsocat/dr7qso.dat.gz' -o "$RASTROPY_BENCHMARK_SDSS_DR7"
uv run --locked --no-sync python -m pytest -q tests/test_sky_search_benchmarks.py
```

The [ZTF catalog guide](ztf-benchmarks.md) describes the observed
photometry format. The [biweight design](benchmarks/development256/design.md)
documents the three catalog sizes and two CCD tasks. The [timing
journal](benchmarks/development256/raw/measure/workers.jsonl) includes
full measured samples and output hashes. It can be inspected without the
raw observations. Study numbers identify experiments, not package versions.
Do not treat a previous study's timings as measurements of a later checkout.
