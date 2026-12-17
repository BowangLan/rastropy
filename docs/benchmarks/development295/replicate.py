"""Unscored full stock and six-scope notebook replay on a second CPU profile."""

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from study import HERE, ROOT, check, manifest, require, sha

from docs.benchmarks.development275.schedule import host


def run(path, out):
    out.mkdir()
    doc = dict(host=host(), sources=manifest(), rows={})
    doc["log10"] = np.lib.introspect.opt_func_info(func_name="^log10$")["log10"]["dd"]["current"]
    doc["driver"] = sha(HERE / "replicate.py")
    for arm in ("stock", "current"):
        imports = [str(ROOT)]
        if arm == "current":
            imports.insert(0, str(ROOT / "src"))
        dest = out / (arm + ".json")
        subprocess.run(
            [
                sys.executable,
                "-Bs",
                str(HERE / "worker.py"),
                "notebook",
                arm,
                str(path),
                str(dest),
                "gate",
            ],
            env=dict(os.environ, PYTHONPATH=os.pathsep.join(imports)),
            check=True,
            cwd=ROOT,
        )
        row = json.loads(dest.read_bytes())
        doc["rows"][arm] = row
        check("notebook", arm, row, doc["rows"]["stock"], True, row["native"])
        require(doc["host"]["cpus"] == row["cpus"], "affinity")
        print(arm, row["trace"], flush=True)
    require(doc["sources"] == manifest() and doc["host"] == host(), "changed environment")
    with (out / "replica.json").open("x") as f:
        json.dump(doc, f, allow_nan=False, sort_keys=True, indent=1)
        f.write("\n")


if __name__ == "__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:]))
