"""Replay the original 17 cells for dense path regression. No speed estimate."""

import json
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development278.run import K, compare_pair, read

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(K))
import measure  # noqa: E402


def replay(out, wheel):
    folder = out / "round-00"
    folder.mkdir(parents=True)
    measure.HERE = HERE.parent / "development353"
    visits = {
        arm: measure.sample(folder / arm, install)
        for arm, install in [("stock", None), ("current", wheel)]
    }
    check = compare_pair(folder, visits, "stock", "current")
    result = read(folder / "current/observations/result.json")
    require(len(result["cells"]) == 17, "notebook length")
    require(result["source_rewritten"] is False, "modified source")
    return dict(
        script=sha(Path(__file__)),
        observer=sha(measure.HERE / "replay.py"),
        driver=sha(K / "measure.py"),
        comparator=sha(K / "check_saved.py"),
        notebook=result["notebook"]["sha256"],
        frontend=result["frontend"],
        native=result["native"]["sha256"],
        dispatch=result["candidate_dispatch"],
        plots=check["inline_pngs_reference"],
        cells=result["units_completed"],
        checks=check,
    )


if __name__ == "__main__":
    print(json.dumps(replay(*(Path(p).resolve() for p in sys.argv[1:])), indent=2))
