"""Use the registered Kepler-69 notebook and compare the same wheel with plotting off and on."""

import os
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development278 import run as transit
from docs.benchmarks.development339.study import manifest as prior

HERE = Path(__file__).resolve().parent
FILES = ("driver.py", "measure.sh", "replay.py", "METHOD.md")
CHANGED = (
    "src/rastropy/_plot_legends.py",
    "rust/src/plot.rs",
    ".github/workflows/kepler-plots.yml",
)
PREVIOUS = "5e61f8fb09155950fcdf5bc2248b49d26f1200ea"


def manifest():
    paths = [
        *(HERE / f for f in FILES),
        *(ROOT / f for f in CHANGED),
        ROOT / "docs/benchmarks/development339/study.py",
    ]
    return {**prior(), **{str(p.relative_to(ROOT)): sha(p) for p in paths}}


def main(out):
    require(__debug__, "assertions required")
    sys.path.insert(0, str(transit.K))
    import measure

    measure.HERE = HERE
    (wheel,) = (out / "wheels").glob("*.whl")
    binaries = {}
    for arm in transit.ENGINES:
        (binary,) = (out / arm / "rastropy").glob("_native*.so")
        binaries[arm] = sha(binary)
        for name in (
            "_plot_legends.py",
            "__init__.py",
            "_config.py",
            "_fits_fields.py",
            "_unit_text.py",
            "_bls_scope.py",
        ):
            require(sha(binary.with_name(name)) == sha(ROOT / "src/rastropy" / name), name)
    require(len(set(binaries.values())) == 1, "one build")
    record = dict(
        job=os.environ.get("GITHUB_RUN_ID"),
        task="kepler",
        host=host(),
        sources=manifest(),
        native=binaries,
        wheel=sha(wheel),
        baseline=PREVIOUS,
    )
    dest = out / "measurements.json"
    require(not dest.exists(), "fresh output")
    transit.notebook(out, record, dest)
    for group in record["rounds"]:
        folder = out / "notebook" / f"round-{group['index']:02}"
        group["dispatch"] = {
            arm: transit.read(folder / arm / "units.json") for arm in transit.ENGINES
        }
    require(record["sources"] == manifest(), "source changes")
    record["complete"] = True
    transit.checkpoint(dest, record)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
