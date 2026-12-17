#!/usr/bin/env bash
# Supply pinned service responses before running the original timed driver.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
study=docs/benchmarks/development304
task=$1
out=$(realpath -m "$2")
if [[ "$task" == mosaic || "$task" == tiles ]]; then
    archive=743cc8066f5260f944bfd50dad56dee4de05727d
    if ! git cat-file -e "$archive^{commit}" 2>/dev/null; then
        git fetch --no-tags --depth=1 https://github.com/BowangLan/rastropy.git "$archive"
    fi
    test ! -e "$out/inputs"
    mkdir -p "$out/inputs"
    for file in sia.xml guide.rst; do
        git cat-file blob "$archive:$file" > "$out/inputs/$file"
    done
fi
exec bash "$study/measure.sh" "$task" "$out"
