"""Compare whole outputs at task-count boundaries in a release build."""

import hashlib
import json
import os
import platform
from collections import Counter
from importlib.metadata import version

import numpy as np
from astropy.wcs import WCS, utils

import rastropy
from docs.benchmarks.development286.qualify import digest, models, observe, require
from rastropy.wcs import WCS as Local
from rastropy.wcs import utils as local

SEED = 2902026
BLOCK = 32768


def main():
    cpus = len(os.sched_getaffinity(0))
    require(cpus >= 2, "need at least two eligible CPUs")
    rng = np.random.default_rng(SEED)
    shapes = [
        (8 * BLOCK - 1,),
        (512, 512),
        (8 * BLOCK + 1,),
        (12 * BLOCK - 1,),
        (768, 512),
        (12 * BLOCK + 1,),
        (16 * BLOCK - 1,),
        (512, 1024),
        (16 * BLOCK + 1,),
        (613, 981),
        (1024, 1024),
        (32 * BLOCK + 1,),
    ]
    checksum = hashlib.sha256()
    counters = {name: Counter() for name in ("default", "serial", "eight")}
    positions = 0
    original = utils.pixel_to_pixel
    # Three passes through all shapes, including all 32 model combinations.
    for i in range(3 * len(shapes)):
        x, y = rng.uniform(-256, 256, (2, *shapes[i % len(shapes)]))
        x.flat[:3] = [-0.0, 0.0, np.nextafter(0.0, 1.0)]
        x.flags.writeable = False
        saved = digest(x), digest(y)
        expected = observe(original, models(i, [WCS, WCS]), x, y)
        checksum.update(expected[0])
        positions += x.size
        classes = [Local if (i >> (j + 4)) & 1 else WCS for j in range(2)]
        with rastropy.capture_dispatch() as dispatch:
            actual = observe(local.pixel_to_pixel, models(i, classes), x, y)
        require(dispatch["wcs.pixel_to_pixel", "rust", "tiled mapping"] == 1, (i, dispatch))
        require(actual == expected and (digest(x), digest(y)) == saved, (i, "direct"))
        for name, workers in (("default", None), ("serial", 1), ("eight", 8)):
            count = min(cpus, workers or 4, x.size // (4 * BLOCK))
            with rastropy.accelerate_pixel_mappings(workers=workers) as scope:
                actual = observe(utils.pixel_to_pixel, models(i, [WCS, WCS]), x, y)
                require(actual == expected and (digest(x), digest(y)) == saved, (i, name))
                require(scope.max_partitions == count and scope.parallel == int(count > 1), name)
                require(scope.projected == 1 and scope.fallbacks == 0, (i, name, "projection"))
            require(
                scope.restored and scope.peak_bytes == 0 and utils.pixel_to_pixel is original, i
            )
            counters[name][count] += 1
    evidence = dict(
        seed=SEED,
        positions=positions,
        cases=3 * len(shapes),
        partitions=counters,
        eligible_cpus=cpus,
        digest=checksum.hexdigest(),
        python=platform.python_version(),
        packages={p: version(p) for p in ("astropy", "numpy", "pyerfa", "rastropy")},
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
