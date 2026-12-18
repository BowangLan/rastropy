"""Use the matched-host Crab protocol and record the batched WStat sources."""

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
            ".github/workflows/crab-batch.yml",
            "docs/benchmarks/development320/run.py",
            "docs/benchmarks/development320/worker.py",
            "src/rastropy/_gammapy_grid.py",
            "src/rastropy/_gammapy_flux.py",
            "src/rastropy/_gammapy_joint.py",
            "src/rastropy/_gammapy_batch.py",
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
    rows = json.loads((output / "measurements.json").read_bytes())["results"]
    for row in rows:
        routes = row["calls"]
        if row["role"] in ("previous", "current"):
            assert routes[GRID] > 3000
            assert routes["gammapy.WStatFitStatistic.stat_sum_dataset|rust|joint spectrum"] > 0
        count = routes.get("gammapy.Datasets.stat_sum|rust|shared norm", 0)
        assert count > 0 if row["role"] == "current" else count == 0
