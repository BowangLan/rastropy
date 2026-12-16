#!/usr/bin/env bash
# Run from the repository root. Arguments are the installed uv project,
# the directory holding the three input files and a new output directory.
set -euo pipefail
project=$(realpath "$1")
samples=$(realpath "$2")
out=$(realpath -m "$3")
mkdir "$out"
study=docs/benchmarks/development289
export PYTHONPATH="$PWD" PYTHONHASHSEED=0 MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
unset RASTROPY_DISABLE_ACCELERATION
for api in 1.14.0 1.14.1; do
    for numerical in old new; do
        pair=(--with numpy==2.4.6 --with scipy==1.17.1)
        if [[ "$numerical" = new ]]; then
            pair=(--with numpy==2.5.5 --with scipy==1.18.1)
        fi
        for arm in stock current; do
            echo "$api $numerical $arm" >&2
            uv run --locked --no-sync --project "$project" --with "lenstronomy==$api" \
                "${pair[@]}" python -B "$study/profiles.py" "$samples" "$arm" \
                > "$out/$api-$numerical-$arm.json"
        done
    done
done
uv run --locked --no-sync --project "$project" python -B "$study/profiles.py" "$out"
