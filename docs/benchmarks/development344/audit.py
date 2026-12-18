"""Compare every accelerated geometry with deepcopy on the same live map."""

import copy
import hashlib
import json
import os
import sys
import warnings
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np
from astropy.utils import data, iers
from astropy.wcs import WCS, Wcsprm

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from docs.benchmarks.development320.worker import check, seen, statements  # noqa: E402
from docs.benchmarks.development341.audit import projection  # noqa: E402


def digest(b):
    return hashlib.sha256(b).hexdigest()


def compare(reference, result, source, seeded):
    # Check aliases in both directions. The memo's ordering and keepalive
    # list are private to this copy and intentionally outside this relation.
    links, inverse, projections, arrays = {}, {}, [], []

    def visit(x, y):
        cls = type(x)
        assert cls is type(y)
        if id(x) in links or id(y) in inverse:
            assert links[id(x)] is y and inverse[id(y)] is x
            return
        links[id(x)], inverse[id(y)] = y, x
        if x is y:
            return
        if isinstance(x, np.ndarray):
            assert x.dtype == y.dtype and x.strides == y.strides and x.shape == y.shape
            assert str(x.flags) == str(y.flags)
            assert np.asarray(x).tobytes() == np.asarray(y).tobytes()
            assert not np.shares_memory(x, y)
            arrays.append(digest(np.asarray(x).tobytes()))
            if hasattr(x, "__dict__"):
                visit(vars(x), vars(y))
        elif cls is Wcsprm:
            p = projection(x)
            assert p == projection(y)
            projections.append(p)
        elif isinstance(x, dict):
            if hasattr(x, "default_factory"):
                assert x.default_factory is y.default_factory
            for k, j in zip(x, y, strict=True):
                assert k is j
                visit(x[k], y[j])
        elif cls in (list, tuple):
            for a, b in zip(x, y, strict=True):
                visit(a, b)
        elif cls is set:
            assert not x and not y
        else:
            if cls is WCS:
                visit(x.wcs, y.wcs)
                for key in ("sip", "cpdis1", "cpdis2", "det2im1", "det2im2"):
                    assert getattr(x, key) is getattr(y, key) is None
            visit(vars(x), vars(y))

    visit(reference, result)
    for k, v in seeded.items():
        if k in source:
            visit(source[k], v)
        else:
            # An empty plain object can omit the empty state dict entirely.
            assert type(v) is dict and not v
    assert len(projections) == 1 and arrays
    return [
        len(links),
        len(seeded),
        projections[0],
        len(arrays),
        digest(json.dumps(arrays).encode()),
    ]


def main():
    sys.path.insert(0, str(ROOT / "src"))
    import rastropy as rt
    from rastropy import _gammapy_maps as maps
    from rastropy import _native

    assert _native.build_info()["profile"] == "release"
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    env = dict(__name__="__main__", __file__=str(source), __package__=None)
    records = []

    def shadow(g, memo):
        saved = memo.copy()
        expected = {}
        with rt.use_backend("astropy"):
            reference = copy.deepcopy(g, expected)
        out = copy.deepcopy(g, memo)
        records.append([i, *compare(reference, out, expected, saved)])
        return out

    with (
        patch.object(maps.regions, "_DEEP", shadow),
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as calls,
        rt.accelerate_gammapy_sensitivity(batch=True),
        rt.accelerate_gammapy_covariance(shared_model=True),
        rt.accelerate_gammapy_fits(flux_points=True, joint=True, batch=True),
        rt.accelerate_gammapy_regions(maps=True),
        rt.accelerate_wcs_copies(),
    ):
        for i, statement in enumerate(statements(source)):
            exec(statement, env)
    assert calls[maps._OP, "rust", "geometry"] == len(records) > 0
    assert maps.regions._DEEP is copy.deepcopy
    result = dict(
        observer=digest(Path(__file__).read_bytes()),
        native=digest(Path(_native.__file__).read_bytes()),
        copies=len(records),
        statements=dict(Counter(r[0] for r in records)),
        graph_nodes=sum(x[1] for x in records),
        memo_entries=sum(x[2] for x in records),
        projections=len({r[3] for r in records}),
        arrays=sum(x[4] for x in records),
        records_sha256=digest(json.dumps(records).encode()),
        warnings_sha256=digest(json.dumps(seen(log)).encode()),
    )
    Path("audit.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
