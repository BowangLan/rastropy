#!/usr/bin/env bash
# Linux x86-64. Give each job a fresh output directory.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
out=$(realpath -m "$1")
tier=$2
case "$tier" in medium|large|super) ;; *) exit 1 ;; esac
study=docs/benchmarks/development309
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT PYTHONOPTIMIZE RASTROPY_DISABLE_ACCELERATION
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg SOURCE_DATE_EPOCH=1483228800
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
cpu=$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')
mkdir -p "$out"
file=${SDSS_SUPERSET:-"$out/Superset_DR12Q.fits"}
checksum=199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84
if [[ ! -e "$file" && -z "${SDSS_SUPERSET:-}" ]]; then
  partial=$(mktemp "$out/superset.XXXXXXXX")
  trap 'rm -f "$partial"' EXIT
  for host in dev-mirror.sdss.org data.sdss.org; do
    url="https://$host/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits"
    if curl --proto '=https' --retry 2 --connect-timeout 15 --max-time 480 -fsSL "$url" -o "$partial" &&
       echo "$checksum  $partial" | sha256sum -c -; then
      mv "$partial" "$file"
      break
    fi
  done
fi
echo "$checksum  $file" | sha256sum -c -
uv sync --locked --python 3.12.16 --no-install-project
py=$root/.venv/bin/python
.venv/bin/maturin build --locked --release --interpreter "$py" --out "$out/wheel"
uv --no-cache pip install --no-deps --link-mode copy --target "$out/current" "$out/wheel/"*.whl
cmp "$out/current/rastropy/"*.so <(unzip -p "$out/wheel/"*.whl 'rastropy/*.so')
export PYTHONPATH="$root"
exec taskset -c "$cpu" "$py" -B "$study/run.py" "$out" "$tier" "$file"
