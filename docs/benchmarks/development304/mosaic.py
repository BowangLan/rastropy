"""Run the complete frozen eight-tile guide in a new interpreter per arm."""

import sys
from contextlib import ExitStack, nullcontext
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from astropy.wcs import WCS

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development285.run import canonical
from docs.benchmarks.development290.run import DISTRIBUTIONS, runtime
from docs.benchmarks.development291 import observe


def run(site, directory, arm, trace):
    require(arm in ("stock", "control", "previous", "current"), "arm")
    require("rastropy" not in sys.modules, "pre-imported accelerator")
    accelerated = arm in ("previous", "current")
    cpus = runtime()
    init = WCS.__init__
    original = observe.scope
    native = None
    if accelerated:
        import rastropy as rt
        from rastropy.wcs import _grid, _header

        binary = Path(rt._native.__file__).resolve()
        require(site.resolve() in binary.parents, "wheel")
        require(_grid.ready() and _header._ready(), "backend")
        require(rt._native.build_info()["profile"] == "release", "release")
        native = sha(binary)

    class Combined(ExitStack):
        def __init__(self):
            super().__init__()
            self.maps = original("sample")

        def __enter__(self):
            try:
                self.enter_context(rt.accelerate_wcs_headers())
                return self.enter_context(self.maps)
            except BaseException:
                self.close()
                raise

        def __getattr__(self, key):
            return getattr(self.maps, key)

    with (
        rt.capture_dispatch() if accelerated and trace else nullcontext({}) as calls,
        patch.object(observe, "scope", lambda _: Combined()) if arm == "current" else nullcontext(),
    ):
        evidence, sample = observe.mosaic(directory, "super", "sample" if accelerated else arm)
    require(init is WCS.__init__ and cpus == runtime(), "restoration")
    require(("rastropy" in sys.modules) == accelerated, "worker isolation")
    require(
        canonical(evidence) == canonical(observe.reference("super")["mosaic"]), "historical guide"
    )
    sample.update(
        calls={"|".join(k): v for k, v in calls.items() if k[0] == "wcs.init"},
        native=native,
        packages={n: version(n) for n in DISTRIBUTIONS},
        cpus=cpus,
        restored=True,
    )
    return dict(sample=sample, reference=evidence)


if __name__ == "__main__":
    sys.stdout.buffer.write(
        canonical(run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4] == "1"))
    )
