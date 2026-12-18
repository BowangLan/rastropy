"""Check whether changing only NumPy CPU selection reproduces both stock images."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import host, require, sha

HERE = Path(__file__).resolve().parent


def snapshot(path):
    from importlib.metadata import version

    from photutils.datasets import make_100gaussians_image

    info = np.lib.introspect.opt_func_info(func_name="^exp$|^sin$|^cos$", signature="float64")
    image = make_100gaussians_image()
    require(
        image.shape == (300, 500) and image.dtype == np.float64 and np.isfinite(image).all(),
        "image",
    )
    require("rastropy" not in sys.modules, "reference only")
    np.save(path, image, allow_pickle=False)
    return dict(
        sha256=hashlib.sha256(image).hexdigest(),
        disabled=os.environ.get("NPY_DISABLE_CPU_FEATURES"),
        versions={k: version(k) for k in ("numpy", "astropy", "photutils", "scipy")},
        dispatch={k: v["dd"]["current"] for k, v in info.items()},
    )


def compare(out):
    results = {}
    images = []
    env = os.environ.copy()
    env.pop("NPY_DISABLE_CPU_FEATURES", None)
    for name in ("default", "reduced"):
        if name == "reduced":
            env["NPY_DISABLE_CPU_FEATURES"] = "X86_V4"
        path = out / (name + ".npy")
        require(not path.exists(), "new outputs required")
        raw = subprocess.check_output(
            [sys.executable, "-Bs", __file__, "--child", str(path)], env=env
        )
        results[name] = json.loads(raw)
        pixels = np.load(path, allow_pickle=False)
        require(hashlib.sha256(pixels).hexdigest() == results[name]["sha256"], "roundtrip")
        images.append(pixels)
    a, b = images
    mask = a.view("u8") != b.view("u8")
    return dict(
        host=host(),
        job=os.environ.get("GITHUB_RUN_ID"),
        script=sha(Path(__file__)),
        runs=results,
        changed=int(mask.sum()),
        max_abs=float(np.max(abs(a - b))),
        mask_sha256=hashlib.sha256(mask).hexdigest(),
    )


if __name__ == "__main__":
    value = snapshot(Path(sys.argv[2])) if sys.argv[1] == "--child" else compare(Path(sys.argv[1]))
    print(json.dumps(value, sort_keys=True, allow_nan=False))
