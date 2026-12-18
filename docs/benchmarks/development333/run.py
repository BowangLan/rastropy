"""Use the matched-host Crab protocol and record the joint spectrum fitting sources."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from docs.benchmarks.development320 import run as matched  # noqa: E402

GRID = "gammapy.ParameterSensitivityEstimator.ts_asimov|rust|grid"


def sources():
    paths = [HERE / p for p in matched.FILES]
    paths.extend(matched.PRIOR / p for p in matched.OBSERVER)
    paths.extend(ROOT / p for p in matched.IMPLEMENTATION if not p.endswith(".yml"))
    paths.extend(
        ROOT / p
        for p in (
            ".github/workflows/crab-joint.yml",
            "docs/benchmarks/development320/run.py",
            "docs/benchmarks/development320/worker.py",
            "src/rastropy/_gammapy_grid.py",
            "src/rastropy/_gammapy_flux.py",
            "src/rastropy/_gammapy_joint.py",
            "rust/src/flux_stat.rs",
        )
    )
    return {str(p.relative_to(ROOT)): matched.sha(p) for p in paths}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    import json

    output = Path(sys.argv[1]).resolve()
    matched.HERE = HERE
    matched.sources = sources
    matched.evaluate(output, int(sys.argv[2]))
    for row in json.loads((output / "measurements.json").read_bytes())["results"]:
        count = row["calls"].get(GRID, 0)
        if row["role"] in ("current", "previous"):
            assert count > 3000
        else:
            assert count == 0
        for key in (
            "gammapy.WStatFitStatistic.stat_sum_dataset|rust|joint spectrum",
            "gammapy.MapEvaluator.compute_flux_spectral|reuse|joint spectrum",
            "gammapy.Datasets.models|rust|joint spectrum",
        ):
            hits = row["calls"].get(key, 0)
            assert hits > 0 if row["role"] == "current" else hits == 0
