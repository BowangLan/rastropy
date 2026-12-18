"""Use the matched-host Crab protocol and record the Minuit sources."""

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
            ".github/workflows/crab-minuit.yml",
            "docs/benchmarks/development320/run.py",
            "docs/benchmarks/development320/worker.py",
            "src/rastropy/_gammapy_grid.py",
            "src/rastropy/_gammapy_flux.py",
            "src/rastropy/_gammapy_joint.py",
            "src/rastropy/_gammapy_batch.py",
            "rust/src/flux_stat.rs",
            "rust/src/region_copy.rs",
            "rust/src/wcs_components.rs",
            "rust/src/frame_copy.rs",
            "src/rastropy/_frame_copy.py",
            "src/rastropy/_wcs_components.py",
            "src/rastropy/_gammapy_regions.py",
            "src/rastropy/_gammapy_maps.py",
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
            assert routes["gammapy.Datasets.stat_sum|rust|shared norm"] > 0
        hits = routes.get("gammapy.RegionGeom._init_copy|rust|CompoundSkyRegion", 0)
        assert hits > 0 if row["role"] in ("previous", "current") else hits == 0
        native = "wcs.deepcopy|rust|celestial components"
        assert (routes.get(native, 0) > 0) == (row["role"] in ("previous", "current"))
        copied = routes.get("gammapy.RegionNDMap._init_copy|rust|geometry", 0)
        assert (copied > 0) == (row["role"] in ("previous", "current"))
        hits = routes.get("gammapy.Datasets.stat_sum|rust|minuit norm", 0)
        assert (
            (0 < hits <= sum(v[3] for v in row["optimizations"]))
            if row["role"] == "current"
            else hits == 0
        )
        assert [(v[0], v[3]) for v in row["optimizations"]] == [
            (v[0], v[3]) for v in rows[0]["optimizations"]
        ]
