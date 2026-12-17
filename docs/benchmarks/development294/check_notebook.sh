#!/usr/bin/env bash
# Run from the root of a Linux source checkout.
set -euo pipefail
unset PYTHONPATH PYO3_PYTHON UV_PROJECT_ENVIRONMENT SOURCE_DATE_EPOCH
study=docs/benchmarks/development294
notebook=docs/benchmarks/development215/notebook
output=${1:?expected a new directory for the notebook captures}
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --locked --no-sync python -B docs/benchmarks/development272/kepler_inputs.py
uv sync --locked --project "$notebook" --python "$PWD/.venv/bin/python"
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" uv run --locked --no-sync --project "$notebook" python -s -B "$study/notebook_check.py" "$output"
cmp "$output/notebook.json" "$study/notebook.json"
