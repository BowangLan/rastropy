# Reproduce the detector comparisons

Run from the repository root with uv and the locked CPython 3.12 environment.
The archived wheel targets CPython 3.12 on x86-64 Linux with glibc 2.38
or later. Use the retained wheel for the recorded native digest. A locally
built extension can have a different digest. The audit refuses optimized
Python because checks use assertions.

## Inputs

Download the public [Horsehead image](https://github.com/astropy/astropy-data/blob/268364ef8954367a4d3defadd6bf5fc8b1445542/tutorials/FITS-images/HorseHead.fits)
and the [LFC teaching data](https://doi.org/10.5281/zenodo.3254683) by
Erik Tollerud and Matthew Craig, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Acquisition record](lfc-acquisition.json) and [hashes](inputs.json)
identify the originals. This study selects 14 unmodified detector frames
and computes binned products and checksums. It makes no calibration
claim. Original FITS files remain outside this evidence folder.

```sh
O=docs/benchmarks/development227
B=benchmark-results/inputs
mkdir -p "$B"
test -f "$B/HorseHead.fits" || curl -fL \
  https://raw.githubusercontent.com/astropy/astropy-data/268364ef8954367a4d3defadd6bf5fc8b1445542/tutorials/FITS-images/HorseHead.fits \
  -o "$B/HorseHead.fits"
test -f "$B/example-cryo-LFC.tar.bz2" || curl -fL \
  https://zenodo.org/api/records/3254683/files/example-cryo-LFC.tar.bz2/content \
  -o "$B/example-cryo-LFC.tar.bz2"
uv run --locked python -B "$O/inputs.py" "$B/example-cryo-LFC.tar.bz2"
```

The helper checks the archive digest before streaming selected regular
files into `benchmark-results/inputs/lfc227`. Existing images must match.
The audit independently verifies each file hash and parses the primary
image. Archived controls with an identical output blob share one copy
under `primary/blobs`.

## Verify retained evidence

```sh
(cd "$O" && sha256sum -c SHA256SUMS)
uv run --locked --no-sync python -B "$O/verify.py"
uv run --locked --no-sync --with z3-solver==4.15.4.0 python -B "$O/prove.py"
uv run --locked --no-sync python -B -m pytest -p no:cacheprovider -q "$O/test_verify.py"
uv run --locked --no-sync python -B "$O/metrics.py"
uv run --locked --no-sync python -B "$O/check_chart.py"
```

The last check requires Node. The local import check needs the original
Astropy 7.2.4 block test file from the locked distribution. The verifier checks source and test archives,
wheel and sdist contents, rebuild hashes, case manifests, journals, raw
sample order, confidence intervals, memory records, science outputs,
suite XML, dispatch and observed inputs. The separate solver check reruns
the model. The [36 corruption tests](test_verify.py) exercise the verifier.

## New measurements

Use a new directory for each command. The retained drivers expect Linux
CPU IDs 0 and 1. They install the wheel into an isolated target and verify
the archived harness. The array runs require the root project dependencies
in the uv cache. Client drivers create separate environments from the
retained project and lock files. A first client sync may need the network.
No original recordings are overwritten.

```sh
R=$(mktemp -d)
for group in smoke edges horsehead detectors ccdproc photutils
do
  uv run --locked --no-sync python -B "$O/replay.py" "$group" "$R/$group"
done
```

`smoke` exercises the archived harness with one round and supplies no
speed conclusion. `edges` repeats the 18,000 randomized reductions.
The other four groups use the recorded schedules. Hardware, cache state
and competing activity affect fresh timings. Use the same two reference
roles and keep unstable results. [campaign.py](campaign.py) uses 3,072 MiB
and 1,800 seconds as per-case limits. [downstream.py](downstream.py)
keeps all 14 CCDData objects in memory and records process high-water
RSS. Allow space for raw images, wheel installations, control outputs and
client environments.

```sh
PYTHONPATH="$R/smoke/wheel-install" uv run --locked --no-sync \
  python -B "$O/enumerate_blocks.py" > "$R/cells.json"
cmp "$R/cells.json" "$O/raw/enumerated.json"
```

## Test and build provenance

The [initial tests](tests.tar.gz) and [final tests](retested.tar.gz) differ
in three modules. The [source snapshot](sources.tar.gz) contains the 131
files bound to the generic reports. The wheel and source distribution
are archived beside them. The source distribution contains 105 regular
files. Maturin may populate the Cargo readme key. Verification compares
the parsed Cargo manifest allowing only that change.

The historical build, clean rebuild and test launchers retain the original
directory and environment choices. They are records of the campaign and
some create exclusive output files. For a new current-tree build use the
[repository instructions](../../../README.md). The recorded full suite
also used a local Kepler file, the pinned Lightkurve dependencies and a
matching editable extension for isolated import subprocesses. The main
test process checked its wheel path. The extension in the source tree was
byte-identical to the wheel extension. The upstream launcher overlays
pytest from the root environment. For separate test counts, see
[the audit](AUDIT.json) and [failure history](PROOF.md#failures-and-remaining-obligations).
