"""Identify where stock predictions change under NumPy CPU dispatch."""

import base64
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from numpy._core import _multiarray_umath as core

HERE = Path(__file__).resolve().parent
FLAGS = ("X86_V4", "AVX512_ICL", "AVX512_SPR")


def run(folder):
    folder.mkdir()
    detected = [k for k in core.__cpu_dispatch__ if core.__cpu_features__[k]]
    disable = [f for f in FLAGS if f in detected]
    modes = {"default": [], "repeat": []}
    if disable:
        modes["limited"] = disable
    records = {}
    logarithm = {}
    cpu = next(
        line.split(":", 1)[1].strip()
        for line in Path("/proc/cpuinfo").read_text().splitlines()
        if line.startswith("model name")
    )
    for label, flags in modes.items():
        env = dict(os.environ)
        env.pop("NPY_DISABLE_CPU_FEATURES", None)
        if flags:
            env["NPY_DISABLE_CPU_FEATURES"] = ",".join(flags)
        probe = (
            "import numpy as np; "
            "print(np.lib.introspect.opt_func_info(func_name='^log10$')['log10']['dd']['current'])"
        )
        logarithm[label] = subprocess.check_output(
            [sys.executable, "-Bs", "-c", probe], env=env, text=True
        ).strip()
        raw = subprocess.check_output(
            [sys.executable, "-Bs", str(HERE / "distances.py"), str(HERE)], env=env
        )
        records[label] = json.loads(raw)
        (folder / (label + ".json")).write_bytes(raw)
    if records.pop("repeat") != records["default"]:
        raise ValueError("uncontrolled same-host difference")
    local = json.loads((HERE / "local.json").read_bytes())
    for mode, data in records.items():
        for task, result in data.items():
            expected = local[task]
            diffs = {
                k: int(np.count_nonzero(np.array(result[k]) != expected[k]))
                for k in ("arguments", "logs", "interpolated")
            }
            print(
                mode,
                task,
                "matches timed",
                result["matches_job"],
                "same grids",
                result["grids"] == expected["grids"],
                diffs,
            )
    doc = dict(
        logarithm=logarithm,
        cpu=cpu,
        numpy=np.__version__,
        detected=detected,
        disable=disable,
        records=records,
        run=os.environ.get("GITHUB_RUN_ID"),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    )
    payload = (json.dumps(doc, sort_keys=True, allow_nan=False, indent=1) + "\n").encode()
    (folder / "cpu.json").write_bytes(payload)
    print("LENSPROFILE_SHA256", hashlib.sha256(payload).hexdigest())
    packed = base64.b64encode(gzip.compress(payload, mtime=0)).decode()
    for i in range(0, len(packed), 900):
        print("LENSPROFILE_RECORDS", i // 900, packed[i : i + 900])


if __name__ == "__main__":
    run(Path(sys.argv[1]))
