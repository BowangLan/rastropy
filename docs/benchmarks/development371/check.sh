#!/usr/bin/env bash
# Run from a synchronized uv environment. No archive access is required.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH="$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
uv run --locked --no-sync python -B - <<'PY'
import astropy
import numpy as np
import platform
from rastropy import _fits_getheader as headers
if not (headers._SUPPORTED and headers.common._SUPPORTED):
    raise RuntimeError("Use the locked Linux build with an ordinary CPython interpreter")
print(platform.python_version(), astropy.__version__, np.__version__)
PY
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
for number in 369 370; do
    study=docs/benchmarks/development$number
    uv run --locked --no-sync python -B "$study/screen.py"
    arms=(stock ordinary fixed)
    if [[ $number == 370 ]]; then
        uv run --locked --no-sync python -B "$study/installed.py"
        arms=(stock scope)
    fi
    for arm in "${arms[@]}"; do
        uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$number-$arm.json"
        cmp "$out/$number-stock.json" "$out/$number-$arm.json"
    done
done
