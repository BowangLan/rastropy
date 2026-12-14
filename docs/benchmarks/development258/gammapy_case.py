"""Exercise the original public Gammapy method with a real H.E.S.S. observation index."""

import hashlib
import json
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import gammapy
import numpy as np
from astropy.table import index
from gammapy.data import ObservationTable

DIGEST = "f44f788d37147439ff03bca3fd1144f8b1d3ecd7caae292ff7592ff7e6b1a8b9"


def snapshot(table):
    assert type(table) is ObservationTable
    assert table.primary_key == ("OBS_ID",)
    assert len(table.indices) == 1
    engine = table.indices[0].index.data
    h = hashlib.sha256()
    h.update(repr((table.meta, table.colnames, table.masked)).encode())
    for c in [*table.columns.values(), *engine.cols, engine.row_index]:
        a = np.asarray(c)
        assert not a.dtype.hasobject
        h.update(
            repr((getattr(c, "unit", None), a.dtype.str, a.shape, a.strides, a.flags.num)).encode()
        )
        h.update(a.tobytes())
    return h.hexdigest()


def check(path, candidate):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == DIGEST
    assert gammapy.__version__ == "2.2" and astropy.__version__ == "7.2.4"
    assert "rastropy" not in sys.modules
    original = index.TableLoc._get_row_idxs_as_list
    if candidate:
        import rastropy as r

        scope, audit = r.accelerate_index_lookup, r.capture_dispatch
    else:
        scope, audit = nullcontext, nullcontext
    events = []
    with warnings.catch_warnings(record=True) as seen, scope(), audit() as calls:
        warnings.simplefilter("always")
        table = ObservationTable.read(path)
        ids = table["OBS_ID"].tolist()[::-1]
        assert len(ids) == 105 and not table.indices
        for req in (ids, ids[::2] + ids[12:48], ids[:56] + [-1, -2]):
            try:
                selected = table.select_obs_id(req)
            except KeyError as exc:
                assert req[-2:] == [-1, -2] and exc.args == ("No matches found for key -1",)
                events.append([str(exc), snapshot(table)])
            else:
                assert selected["OBS_ID"].tolist() == req
                events.append([snapshot(selected), snapshot(table)])
    assert index.TableLoc._get_row_idxs_as_list is original
    if candidate:
        assert calls[("table.index_lookup", "rust", "1")] == 2
    else:
        assert "rastropy" not in sys.modules
    return dict(
        events=events,
        warnings=[(w.category.__name__, str(w.message)) for w in seen],
        gammapy=gammapy.__version__,
        astropy=astropy.__version__,
        numpy=np.__version__,
        source=hashlib.sha256(
            Path(sys.modules[ObservationTable.__module__].__file__).read_bytes()
        ).hexdigest(),
        input=DIGEST,
    )


if __name__ == "__main__":
    role, filename = sys.argv[1:]
    assert role in ("A", "C")
    print(json.dumps(check(Path(filename), role == "C"), indent=2))
