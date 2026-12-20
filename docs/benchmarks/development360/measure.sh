#!/usr/bin/env bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development360
consumer=docs/benchmarks/development269/consumer
task=$1
out=$(realpath -m "$2")
mkdir "$out"
mkdir "$out/inputs"
git diff --exit-code HEAD
git rev-parse HEAD
unset PYTHONOPTIMIZE PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
export MPLCONFIGDIR="$out/mpl"
fetch_input() {
    if [[ -n "${PIXEL_INPUTS:-}" ]]; then
        cp "$PIXEL_INPUTS/$1" "$out/inputs/$1"
    else
        curl -fsSL --proto '=https' --retry 3 --max-time 300 "$2" -o "$out/inputs/$1"
    fi
}
case "$task" in
    sky)
        fetch_input hi4pi.fits https://raw.githubusercontent.com/astropy/astropy-data/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits
        atlas=a4b82afb9b8337309500cc6892267709d8d50b4e
        if ! git cat-file -e "$atlas^{commit}" 2>/dev/null; then
            git fetch --no-tags --depth=1 https://github.com/BowangLan/rastropy.git "$atlas"
        fi
        for i in {0..7}; do
            git cat-file blob "$atlas:$i.fits.gz" > "$out/inputs/$i.fits.gz"
        done
        ;;
    map)
        fetch_input hhli.fits https://irsa.ipac.caltech.edu/data/Herschel/HHLI/images/01m/SpireParallel/0110m7303_1342198565_SpireParallel_L25_PMP350_SPG14.0.fits
        ;;
    medium|large|super)
        name=survey-ccds-90prime-dr9.fits.gz
        fetch_input "$name" "https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/$name"
        ;;
    *) exit 2 ;;
esac
(cd "$out/inputs" && sha256sum ./*)
UV_PROJECT_ENVIRONMENT="$out/tools" uv sync --locked --no-install-project --python 3.12.16
UV_PROJECT_ENVIRONMENT="$out/consumer" uv sync --locked --project "$consumer" --python "$out/tools/bin/python"
py="$out/consumer/bin/python"
"$out/tools/bin/maturin" build --release --locked --interpreter "$py" --out "$out/wheels"
uv pip install --no-deps --python "$py" --target "$out/site" --link-mode copy "$out"/wheels/*.whl
cmp "$out/site/rastropy/"*.so <(unzip -p "$out/wheels/"*.whl 'rastropy/*.so')
for f in _config _compat __init__ _frame_copy _wcs_components wcs/__init__ wcs/_axes wcs/utils; do
    cmp "$out/site/rastropy/$f.py" "src/rastropy/$f.py"
done
sha256sum "$out/wheels/"*.whl "$out/site/rastropy/"*.so
cpu=$("$py" -c 'import os; print(min(os.sched_getaffinity(0)))')
# Check the installed aliases in a separate process before starting any clocks.
PYTHONPATH="$out/site" "$py" -Bs - <<'CHECK'
from astropy.wcs import WCS, utils
from rastropy.wcs import utils as local
import rastropy as rt

original = utils.proj_plane_pixel_scales
assert local.proj_plane_pixel_scales is original
w = WCS(naxis=2)
w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
expected = original(w.celestial)
with rt.accelerate_wcs_axes(), rt.capture_dispatch() as calls:
    assert local.proj_plane_pixel_scales is utils.proj_plane_pixel_scales
    assert original is not utils.proj_plane_pixel_scales
    assert local.proj_plane_pixel_scales(w.celestial).tobytes() == expected.tobytes()
assert sum(v for k, v in calls.items() if k[1] == "rust") == 2
assert local.proj_plane_pixel_scales is utils.proj_plane_pixel_scales is original
CHECK
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -Bs "$study/run.py" "$out" "$task"
