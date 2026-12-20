"""Compare lazy state and complete images across the local Astropy fixtures."""

from collections import Counter
from pathlib import Path

import astropy
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development374.observations import compare


def check():
    data.conf.allow_internet = False
    files = sorted(Path(astropy.__file__).resolve().parent.rglob("*.fits"))
    counts = Counter()
    with rt.capture_dispatch() as calls:
        for path in files:
            for kw in (
                {},
                dict(index=1, access="delayed"),
                dict(index=1, memmap=False),
                dict(index=2, memmap=True),
                dict(index=0, access="walk"),
                dict(lazy_load_hdus=False, do_not_scale_image_data=True),
            ):
                result, events = compare(path, rt.accelerate_fits_open, **kw)
                counts["warnings"] += len(events)
                counts[result[0]] += 1
                if result[0] == "error":
                    counts[result[1].__name__] += 1
    require(
        counts["ok"] > 0
        and counts["error"] > 0
        and counts["ok"] + counts["error"] == 6 * len(files),
        "outcomes",
    )
    for kind in ("primary", "image", "materialize header"):
        require(calls["fits.open", "rust", kind] > 0, "fast " + kind)
    require(calls["fits.open", "astropy", "original HDU"] > 0, "reference reader")
    print(len(files), "files,", 6 * len(files), "traces", dict(counts))
    print(calls)


if __name__ == "__main__":
    check()
