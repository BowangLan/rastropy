"""Cross-machine control. Run the stock guide under different CPU dispatch settings."""

import io
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

from run import HERE, canonical, digest

from benchmarks import ccd_reduction as c
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development281.blas_probe import FLAGS, initialize


def worker(folder, tag):
    info = initialize(tag[0] == "1", tag[1] == "1")
    import numpy as np

    raw = c._guide_run(c._blocks(folder / "reduction_toolbox.rst"))
    require("rastropy" not in sys.modules, "must be independent")
    arrays = {}
    for name, v in raw.items():
        stream = io.BytesIO()
        np.save(stream, v, allow_pickle=False)
        arrays[name] = digest(stream.getbuffer())
    np.savez(folder / f"{tag}.npz", **raw)
    print(json.dumps(dict(arrays=arrays, info=info)))


def compare(folder, tag, current, base):
    import numpy as np

    def counts(x, y):
        require(x.shape == y.shape, "length")
        changed = np.count_nonzero(x != y)
        if changed == 0:
            return {}
        u, v = x.view("f8"), y.view("f8")
        finite = np.isfinite(u) & np.isfinite(v)
        require(np.array_equal(u[~finite].view("u8"), v[~finite].view("u8")), "special values")
        return dict(
            pixels=int(np.count_nonzero(u.view("u8") != v.view("u8"))),
            max_absolute=float(np.max(np.abs(u[finite] - v[finite]))),
        )

    with np.load(folder / "000.npz") as a, np.load(folder / f"{tag}.npz") as b:
        diff = {}
        for k, v in current.items():
            if v == base[k]:
                continue
            require(k.endswith((".data", ".sigma")), f"unexpected change in {k}")
            diff[k] = counts(a[k], b[k])
        return diff


def probe(folder):
    for key in ("NPY_DISABLE_CPU_FEATURES", "OPENBLAS_CORETYPE"):
        require(key not in os.environ, key)
    cmd = [sys.executable, "-sB", __file__, str(folder)]

    def child(tag, disable=""):
        env = dict(os.environ)
        if disable:
            env["NPY_DISABLE_CPU_FEATURES"] = disable
        return json.loads(subprocess.check_output([*cmd, tag], env=env))

    first = child("000")
    info = first["info"]
    disable = ",".join(f for f in info["features"] if f in FLAGS)
    choices = ["0" if info[p]["core"] == "Haswell" else "01" for p in ("numpy", "scipy")]
    choices.append("01" if disable else "0")
    data = dict(host=host(), driver=sha(Path(__file__)), records={})
    old = json.loads((HERE.parent / "development267/measurements.json").read_bytes())
    past = old["records"][0]["gate"]["arrays"]["astropy"]
    timed = json.loads((HERE / "guide.json").read_bytes())["guide"]["gate"]["reduction"]["arrays"]
    for bits in itertools.product(*choices):
        tag = "".join(bits)
        row = child(tag, disable if bits[-1] == "1" else "")
        if tag == "000":
            require(row == first, "stock replay changed")
        row["delta"] = compare(folder, tag, row["arrays"], first["arrays"])
        data["records"][tag] = row
        print(
            tag,
            len(row["delta"]),
            "changed. Historical",
            row["arrays"] == past,
            "timed",
            row["arrays"] == timed,
            flush=True,
        )
    out = folder / "records"
    out.mkdir(exist_ok=True)
    (out / "reference.json").write_bytes(canonical(data) + b"\n")


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 3:
        worker(folder, sys.argv[2])
    else:
        probe(folder)
