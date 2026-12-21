"""Compare Astropy and Rastropy on one real ZTF light curve, offline."""

import argparse
import hashlib
import json
import platform
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.stats import bayesian_blocks
from astropy.timeseries import BoxLeastSquares, BoxLeastSquaresResults

import rastropy
from rastropy import _native, _probe
from rastropy._demo_observations import DURATIONS, OBSERVATIONS

METHODS = ("blocks", "eclipse")
ARMS = ("astropy", "stock_repeat", "rastropy", "rust_repeat")
COPIES = {"blocks": 2, "eclipse": 1}
FORMAT = 2
# A cyclic de Bruijn sequence of order two. Each possible previous/current
# pair occurs once, including the transition from the last entry to the first.
_CYCLE = (0, 0, 1, 0, 2, 0, 3, 1, 1, 2, 1, 3, 2, 2, 3, 3)
FIELDS = {
    "period",
    "power",
    "depth",
    "depth_err",
    "duration",
    "transit_time",
    "depth_snr",
    "log_likelihood",
}
SEED = 3821026
CLOCKS = ("cpu", "wall")
DATA = "0d48c934a9c78c49f33bc1203fd8f6bd04f9236323eff80308996928c6433ee6"
WIDTHS = "6ad3c5ca161e74124e99663a325d6b4c662758a43186fbaf6023b3a39c228190"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def inputs():
    """An explicitly targeted window of the long-band grid, not a blind search."""
    rows = np.asarray(OBSERVATIONS, dtype="<f8")
    durations = np.array(DURATIONS, dtype="<f8")
    require(digest(rows) == DATA and digest(durations) == WIDTHS, "damaged example data")
    t, x, s = (a.copy() for a in rows.T)
    step = 0.0005 / (0.1 * float(np.ptp(t)))
    center = round((1 / 0.04270769 - 10.0) / step)
    periods = 1.0 / (10.0 + np.arange(center - 4096, center + 4097, dtype=np.int64) * step)
    return t, x, s, periods, durations


def schedule(method="eclipse", version=FORMAT):
    """Balance visit positions, plus all preceding arms within each short-call round."""
    require(method in METHODS and type(version) is int and version in (1, FORMAT), "schedule")
    rng = np.random.default_rng(SEED)
    for _ in range(2):
        order = rng.permutation(len(ARMS))
        if method == "blocks" and version == 2:
            # One rotation per group of four rounds. Shifting every label by
            # 0, 1, 2 and 3 gives each arm each of the 16 positions once.
            offset = int(rng.integers(len(_CYCLE)))
            pattern = _CYCLE[offset:] + _CYCLE[:offset]
        else:
            # Preserve the original Williams design for the long call and
            # all format-1 records, including the seeded random draws.
            pattern = (0, 1, 3, 2)
        for start in rng.permutation(len(ARMS)):
            yield [ARMS[order[(start + k) % 4]] for k in pattern]


def describe(a, dtype, size):
    require(
        type(a) is np.ndarray and a.shape == (size,) and a.dtype == np.dtype(dtype),
        "unexpected array type or size",
    )
    require(
        a.strides == (a.itemsize,) and a.base is None and a.flags.num == 1287,
        "unexpected result layout or ownership",
    )
    require(np.isfinite(a).all(), "undefined or nonfinite result")
    return digest(a)


class Case:
    def __init__(self, method):
        require(method in METHODS, "unknown demonstration")
        self.method = method
        self.t, self.x, self.error, self.periods, self.durations = inputs()
        self.model = BoxLeastSquares(self.t, self.x)
        self.bindings = _probe._bindings()
        self.state = self.snapshot()

    def snapshot(self):
        arrays = (self.t, self.x, self.error, self.periods, self.durations)
        model = tuple((k, id(v), _probe._describe(v)) for k, v in vars(self.model).items())
        return model, tuple(_probe._describe(a) for a in arrays), np.geterr()

    def unchanged(self):
        require(self.snapshot() == self.state, "changed input or model state")
        require(
            all(a is b for a, b in zip(self.bindings, _probe._bindings(), strict=True)),
            "Astropy bindings changed",
        )

    def fit(self, accelerated):
        if self.method == "blocks":
            with rastropy.accelerate_bayesian_blocks() if accelerated else nullcontext():
                return bayesian_blocks(self.t, self.x, self.error, fitness="measures", p0=0.05)
        with rastropy.accelerate_transit_search(workers=1) if accelerated else nullcontext():
            return self.model.power(
                self.periods, self.durations, method="fast", objective="likelihood", oversample=10
            )

    def result(self, value):
        """Compare all defined arrays. Keep the information needed to draw the local example."""
        if self.method == "blocks":
            h = describe(value, "f8", len(value))
            require(
                2 <= len(value) <= len(self.t)
                and value[0] == self.t[0]
                and value[-1] == self.t[-1]
                and np.all(np.diff(value) > 0),
                "block boundaries",
            )
            return dict(edges=value.tolist(), hashes={"boundaries": h})
        require(
            type(value) is BoxLeastSquaresResults
            and set(value) == FIELDS | {"objective"}
            and type(value.objective) is str
            and value.objective == "likelihood",
            "periodogram type",
        )
        # Check power first. The reference leaves six fields unspecified when no box fits.
        size = len(self.periods)
        describe(value.power, "f8", size)
        hashes = {k: describe(value[k], "f8", size) for k in value if k != "objective"}
        require(len({id(value[k]) for k in FIELDS}) == len(FIELDS), "aliased result")
        require(
            hashes["period"] == digest(self.periods)
            and hashes["power"] == hashes["log_likelihood"],
            "period or score changed",
        )
        i = int(np.argmax(value.power))
        period, center, width = map(
            float, (value.period[i], value.transit_time[i], value.duration[i])
        )
        mask = self.model.transit_mask(self.t, period, width, center)
        hashes["mask"] = describe(mask, "?", len(self.t))
        return dict(
            hashes=hashes,
            order=list(value),
            winner=i,
            period=period,
            center=center,
            width=width,
            ties=int(np.sum(value.power == value.power[i])),
            inside=np.flatnonzero(mask).tolist(),
        )

    def step(self, accelerated, copies=1, *, timed=True):
        # Enter the trace outside the clock. Recording each selected route is included.
        with rastropy.capture_dispatch(details=True) as calls:
            if timed:
                c0, w0 = time.process_time_ns(), time.perf_counter_ns()
            results = [self.fit(accelerated) for _ in range(copies)]
            if timed:
                w1, c1 = time.perf_counter_ns(), time.process_time_ns()
        self.unchanged()
        if accelerated:
            require(len(calls) == 1 and sum(calls.values()) == copies, "missing or mixed dispatch")
            op, backend, reason = next(iter(calls))
            require(backend in ("rust", "astropy", "inactive"), "unexpected implementation")
            if backend != "inactive":
                expected = _probe._BLOCKS if self.method == "blocks" else _probe._BLS
                require(op == expected, "wrong method")
            route = dict(backend=backend, reason=reason)
        else:
            require(not calls, "unexpected acceleration during the Astropy call")
            route = None
        answer = self.result(results[0])
        for item in results[1:]:
            require(self.result(item) == answer, "method changed across calls")
        self.unchanged()
        timing = dict(cpu=c1 - c0, wall=w1 - w0) if timed else None
        return answer, route, timing


def measure(case):
    expected = case.step(False, timed=False)[0]
    got, route, _ = case.step(True, timed=False)
    require(encode(got) == encode(expected), "Rastropy disagreed with Astropy")
    visits = []

    def checked(arm, *, timed):
        fast = arm in ARMS[2:]
        answer, actual, clocks = case.step(fast, COPIES[case.method], timed=timed)
        require(encode(answer) == encode(expected), "result changed during timing")
        require(actual == (route if fast else None), "dispatch changed during timing")
        return clocks

    if route["backend"] == "rust":
        for i, row in enumerate(schedule(case.method)):
            if case.method == "blocks":
                # The same checks apply to the untimed preceding visit.
                checked(row[-1], timed=False)
            for arm in row:
                visits.append(dict(arm=arm, round=i + 1, **checked(arm, timed=True)))
    return dict(answer=expected, route=route, visits=visits)


def estimate(ratios, indices):
    medians = np.median(ratios[indices], axis=1)
    lo, hi = np.percentile(medians, [2.5, 97.5], method="linear")
    return [float(np.median(ratios)), float(lo), float(hi)]


def round_totals(rows, clock):
    """Sum in Python integers before resampling. All visits in a round stay together."""
    groups = [{k: 0 for k in ARMS} for _ in range(8)]
    for v in rows:
        groups[v["round"] - 1][v["arm"]] += v[clock]
    return groups


def statistics(rows, method, clock):
    totals = round_totals(rows, clock)
    copies = COPIES[method] * (len(rows) // (8 * len(ARMS)))
    values = {a: np.array([v[a] for v in totals], dtype=np.float64) for a in ARMS}
    a, ac, r, rc = (values[k] for k in ARMS)
    indices = np.random.default_rng(SEED).integers(len(a), size=(10000, len(a)))
    controls = [estimate(a / ac, indices), estimate(r / rc, indices)]
    ratio, lower, upper = estimate(a / r, indices)
    if any(lo < 0.95 or hi > 1.05 for _, lo, hi in controls):
        status = "noisy"
    elif ratio > 1.05 and lower > 1:
        status = "faster"
    elif ratio < 0.95 and upper < 1:
        status = "slower"
    else:
        status = "inconclusive"
    return dict(
        ms={k: float(np.median(v)) / copies / 1e6 for k, v in values.items()},
        controls=controls,
        ratio=None if status == "noisy" else [ratio, lower, upper],
        status=status,
    )


def summarize(method, item, version=FORMAT):
    route = item["route"]
    require(
        set(route) == {"backend", "reason"}
        and route["backend"] in ("rust", "astropy", "inactive")
        and type(route["reason"]) is str
        and route["reason"],
        "invalid dispatch",
    )
    rows = item["visits"]
    require(type(rows) is list, "invalid timing records")
    if route["backend"] != "rust":
        require(rows == [], "reference fallbacks cannot be timed as Rust")
        return {}
    expected = [(i, arm) for i, order in enumerate(schedule(method, version), 1) for arm in order]
    require([(v["round"], v["arm"]) for v in rows] == expected, "incomplete or reordered visits")
    for v in rows:
        require(
            set(v) == {"arm", "round", *CLOCKS}
            and type(v["round"]) is int
            and all(type(v[k]) is int and 0 < v[k] < 2**63 for k in CLOCKS),
            "invalid duration",
        )
    return {k: statistics(rows, method, k) for k in CLOCKS}


def machine():
    return dict(
        python=platform.python_version(),
        os=platform.system(),
        architecture=platform.machine(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        rastropy=rastropy.__version__,
        native=digest(Path(_native.__file__).read_bytes()),
    )


def run():
    methods = {}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for key in METHODS:
            item = measure(Case(key))
            item["summary"] = summarize(key, item)
            methods[key] = item
    return dict(format=FORMAT, machine=machine(), data=DATA, durations=WIDTHS, methods=methods)


def validate(report):
    """Recompute answers and estimates, without repeating any clocks."""
    require(
        set(report) == {"format", "machine", "data", "durations", "methods"}
        and type(report["format"]) is int
        and report["format"] in (1, FORMAT)
        and report["data"] == DATA
        and report["durations"] == WIDTHS,
        "unknown data or format",
    )
    require(
        report["machine"] == machine(),
        "check the report with the same installation and CPU architecture",
    )
    require(
        type(report["methods"]) is dict and set(report["methods"]) == set(METHODS),
        "missing example",
    )
    for key, item in report["methods"].items():
        require(set(item) == {"answer", "route", "visits", "summary"}, "invalid example")
        require(
            encode(item["summary"]) == encode(summarize(key, item, report["format"])),
            "changed estimates",
        )
        case = Case(key)
        reference = case.step(False, timed=False)[0]
        actual, route, _ = case.step(True, timed=False)
        require(
            encode(reference) == encode(actual) == encode(item["answer"]),
            "local reference mismatch",
        )
        require(route == item["route"], "local execution path changed")


def main(argv):
    from . import _demo_report as render

    parser = argparse.ArgumentParser(prog="rastropy demo", description=__doc__, allow_abbrev=False)
    dest = parser.add_mutually_exclusive_group()
    dest.add_argument(
        "--out",
        type=Path,
        metavar="DIR",
        help="write compare.html and timings.json in a new directory",
    )
    dest.add_argument(
        "--check",
        type=Path,
        metavar="DIR",
        help="recheck local answers, estimates and chart without timing",
    )
    opts = parser.parse_args(argv)
    if opts.out is not None and (opts.out.exists() or opts.out.is_symlink()):
        parser.error("--out needs a new directory")
    try:
        if opts.check is not None:
            raw = (opts.check / "timings.json").read_bytes()
            report = json.loads(raw)
            require(encode(report) + b"\n" == raw, "changed record encoding")
            validate(report)
            require(
                (opts.check / "compare.html").read_bytes() == render.page(report), "changed chart"
            )
            print("Verified local answers, execution paths, timing calculations and chart.")
            return
        report = run()
        print(render.console(report))
        if opts.out is not None:
            content = render.page(report)
            opts.out.mkdir(parents=True)
            for name, raw in (("timings.json", encode(report) + b"\n"), ("compare.html", content)):
                with (opts.out / name).open("xb") as file:
                    file.write(raw)
            print(f"Open {opts.out / 'compare.html'}")
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RuntimeError,
        ArithmeticError,
        Warning,
    ) as exc:
        parser.exit(1, f"Could not verify this comparison. {exc}\n")
    if any(not row["summary"] for row in report["methods"].values()):
        raise SystemExit(3)
