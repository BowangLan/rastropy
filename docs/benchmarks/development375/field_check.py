"""Check every declared arm against actual files and the independent sample records."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.visualization import ZScaleInterval

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development375.outcome import source
from docs.benchmarks.development375.run import bindings, collect, expected
from docs.benchmarks.development375.study import accelerated, modes, route
from docs.benchmarks.development375.tasks import MEMORY, TASKS
from rastropy import _image_limits, _zscale


def check(folder):
    before = bindings()
    with TemporaryDirectory(dir=folder) as d:
        target = Path(d) / "check.png"
        for tier, spec in TASKS.items():
            ref = expected(folder, tier)
            data = source(folder, tier, ref["pixels"])
            if tier in MEMORY:
                z = ZScaleInterval(contrast=spec.contrast)
                for a, info in zip(
                    data if spec.each else (data,), ref["pixels"]["ranks"], strict=True
                ):
                    sample = _zscale._sample(z, a, _image_limits._PROCESS)
                    valid = z._process_values(a)
                    selected = valid[:: info["stride"]][:1000]
                    require(len(valid) == info["valid"] and type(sample) is np.ndarray, tier)
                    require(sample.dtype == selected.dtype, "dtype")
                    require(sample.tobytes() == selected.tobytes(), "exact words")
                    require(digest(sample.tobytes()) == info["sample"]["sha256"], "raw oracle")
                    del valid, selected, a
            for arm in modes(tier):
                api = rt if accelerated(arm) else None
                seen = collect(data, ref, arm, api, True, tier, target)
                require(seen["calls"] == route(arm, tier), (tier, arm, seen["calls"]))
                require(seen["output"] == digest(canonical(ref)), "record")
                require(bindings() == before, "scope")
            del data
            print(tier, "matched", flush=True)


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
