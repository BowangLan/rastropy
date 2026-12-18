"""Shadow each live WCS copy with Astropy on the same input and incoming memo."""

import copy
import hashlib
import json
import os
import sys
import warnings
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from astropy.coordinates import ICRS, Galactic
from astropy.utils import data, iers
from astropy.wcs import WCS, Wcsprm

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from docs.benchmarks.development320.worker import check, seen, statements  # noqa: E402


def digest(b):
    return hashlib.sha256(b).hexdigest()


def projection(value):
    # Operate on a private pipeline so that probing pixels cannot warm the live one.
    prm = copy.deepcopy(value)
    fields = prm.p2s([[0, 0], [1.5, 1.5], [3, 3]], 0)
    return digest(prm.to_header(True).encode() + b"".join(v.tobytes() for v in fields.values()))


def compare(left, right, expected, memo):
    # One bijection for the result AND memo values (including the keep-alive list).
    links, inverse, projections = {}, {}, []

    def visit(x, y):
        cls = type(x)
        assert cls is type(y)
        if id(x) in links or id(y) in inverse:
            assert links[id(x)] is y and inverse[id(y)] is x
            return
        links[id(x)], inverse[id(y)] = y, x
        if x is y:
            return
        if cls in (WCS, ICRS, Galactic):
            if cls is WCS:
                visit(x.wcs, y.wcs)
                for k in ("sip", "cpdis1", "cpdis2", "det2im1", "det2im2"):
                    assert getattr(x, k) is getattr(y, k) is None
            visit(vars(x), vars(y))
        elif cls is Wcsprm:
            p = projection(x)
            assert p == projection(y)
            projections.append(p)
        elif cls is dict:
            for k, j in zip(x, y, strict=True):
                assert k is j
                visit(x[k], y[j])
        elif cls in (list, tuple):
            for a, b in zip(x, y, strict=True):
                visit(a, b)
        else:
            raise AssertionError(cls)

    visit(left, right)
    for a, b in zip(expected, memo, strict=True):
        assert b == (id(memo) if a == id(expected) else a)
        visit(expected[a], memo[b])
    assert len(projections) == 1
    return [len(links), len(memo), projections[0]]


def main():
    sys.path.insert(0, str(ROOT / "src"))
    import rastropy as rt
    from rastropy import _frame_copy as bridge
    from rastropy import _native

    assert _native.build_info()["profile"] == "release"
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    env = dict(__name__="__main__", __file__=str(source), __package__=None)
    records = []
    implementation = bridge.copy_wcs
    rust = ("wcs.deepcopy", "rust", "celestial components")

    def shadow(w, memo, *args, **kwargs):
        expected = {}
        for k, v in memo.items():
            if k == id(memo):
                expected[id(expected)] = v.copy()
            else:
                expected[k] = v
        reference = bridge._WCS_COPY(w, expected)
        before = calls[rust]
        out = implementation(w, memo, *args, **kwargs)
        records.append([i, calls[rust] - before, *compare(reference, out, expected, memo)])
        return out

    with (
        patch.object(bridge, "copy_wcs", shadow),
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as calls,
        rt.accelerate_gammapy_sensitivity(batch=True),
        rt.accelerate_gammapy_covariance(shared_model=True),
        rt.accelerate_gammapy_fits(flux_points=True, joint=True, batch=True),
        rt.accelerate_gammapy_regions(),
        rt.accelerate_wcs_copies(),
    ):
        for i, statement in enumerate(statements(source)):
            exec(statement, env)
    assert WCS.__deepcopy__ is bridge._WCS_COPY
    assert calls[rust] == sum(x[1] for x in records) > 0
    assert all(x[1] in (0, 1) for x in records)
    result = dict(
        observer=digest(Path(__file__).read_bytes()),
        native=digest(Path(_native.__file__).read_bytes()),
        copies=len(records),
        rust=calls[rust],
        statements=dict(Counter(r[0] for r in records)),
        rust_statements=dict(Counter(r[0] for r in records if r[1])),
        graph_nodes=sum(x[2] for x in records),
        memo_entries=sum(x[3] for x in records),
        projections=len({r[4] for r in records}),
        records_sha256=digest(json.dumps(records).encode()),
        warnings_sha256=digest(json.dumps(seen(log), sort_keys=True).encode()),
    )
    Path("audit.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
