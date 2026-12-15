"""Controlled replay of the pinned local-background guide, including its plot."""

import doctest
import hashlib
import io
import json
import os
import textwrap
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from .gaussian import GAUSSIANS, GUIDE

MANUAL = "4a5627d896b641b515ea8ca28a7d8d0e474f49d15a0faa16d91dd11289fa8029"
CODE = "030db5e455c5868392df67c426959089a1481b9734e98eaf10b310624506131e"
FORMATS = (("png", 80), ("png", 200), ("pdf", 200), ("svg", 80))


def _blocks(path):
    if path is None:
        raise ValueError("provide the pinned --photutils-guide aperture.rst")
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size < 500_000:
        raise ValueError("invalid guide file")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANUAL:
        raise ValueError("unexpected Photutils guide SHA-256")
    lines = raw.decode("utf-8").splitlines(keepends=True)
    parser = doctest.DocTestParser()
    (setup,) = parser.get_examples(lines[295])
    examples = parser.get_examples("".join(lines[1003:1159]))
    statements = [setup.source, *[ex.source for ex in examples]]
    statements.insert(8, textwrap.dedent("".join(lines[1039:1064])).rstrip() + "\n")
    if len(statements) != 35 or hashlib.sha256("".join(statements).encode()).hexdigest() != CODE:
        raise ValueError("unexpected extraction of the Photutils source")
    return [compile(src, f"<photutils-aperture-{i}>", "exec") for i, src in enumerate(statements)]


def build_aperture(tier, guide):
    if tier != "medium":
        raise ValueError("the published example has a fixed shape, use medium")
    statements = _blocks(guide)

    import matplotlib as mpl
    import matplotlib.pyplot as plt
    import numpy as np
    import photutils
    from photutils.utils import _misc

    from rastropy import accelerate_gaussians

    from .workloads import Workload

    if mpl.get_backend().lower() != "agg" or photutils.__version__ != "3.1.1":
        raise RuntimeError("requires Photutils 3.1.1 and MPLBACKEND=Agg")

    def raw(data):
        return np.frombuffer(data, dtype="u1")

    def run():
        ns, plot, outputs = {}, {}, {}
        transcript = io.StringIO()
        transitions = []

        def date(*, utc=False):
            return "2000-01-01 00:00:00 UTC"

        with (
            patch.object(_misc, "_get_date", date),
            patch.dict(os.environ, SOURCE_DATE_EPOCH="946684800"),
            mpl.rc_context({"svg.hashsalt": "rastropy-aperture"}),
            redirect_stdout(transcript),
        ):
            for index, code in enumerate(statements):
                target = plot if index == 8 else ns
                exec(code, target)
                transitions.append(list(target))
                if index == 8:
                    fig = plot["fig"]
                    try:
                        for fmt, dpi in FORMATS:
                            stream = io.BytesIO()
                            fig.savefig(stream, format=fmt, dpi=dpi)
                            outputs[f"{fmt}_{dpi}"] = raw(stream.getvalue())
                    finally:
                        plt.close(fig)
        outputs["stdout"] = raw(transcript.getvalue().encode())
        table = ns["phot_table"]
        clip = ns["sigclip"]
        state = dict(
            keys=transitions,
            columns=table.colnames,
            meta=table.meta,
            iterations=int(clip._niterations),
            observed={},
        )

        def observe(name, val):
            a = np.asarray(val)
            if a.dtype.kind not in "fiu" or hasattr(val, "mask"):
                raise ValueError("unexpected aperture output")
            state["observed"][name] = [
                type(val).__module__,
                type(val).__qualname__,
                a.dtype.str,
                a.shape,
                a.strides,
                a.flags.writeable,
                str(getattr(val, "unit", None)),
                str(getattr(getattr(val, "info", None), "format", None)),
            ]
            outputs[name] = raw(a.tobytes())

        for key in (
            "data",
            "error",
            "bkg_mean",
            "aperture_area",
            "total_bkg",
            "phot_bkgsub",
            "apersum_bkgsub",
        ):
            observe(key, ns[key])
        observe("plot_data", plot["data"])
        observe("background_median", ns["bkg_stats"].median)
        observe("aperture_sum", ns["aper_stats"].sum)
        observe("local_sum", ns["aper_stats_bkgsub"].sum)
        observe("clip_min", clip._min_value)
        observe("clip_max", clip._max_value)
        for key in table.colnames:
            observe("table_" + key, table[key])
        outputs["state"] = raw(json.dumps(state, sort_keys=True).encode())
        return outputs

    def scoped():
        with accelerate_gaussians(photutils=True) as scope:
            out = run()
        if scope.snapshot() != dict(images=2, grids=0, fallbacks=0, active=False, restored=True):
            raise RuntimeError(f"expected two native image calls, got {scope.snapshot()}")
        return out

    info = dict(
        guide_sha256=MANUAL,
        selected_code_sha256=CODE,
        blocks=len(statements),
        renders=[list(item) for item in FORMATS],
        image_shape=[300, 500],
        observations=False,
        photutils=photutils.__version__,
        matplotlib=mpl.__version__,
        clock="fixed UTC 2000-01-01",
        scope_inside_clock=True,
        project_votes=0,
    )
    return Workload(
        GUIDE,
        run,
        scoped,
        300 * 500,
        rtol=0,
        atol=0,
        category="photometry",
        description=GAUSSIANS[GUIDE],
        fixture_metadata=info,
    )
