"""Repeat the unmodified Astropy matching call in different NumPy CPU modes."""

import json
import os
import subprocess
import sys
from pathlib import Path

from run import BLOCKS, COUNTS, canonical, digest, prepare

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development281.blas_probe import FLAGS


def single(folder, mode):
    import astropy
    import erfa
    import numpy as np
    import scipy
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    cpu = np._core._multiarray_umath
    features = [key for key in cpu.__cpu_dispatch__ if cpu.__cpu_features__.get(key)]

    def load(key):
        return np.load(folder / (key + ".npy"), allow_pickle=False, mmap_mode="r")

    band, ra, dec = map(load, ("filterid", "objra", "objdec"))

    def cat(b):
        mask = band == b
        return SkyCoord(ra[mask].astype(float), dec[mask].astype(float), unit=u.deg)

    index, sep, dist = cat(1).match_to_catalog_sky(cat(2))
    mask = sep < 1 * u.arcsec
    require("rastropy" not in sys.modules and sep.unit is u.deg, "stock isolation")
    np.save(folder / (mode + ".npy"), sep.value, allow_pickle=False)
    print(
        json.dumps(
            dict(
                features=features,
                umath=sha(Path(cpu.__file__)),
                versions={p.__name__: p.__version__ for p in (astropy, erfa, np, scipy)},
                arrays=[digest(np.ascontiguousarray(x)) for x in (index, sep, dist, mask)],
                kept=int(mask.sum()),
            )
        )
    )


def probe(folder, inputs):
    require("NPY_DISABLE_CPU_FEATURES" not in os.environ, "inherited CPU override")
    import numpy as np

    doc = dict(host=host(), source=sha(Path(__file__)), records={})
    for tier in BLOCKS:
        files = prepare(folder, tier, inputs)
        entry = doc["records"][tier] = dict(files=files)
        dropped = []
        for mode in ("default", "limited"):
            env = dict(os.environ)
            if mode == "limited" and dropped:
                env["NPY_DISABLE_CPU_FEATURES"] = ",".join(dropped)
            cmd = [sys.executable, "-sB", __file__, str(folder), "--child", mode]
            result = json.loads(subprocess.check_output(cmd, env=env))
            require(result["kept"] == COUNTS[tier][2], "pair count")
            entry[mode] = result
            if mode == "default":
                dropped = [f for f in result["features"] if f in (*FLAGS, "X86_V3")]
            else:
                require(not set(dropped).intersection(result["features"]), "CPU control")
        a, b = [
            np.load(folder / (mode + ".npy"), allow_pickle=False) for mode in ("default", "limited")
        ]
        np.save(folder / (tier + ".npy"), a, allow_pickle=False)
        for x in (a, b):
            require(
                x.shape == (COUNTS[tier][0],)
                and x.dtype == np.float64
                and np.isfinite(x).all()
                and (x >= 0).all()
                and not np.signbit(x).any(),
                "separations",
            )
        entry["delta"] = dict(
            changed=int(np.count_nonzero(a != b)),
            max_deg=float(np.max(np.abs(a - b))),
            max_ulp=int(np.max(np.abs(a.view("i8") - b.view("i8")))),
        )
        print(tier, entry["delta"], flush=True)
    raw = canonical(doc)
    (folder / "reference.json").write_bytes(raw + b"\n")
    print("STOCK_SHA256", digest(raw))
    for i in range(0, len(raw), 880):
        print("STOCK_RECORD", i // 880, raw[i : i + 880].decode())


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    if sys.argv[2] == "--child":
        single(folder, sys.argv[3])
    else:
        folder.mkdir(parents=True, exist_ok=True)
        probe(folder, Path(sys.argv[2]).resolve())
