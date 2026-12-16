"""Fresh, single-threaded Astropy and Rastropy workers. See METHOD.md."""

import gc
import hashlib
import json
import os
import resource
import subprocess
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns

from benchmarks import observing
from docs.benchmarks.development275.schedule import ENV, ROOT, host, require, sha
from docs.benchmarks.development277 import run as previous
from examples import kepler_windows as catalog

HERE = Path(__file__).resolve().parent
BASE = "8b875b1b4a591a10d33ee759b6365ff19088027d"
SOURCES = {
    "previous": "d3b8e9e3d3e7d2960b90e72a142fa7879fa705058d9c9a1159f88cce01bacc13",
    "current": "aafec1314d210dcb514ca734fd62870589f8d84af1c9d326c3c26456af73b6b3",
}
VERSIONS = ["7.2.4", "2.5.5", "2.0.1.5", "0.10.1", "3.10.9"]
SIZES = {"medium": (64, 34564), "large": (1024, 250798), "super": (8054, 3959855)}
REPEATS = {"medium": 9, "large": 5, "super": 1}
CASES = (*previous.SCHEDULES, *SIZES)


def code():
    return {
        str(p.relative_to(ROOT)): sha(p)
        for p in [
            HERE / "measure.py",
            HERE / "measure.sh",
            Path(catalog.__file__),
            previous.HERE / "upstream.py",
            previous.HERE / "run.py",
            previous.OLD / "consumer/uv.lock",
            previous.HERE.parent / "development275/schedule.py",
        ]
    }


def array(a):
    import numpy as np

    require(type(a) is np.ndarray and a.flags.c_contiguous, "array type or order")
    key = hashlib.sha256(memoryview(a).cast("B")).hexdigest()
    return [a.dtype.str, list(a.shape), list(a.strides), a.flags.num, key]


def window_observations(case, inputs, result, audit):
    import numpy as np
    from astropy.time import Time

    n, events = SIZES[case]
    names, period, epoch, hours = inputs
    indices, cycles, *dates = result
    require(len(names) == n and len(indices) == len(cycles) == events, "event count")
    arrays = [array(indices), array(cycles)]
    state = []
    for t in dates:
        require(type(t) is Time and t.scale == "tdb" and t.format == "jd", "time type")
        require(t.shape == (events,) and not t.masked and t.writeable, "shape and flags")
        state.append(
            [
                type(t._time).__name__,
                t.precision,
                t.in_subfmt,
                t.out_subfmt,
                list(vars(t)),
                list(vars(t._time)),
            ]
        )
        arrays.extend((array(t.jd1), array(t.jd2)))
    require(len(dates) == 3, "start, center and end")
    errors = None
    if audit:
        # Select cycles independently using the printed catalog fields as
        # exact rationals. Compare times without adding the large JD offset.
        from fractions import Fraction
        from math import ceil

        count = 0
        for i in range(n):
            e, p = Fraction(str(epoch[i])), Fraction(str(period[i]))
            lo, hi = [ceil((s - e) / p) for s in (catalog.START, catalog.STOP)]
            sl = slice(count, count + hi - lo)
            require(
                np.all(indices[sl] == i) and np.array_equal(cycles[sl], np.arange(lo, hi)),
                "cycle range",
            )
            count += hi - lo
        require(count == events, "exact cycle count")
        require(np.finfo(np.longdouble).nmant >= 63, "extended precision control")
        errors = np.zeros(3)
        for i in range(0, events, 32768):
            sl = slice(i, i + 32768)
            k = indices[sl]
            mid = epoch[k].astype(np.longdouble) + cycles[sl] * period[k].astype(np.longdouble)
            half = hours[k].astype(np.longdouble) / 48
            for j, (t, ref) in enumerate(zip(dates, (mid - half, mid, mid + half), strict=True)):
                got = (t.jd1[sl] - 2454833.0).astype(np.longdouble) + t.jd2[sl]
                err = float(np.max(np.abs(got - ref)) * 86400)
                require(err < 1e-9, "extended-precision comparison")
                errors[j] = max(errors[j], err)
        errors = errors.tolist()
    return dict(arrays=arrays, state=state, inputs=[array(x) for x in inputs]), errors


def kepler(case, number, folder):
    import astroplan
    import astropy
    import erfa
    import matplotlib
    import numpy as np

    rnd, arm = previous.plan(case)[number]
    n, _ = SIZES[case]
    values = tuple(a[:n] for a in catalog.read(folder / "dr25.csv"))
    initial = [array(x) for x in values]
    original = previous.bindings()
    scoped = arm in SOURCES
    native = adapter = None
    audit = scope = nullcontext
    if scoped:
        import rastropy
        from rastropy import _native
        from rastropy.time import _scales

        require(_native.build_info()["profile"] == "release", "release")
        native = sha(Path(_native.__file__))
        adapter = sha(Path(_scales.__file__))
        scope = rastropy.accelerate_time_scales
        if rnd == 0:
            audit = rastropy.capture_dispatch
    samples = []
    out = None
    peak = 0
    with audit() as calls:
        for _ in range(REPEATS[case] if rnd else 1):
            gc.collect()
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always")
                cpu = process_time_ns()
                start = perf_counter_ns()
                with scope():
                    result = catalog.windows(*values[1:])
                elapsed = perf_counter_ns() - start
                cpu = process_time_ns() - cpu
                require(not seen, "unexpected catalog warnings")
            peak = max(peak, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            observed, errors = window_observations(case, values, result, rnd == 0)
            del result
            require(observed["inputs"] == initial, "input changed")
            require(
                original == previous.bindings() and ("rastropy" in sys.modules) == scoped,
                "isolation",
            )
            if out is None:
                out = observed
            require(observed == out, "repeated observation")
            samples.append([elapsed, cpu])
    return dict(
        case=case,
        number=number,
        round=rnd,
        arm=arm,
        elapsed_ns=median(t[0] for t in samples),
        cpu_ns=median(t[1] for t in samples),
        samples=samples,
        peak_kib=peak,
        output=out,
        validation_s=errors,
        host=host(),
        source=catalog.SHA256,
        versions=[
            astropy.__version__,
            np.__version__,
            erfa.__version__,
            astroplan.__version__,
            matplotlib.__version__,
        ],
        calls=sorted([*k, v] for k, v in (calls or {}).items()),
        native=native,
        adapter=adapter,
    )


def validate(data, *, complete=True):
    case, rows = data["case"], data["records"]
    plan = previous.plan(case)
    require(case in CASES and data["code"] == code(), "job or source")
    require(0 < len(rows) <= len(plan) and (not complete or len(rows) == len(plan)), "worker count")
    expected = None
    binaries = {}
    pixels = {}
    schedule = case in previous.SCHEDULES
    if schedule:
        group = previous.read(previous.OLD / "measurements.json")["cases"][case]
        figs = [group["figures"][k] for k in group["samples"][0]["plots"]]
        expected = observing.check_schedule(
            dict(group["output"], figures=figs), case == "adapted", {}
        )
    for i, row in enumerate(rows):
        rnd, arm = plan[i]
        require(
            (row["case"], row["number"], row["round"], row["arm"]) == (case, i, rnd, arm), "order"
        )
        h = row["host"]
        require(h == rows[0]["host"] and h["environment"] == ENV and len(h["cpus"]) == 1, "host")
        require(h["python"] == "3.12.16" and row["versions"] == VERSIONS, "versions")
        for key in ("elapsed_ns", "peak_kib"):
            require(type(row[key]) is int and row[key] > 0, key)
        calls = row["calls"]
        if arm in SOURCES:
            require(row["adapter"] == SOURCES[arm], "adapter")
            native = row["native"]
            require(
                observing.valid_hash(native) and binaries.setdefault(arm, native) == native, "wheel"
            )
            require(bool(calls) == (rnd == 0), "untimed counters only")
            if rnd == 0:
                require(
                    all(len(c) == 4 and type(c[-1]) is int and c[-1] > 0 for c in calls), "counts"
                )
                changes = [c for c in calls if c[0] in ("time.day_scalar", "time.day_array")]
                require(bool(changes) == (arm == "current"), "new arithmetic dispatch")
                if schedule:
                    require(any(c[:2] == ["observing.epv00", "rust"] for c in calls), "observing")
                    if arm == "current":
                        require(
                            any(c[:2] == ["time.day_scalar", "rust"] for c in changes), "scalar"
                        )
                else:
                    extra = (
                        []
                        if arm == "previous"
                        else [
                            ["time.day_array", "rust", op, count]
                            for op, count in (("add", 1), ("divide", 2), ("multiply", 1))
                        ]
                    )
                    require(
                        calls
                        == sorted(
                            extra
                            + [["time.day_frac", "rust", "0", 3], ["time.day_frac", "rust", "1", 4]]
                        ),
                        "catalog calls",
                    )
        else:
            require(row["adapter"] is row["native"] is None and not calls, "untouched stock")
        out = row["output"]
        if schedule:
            require(
                row["code"] == previous.scripts() and row["replay"] == observing.code(), "scheduler"
            )
            require(
                row["source"] == previous.source(case, HERE)[1] and row["cpu_ns"] is None, "guide"
            )
            out = observing.check_schedule(out, case == "adapted", pixels)
        else:
            require(row["source"] == catalog.SHA256 and row["cpu_ns"] > 0, "catalog")
            clocks = row["samples"]
            require(
                len(clocks) == (REPEATS[case] if rnd else 1)
                and all(type(x) is int and x > 0 for pair in clocks for x in pair)
                and all(len(pair) == 2 for pair in clocks),
                "raw samples",
            )
            require(
                [median(x) for x in zip(*clocks, strict=True)]
                == [row["elapsed_ns"], row["cpu_ns"]],
                "clock summary",
            )
            errors = row["validation_s"]
            require(
                errors is None
                if rnd
                else errors == rows[0]["validation_s"]
                and len(errors) == 3
                and all(0 <= e < 1e-9 for e in errors),
                "control",
            )
            n, events = SIZES[case]
            require(
                len(out["state"]) == 3 and len(out["inputs"]) == 4 and len(out["arrays"]) == 8,
                "output",
            )
            for j, a in enumerate(out["arrays"]):
                require(
                    a[0] == ("<i8" if j < 2 else "<f8")
                    and a[1] == [events]
                    and a[2] == [8]
                    and observing.valid_hash(a[-1]),
                    "event column",
                )
            require(
                all(a[1] == [n] and observing.valid_hash(a[-1]) for a in out["inputs"]), "input"
            )
        if expected is None:
            expected = out
        require(out == expected, "reference observations")
    if len(binaries) == 2:
        require(binaries["previous"] != binaries["current"], "unchanged binary")


def drive(case, folder):
    raw = folder / "raw"
    raw.mkdir()
    data = dict(case=case, code=code(), records=[])
    for number, (_, arm) in enumerate(previous.plan(case)):
        path = raw / f"{number}.json"
        roots = ([folder / arm] if arm in SOURCES else []) + [ROOT, previous.HERE]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, roots)))
        subprocess.run(
            [sys.executable, "-sB", __file__, case, str(folder), str(number)], env=env, check=True
        )
        data["records"].append(json.loads(path.read_bytes()))
        validate(data, complete=False)
        print(case, number, arm, "verified", flush=True)
    validate(data)
    (folder / "measurements.json").write_text(
        json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    task, folder = sys.argv[1], Path(sys.argv[2])
    if len(sys.argv) == 4:
        i = int(sys.argv[3])
        runner = previous.worker if task in previous.SCHEDULES else kepler
        entry = runner(task, i, folder)
        (folder / "raw" / f"{i}.json").write_text(json.dumps(entry, allow_nan=False))
    else:
        drive(task, folder)
