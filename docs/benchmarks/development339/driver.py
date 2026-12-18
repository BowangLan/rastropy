"""Balanced, fresh processes for the original notebook and the supporting workloads."""

import os
import subprocess
import sys
from pathlib import Path

from study import CASES, HERE, ROOT, manifest, orders, paths, require, sha, transit


def trial(out, index, arm):
    dest = out / f"row-{index}-{arm}.json"
    imports = [str(ROOT)]
    if arm in transit.ENGINES:
        imports.insert(0, str(out / arm))
    subprocess.run(
        [
            sys.executable,
            "-Bs",
            str(HERE / "worker.py"),
            str(out),
            arm,
            "gate" if index == 0 else "time",
            str(dest),
        ],
        check=True,
        cwd=ROOT,
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(imports)),
    )
    return transit.read(dest)


def tables(out, record, dest):
    record["rounds"] = []
    paths(out)
    for index, order in enumerate(orders()):
        samples = {}
        for arm in order:
            v = samples[arm] = trial(out, index, arm)
            require(
                v["native"] == (record["native"]["current"] if arm in transit.ENGINES else None),
                "build",
            )
            require(v["cpus"] == record["host"]["cpus"] and v["arm"] == arm, "affinity")
            if not index and arm == "stock":
                first = v
            for case in CASES:
                row = v["rows"][case]
                require(row["sha256"] == first["rows"][case]["sha256"], "changed " + case)
                if not index and arm == "current":
                    hits = row["calls"].get("fits.Card.__getitem__|rust|scalar fields", 0)
                    require(hits, "no dispatch on " + case)
            print(
                index, arm, round(sum(r["wall"] for r in v["rows"].values()) / 1e9, 3), flush=True
            )
        record["rounds"].append(dict(index=index, order=order, samples=samples))
        transit.checkpoint(dest, record)
    paths(out)


def notebook(out, record, dest):
    sys.path.insert(0, str(transit.K))
    import measure

    # Keep the original benchmark launcher, observer and comparisons.
    # Redirect only the child entry point to this study's wrapper.
    measure.HERE = HERE
    transit.notebook(out, record, dest)
    for group in record["rounds"]:
        folder = out / "notebook" / f"round-{group['index']:02}"
        group["dispatch"] = {
            arm: transit.read(folder / arm / "units.json") for arm in transit.ENGINES
        }


def main(out, task):
    require(__debug__ and task in ("kepler", "tables"), "configuration")
    (wheel,) = (out / "wheels").glob("*.whl")
    binaries = {}
    for arm in transit.ENGINES:
        (binary,) = (out / arm / "rastropy").glob("_native*.so")
        binaries[arm] = sha(binary)
        for name in (
            "__init__.py",
            "_unit_text.py",
            "_config.py",
            "_fits_fields.py",
            "_fits_image.py",
            "_fits_columns.py",
        ):
            require(sha(binary.with_name(name)) == sha(ROOT / "src/rastropy" / name), name)
    require(len(set(binaries.values())) == 1, "one build")
    record = dict(
        job=os.environ.get("GITHUB_RUN_ID"),
        task=task,
        host=transit.host(),
        sources=manifest(),
        native=binaries,
        wheel=sha(wheel),
    )
    dest = out / "measurements.json"
    require(not dest.exists(), "fresh output")
    (notebook if task == "kepler" else tables)(out, record, dest)
    require(record["sources"] == manifest(), "source changes")
    record["complete"] = True
    transit.checkpoint(dest, record)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
