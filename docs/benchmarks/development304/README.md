# Preparing celestial WCS headers in Rust

[Measurements](REPORT.md) · [Interactive comparison](results.html) · [Protocol](METHOD.md) · [Proof and open obligations](PROOF.md)

WCS construction occurs in eight of the ten projects in the
[public code survey](../development229/SURVEY.md). The scanner prepares
the two private WCSLIB inputs in one pass over standard FITS cards.
It also places forward and inverse SIP coefficients into fresh arrays.
It avoids creating two Python Headers and repeatedly deleting cards.
The original Astropy routines still create the projection, apply fixes
and evaluate distortions.

On the final measured version, constructing a WCS from a TESS Header
took 0.807 ms versus 8.286 ms in stock Astropy. Across 12 paired rounds
the median ratio was 10.23×. The complete FITS-to-ECSV operation took
60.2 ms versus 164.7 ms, a 2.73× paired ratio. All 80 sky corners and
the output file matched. This is a metadata workflow. It reads no pixel
arrays. The M17 guide separately exercises pixel processing.

## Use the constructor

The local import `from rastropy.wcs import WCS` accelerates eligible
headers automatically. Keep the original Astropy class in existing
code by using the main-thread scope.

```python
from astropy.io import fits
from astropy.wcs import WCS
from rastropy import accelerate_wcs_headers, capture_dispatch

with capture_dispatch() as counts, accelerate_wcs_headers():
    with fits.open("image.fits") as hdus:
        wcs = WCS(hdus[1].header, fobj=hdus)
        footprint = wcs.calc_footprint(center=False)
print(counts)
```

The [TESS example](../../../examples/tess_footprints.py) accepts one or
more full-frame images. Run it in the [locked environment](../../../README.md#install-with-uv)
and choose a new ECSV path.

```sh
uv run python -m rastropy --scope wcs-headers --audit examples/tess_footprints.py corners.ecsv "$TESS_DIR"/*_ffic.fits
```

`wcs.init` with reason `SIP` or `image` records a successful accelerated
construction. Delegation leaves this counter unchanged. The scope
restores the initializer on exit. Set `RASTROPY_DISABLE_ACCELERATION=1`
to force the reference implementation.

## Reproduce and check

Use a clean checkout, Rust, uv and a Linux host with at least two
logical CPUs for the guide. The complete series needs several gigabytes
of free space and network access for package and input downloads.
Each task creates a fresh wheel and validates the observations it uses.

```sh
study=docs/benchmarks/development304
base=$(mktemp -d)
for task in kepler tiles tess raw export mosaic
do
    bash "$study/replay.sh" "$task" "$base/$task"
done
```

The [first five final measurements](https://github.com/BowangLan/rastropy/actions/runs/50105093210)
used the original driver. The M17 job in that run and its retry both
timed out before timing, while trying to collect a remaining service
response. The [guide replay](https://github.com/BowangLan/rastropy/actions/runs/50106184733)
adds [replay.sh](replay.sh) to supply the [frozen inputs](https://github.com/BowangLan/rastropy/tree/743cc8066f5260f944bfd50dad56dee4de05727d)
before that same driver runs. The original SHA-256 manifest is checked
in both cases. With full Git history, `audit.py --git` verifies every
recorded source hash and that only the workflow file and preparation
script changed between these commits. The [earlier campaign](https://github.com/BowangLan/rastropy/actions/runs/50104035278)
is retained in `first/` for comparison. No incomplete timing rows enter
the report.

```sh
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -m pytest -q tests/test_wcs_headers.py
uv run --locked --no-sync python -B "$study/keywords.py"
uv run --locked --no-sync python -B "$study/qualify.py" --kepler --tess "$base/tess" --tiles "$base/tiles/inputs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
for arm in stock scope
do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$base/$arm.json"
done
cmp "$base/stock.json" "$base/scope.json"
```

Omit `--git` in a shallow clone. The standard audit verifies the published
measurements independently of running a new timing campaign. The clocks
on other hosts will differ.
