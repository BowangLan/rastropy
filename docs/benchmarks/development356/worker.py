"""Run the existing M17 observers on one CPU with all selected scopes in the timed region."""

import resource
import sys
import time
import warnings
from contextlib import ExitStack, nullcontext
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import matplotlib.pyplot as plt
import numpy as np
from astropy.wcs import WCS, utils
from matplotlib.colorizer import Colorizer
from matplotlib.colors import Colormap, Normalize
from reproject.interpolation import _core, _high_level

from benchmarks import m17
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development285.run import canonical
from docs.benchmarks.development290.run import DISTRIBUTIONS
from docs.benchmarks.development291 import observe


def bindings():
    return (
        WCS.__init__,
        Colorizer.to_rgba,
        Colormap.__call__,
        utils.pixel_to_pixel,
        _high_level._reproject_full,
        _core.map_coordinates,
        _core.pixel_to_pixel_with_roundtrip,
    )


def run(site, directory, arm, tier, trace):
    require("rastropy" not in sys.modules, "worker must start unpatched")
    m17.prepare(directory, False)
    cpus = host()["cpus"]
    before = bindings()
    scoped = arm in ("previous", "current")
    binary = wrapper = None
    status = {}
    if scoped:
        import rastropy as rt
        from rastropy.wcs import _grid, _header, _mapping

        path = Path(rt._native.__file__).resolve()
        require(site.resolve() in path.parents and _grid.ready() and _header._ready(), "wheel")
        require(rt._native.build_info()["profile"] == "release", "build mode")
        binary, wrapper = sha(path), sha(Path(_mapping.__file__))

    class Combined(ExitStack):
        def __init__(self):
            super().__init__()
            self.maps = rt.accelerate_pixel_mappings(
                reproject=True,
                max_bytes=256 * 2**20,
                workers=1,
                bounded_roundtrip=True,
            )

        def __enter__(self):
            try:
                self.enter_context(rt.accelerate_wcs_headers())
                self.enter_context(self.maps)
                if arm == "current":
                    self.enter_context(rt.accelerate_image_rendering(fused=True))
                    status["rendering"] = before[1] is not Colorizer.to_rgba
                status["bound"] = _high_level._reproject_full is not before[4]
                return self
            except BaseException:
                self.close()
                raise

        def __getattr__(self, key):
            return getattr(self.maps, key)

        def __exit__(self, *exc):
            result = super().__exit__(*exc)
            status["fused"] = getattr(self.maps, "grid_samples", 0)
            status["bounded"] = self.maps.bounded_pixels
            return result

    saves = {}
    images = []
    save, check = plt.savefig, m17.observe

    def timed(*args, **kwargs):
        start = time.perf_counter_ns()
        result = save(*args, **kwargs)
        saves[kwargs["format"]] = time.perf_counter_ns() - start
        return result

    def inspect(result, *args):
        report = check(result, *args)
        images.append(result[0]["array"])
        return report

    with (
        patch.object(m17, "observe", inspect),
        patch.object(plt, "savefig", timed),
        rt.capture_dispatch() if scoped and trace else nullcontext({}) as calls,
        patch.object(observe, "scope", lambda _: Combined()) if scoped else nullcontext(),
    ):
        evidence, clocks = observe.mosaic(directory, tier, "sample" if scoped else arm)
    require(before == bindings() and cpus == host()["cpus"], "restoration or affinity")
    require(("rastropy" in sys.modules) == scoped, "reference isolation")
    require(canonical(evidence) == canonical(observe.reference(tier)["mosaic"]), "guide drift")
    (image,) = images
    color = Colorizer(cmap="viridis", norm=Normalize(600, 800))
    color.cmap.get_bad()  # The first use initializes the palette outside this clock.
    require(color.cmap._isinit, "palette initialization")
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if scoped and trace else nullcontext({}) as palette,
    ):
        warnings.simplefilter("always")
        start = time.perf_counter_ns()
        with rt.accelerate_image_rendering(fused=arm == "current") if scoped else nullcontext():
            rgba = color.to_rgba(image)
        elapsed = time.perf_counter_ns() - start
    require(not seen and bindings() == before and host()["cpus"] == cpus, "render state")
    require(
        type(rgba) is np.ndarray
        and rgba.shape == (*image.shape, 4)
        and rgba.dtype == np.dtype("f8")
        and rgba.flags.c_contiguous
        and rgba.flags.writeable
        and rgba.flags.owndata
        and (color.norm.vmin, color.norm.vmax) == (600, 800),
        "colors",
    )
    require(m17.digest(image.view("u1")) == evidence["arrays"]["ordinary.array"]["sha256"], "input")
    return dict(
        render=dict(
            saves=saves,
            wall=elapsed,
            digest=m17.digest(rgba.view("u1")),
            calls=[[*k, v] for k, v in sorted(palette.items())],
            peak=resource.getrusage(0).ru_maxrss,
        ),
        arm=arm,
        cpus=cpus,
        trace=trace,
        binary=binary,
        wrapper=wrapper,
        packages={p: version(p) for p in DISTRIBUTIONS},
        status=status,
        restored=True,
        clocks=clocks,
        digest=m17.digest(canonical(evidence)),
        calls=[[*k, v] for k, v in sorted(calls.items())],
    )


if __name__ == "__main__":
    site, directory, arm, tier, gate = sys.argv[1:]
    sys.stdout.buffer.write(canonical(run(Path(site), Path(directory), arm, tier, gate == "1")))
