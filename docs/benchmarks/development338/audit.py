"""Compare each in-tutorial region copy in a separate, untimed replay."""

import contextlib
import hashlib
import json
import os
import pickle
import sys
import warnings
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from docs.benchmarks.development320.worker import check, seen, statements  # noqa: E402


def digest(x):
    return hashlib.sha256(x).hexdigest()


def snapshot(region, result):
    from regions import CircleSkyRegion, CompoundSkyRegion

    def count(x):
        if type(x) is CircleSkyRegion:
            return 1
        assert type(x) is CompoundSkyRegion
        return count(x.region1) + count(x.region2)

    assert region is not result and type(region) is type(result)
    enc = pickle.dumps(region, protocol=5)
    out = pickle.dumps(result, protocol=5)
    # Serializing the pair together also captures cross-object references
    # handled by the pickle memo. Only digests leave the observing process.
    return [
        count(region),
        digest(enc),
        digest(out),
        digest(pickle.dumps((region, result), protocol=5)),
    ]


def observe(arm):
    from astropy.utils import data, iers
    from gammapy.maps import RegionGeom
    from regions import CircleSkyRegion, CompoundSkyRegion

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    env = dict(__name__="__main__", __file__=str(source), __package__=None)
    assert "rastropy" not in sys.modules
    records = []
    overrides = []
    stack_frames = []
    missing = object()

    def start(fn, offset):
        local = sys._getframe(1).f_locals
        if "args" in local:
            obj, kw = local["args"][0], local["kw"]
        else:
            obj, kw = local["self"], local["kwargs"]
        stack_frames.append((obj, kw.get("region", missing)))

    def returned(fn, offset, result):
        obj, override = stack_frames.pop()
        if type(obj) is not RegionGeom or type(obj._region) not in (
            CircleSkyRegion,
            CompoundSkyRegion,
        ):
            return
        if override is not missing:
            assert result._region is override
            overrides.append([i, override is obj._region])
        else:
            records.append([i, *snapshot(obj._region, result._region)])

    mon = sys.monitoring
    tool = 3
    event = mon.events.PY_RETURN
    with contextlib.ExitStack() as stack, warnings.catch_warnings(record=True) as log:
        calls = {}
        if arm == "current":
            sys.path.insert(0, str(ROOT / "src"))
            import rastropy as rt
            from rastropy import _native

            assert _native.build_info()["profile"] == "release"
            calls = stack.enter_context(rt.capture_dispatch())
            stack.enter_context(rt.accelerate_gammapy_regions())
        code = RegionGeom._init_copy.__code__
        mon.use_tool_id(tool, "Crab region audit")
        try:
            mon.register_callback(tool, event, returned)
            mon.register_callback(tool, mon.events.PY_START, start)
            mon.set_local_events(tool, code, event | mon.events.PY_START)
            for i, statement in enumerate(statements(source)):
                exec(statement, env)
                if i in (62, 71, 104, 106):
                    print("Statement", i, "copies", len(records), file=sys.stderr, flush=True)
        finally:
            mon.set_local_events(tool, code, 0)
            mon.register_callback(tool, event, None)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)
        assert not stack_frames
        result = dict(
            records=records,
            overrides=overrides,
            warnings=seen(log),
            calls={"|".join(k): n for k, n in calls.items()},
        )
    assert "_init_copy" not in vars(RegionGeom)
    Path("audit.json").write_text(json.dumps(result, sort_keys=True, allow_nan=False))


def compare(folder):
    stock, fast = [
        json.loads((folder / k / "audit.json").read_bytes()) for k in ("stock", "current")
    ]
    assert not stock.pop("calls")
    routes = fast.pop("calls")
    assert stock == fast
    records = stock["records"]
    assert records and {71, 104} <= {x[0] for x in records}
    counts = Counter(x[1] for x in records)
    op = "gammapy.RegionGeom._init_copy|rust|"
    assert routes[op + "CircleSkyRegion"] == counts[1]
    assert routes[op + "CompoundSkyRegion"] == len(records) - counts[1]
    report = dict(
        observer=digest(Path(__file__).read_bytes()),
        copies=len(records),
        supplied=len(stock["overrides"]),
        preserved=sum(row[1] for row in stock["overrides"]),
        circles=sum(x[1] for x in records),
        sizes=dict(counts),
        statements=dict(Counter(x[0] for x in records)),
        same_individual_streams=sum(x[2] == x[3] for x in records),
        records_sha256=digest(json.dumps(records).encode()),
        warning_sha256=digest(json.dumps(stock["warnings"], sort_keys=True).encode()),
        dispatch={k: v for k, v in routes.items() if k.startswith(op)},
    )
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "compare":
        compare(Path(sys.argv[2]))
    elif sys.argv[1] in ("stock", "current"):
        observe(sys.argv[1])
    else:
        raise ValueError("Unknown mode")
