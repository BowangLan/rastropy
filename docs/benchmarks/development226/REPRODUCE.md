# Reproduce the sky distance study

Use the project root and Python 3.12 on x86-64 Linux with glibc 2.38 or
newer. The archived wheel is a development build. Its package version is
shared with earlier builds, so use the SHA-256 digest for identification.
No publication to a package index is required.

## Check the evidence

The checkout contains the SDSS file and the four H.E.S.S. observations.
The external ZTF shard is 247,489,315 bytes. The block below checks the
local cache first. On a cache miss it verifies the publisher download
before moving it into place. The [DR24 release notes](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf)
describe the columns and usage acknowledgements.

```sh
O=docs/benchmarks/development226
uv sync --locked --extra benchmark-data
z=benchmark-results/inputs/ztf-dr24-npix558.parquet
hash=d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30
mkdir -p benchmark-results/inputs
if [ ! -e "$z" ]; then
    tmp=$(mktemp benchmark-results/inputs/ztf.XXXXXX)
    curl --fail --location --output "$tmp" \
        https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet &&
        printf '%s  %s\n' "$hash" "$tmp" | sha256sum --check - &&
        mv "$tmp" "$z"
fi
printf '%s  %s\n' "$hash" "$z" | sha256sum --check -
(cd "$O" && sha256sum --check --quiet SHA256SUMS)
uv run --locked --no-sync python -B "$O/verify.py"
uv run --locked --no-sync python -B "$O/metrics.py"
uv run --locked --no-sync python -B -m pytest -p no:cacheprovider -q "$O/test_verify.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/prove.py"
uv run --locked --no-sync python -B "$O/check_chart.py"
```

The chart check needs Node. The independent audit needs Python, NumPy
and PyArrow. It does not import Rastropy or the benchmark runner. It
compares the archived wheel and source distribution against the 127-file
source snapshot, including the rebuilt package payloads. Control outputs
that have identical bytes share a copy in the primary manifest directory.
[Checksums](SHA256SUMS) are unsigned and assume a trusted checkout.
Do not use Python optimization flags, as the checks rely on assertions.

## New runs

[replay.py](replay.py) extracts the source snapshot, checks its identity,
installs the wheel with uv into an unused output directory and invokes
the driver. Use a warmed dependency cache and run one group at a time.
The timed drivers require Linux CPU indices 1 and 2. The limits driver
caps its virtual address space at 2,304 MiB. All commands below use
the same shell variables as above.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -B "$O/replay.py" check "$out/check"
cmp "$out/check/differential.json" "$O/raw/differential.json"
uv run --locked --no-sync python -B "$O/replay.py" limits "$out/limits"
uv run --locked --no-sync python -B "$O/replay.py" distances "$out/distances"
uv run --locked --no-sync python -B "$O/replay.py" survey "$out/survey"
uv run --locked --no-sync python -B "$O/replay.py" ztf "$out/ztf"
uv run --locked --no-sync --with astroplan==0.10.1 python -B "$O/replay.py" schedule "$out/schedule"
```

The Astroplan run used a prebuilt local 0.10.1 wheel, the bundled IERS B
table with downloads disabled and the coordinates in [schedule.py](schedule.py).
The scheduler source and IERS digests must match for state replay.
For Gammapy use the [recorded environment](../development225/gammapy-project.toml.txt)
and its [lock](../development225/gammapy-uv.lock.txt). The original profile
references a local wheel. The portable recipe substitutes the same
upstream version, which can change transitive dependencies.

```sh
mkdir "$out/gammapy"
sed 's|gammapy @ file:///[^"]*|gammapy==2.2|' "$O/../development225/gammapy-project.toml.txt" > "$out/gammapy/pyproject.toml"
uv sync --project "$out/gammapy"
uv run --project "$out/gammapy" --no-sync python -B "$O/replay.py" events "$out/events"
```

The harness fixes seeds, data, roles and checks. Elapsed times, RSS and
source locations vary by host. The original campaign used different CPUs
for concurrent groups. For new performance decisions, prefer an idle
host and preserve all runs including unstable reference controls.

## Build and test the current tree

```sh
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -m pytest -q tests/test_vincenty.py tests/test_sky_batch_benchmarks.py tests/test_time_coord_deep.py
PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked
```

[dist.sh](dist.sh) and [rebuild.sh](rebuild.sh) record the wheel and
source build. [qualify.sh](qualify.sh) and [pin.py](pin.py) capture the
pre-registration test of the changed binary against the MAD suite.
The pin script expects the source before registration. Running it on
the updated tree will reject the duplicate. [full.sh](full.sh) and
[suites.py](suites.py) capture full runs with the Kepler fixture and
isolated Lightkurve dependencies on the recording machine. Those paths
are host-specific. The initial and retested suite sources are separate.
The verifier matches each JUnit test identity and multiplicity across
the three groups. The package payload stayed fixed.

These build and collection scripts target the original local paths.
Use a fresh checkout and fresh output folders for new measurements.
The source, toolchain and module digests determine which evidence can
be compared directly. Never replace archived outputs with a new run.
