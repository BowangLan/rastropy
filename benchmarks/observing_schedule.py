"""Offline replay of the Astroplan observing-run tutorial at a pinned revision."""

import ast
import doctest
import hashlib
import io
import json
import re
import sys
import textwrap
import warnings
from contextlib import nullcontext, redirect_stdout
from time import perf_counter_ns
from unittest.mock import patch

from benchmarks.time_objects import require

RST = "astroplan-scheduling.rst"
SOURCE = (
    "cb9573c9197011f12212f06d968993abc6c6a24c2e9ca9f366d533bae5384c2a",
    "https://raw.githubusercontent.com/astropy/astroplan/"
    "17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst",
)
REPAIRS = {
    322: (
        "prior_schedule(blocks, priority_schedule)",
        "prior_scheduler(blocks, priority_schedule)",
    ),
    398: (
        "schedule = Schedule(start_time, end_time)",
        "schedule = Schedule(noon_before, noon_after)",
    ),
}
APO = {
    "source": "IRAF Observatory Database",
    "elevation": 2798,
    "name": "Apache Point Observatory",
    "longitude_unit": "degree",
    "latitude_unit": "degree",
    "latitude": 32.78,
    "elevation_unit": "meter",
    "longitude": 254.17999999999998,
    "timezone": "US/Mountain",
    "aliases": ["Apache Point Observatory", "Apache Point"],
}
ICRS_DEG = {
    "Deneb": (310.35797975, 45.28033881),
    "M13": (250.423475, 36.46131944),
    "Alpha Centauri A": (219.90205833, -60.83399269),
}


def statements(raw, adapted):
    # This is executable documentation. Never parse or run unverified input.
    require(hashlib.sha256(raw).hexdigest() == SOURCE[0], "tutorial digest")
    doc = raw.decode()
    lines = doc.splitlines()
    steps = []
    for example in doctest.DocTestParser().get_examples(doc):
        at = example.lineno + 1
        source = example.source
        if adapted and at in REPAIRS:
            before, after = REPAIRS[at]
            require(source.strip() == before, "repair drift")
            source = after + "\n"
        steps.append((at, "single", source))

    # The custom Scheduler is a literal Python listing, outside any prompts.
    code = textwrap.dedent("\n".join(lines[507:586]))
    for node in ast.parse(code).body:
        steps.append((507 + node.lineno, "single", ast.get_source_segment(code, node) + "\n"))
    for start in (255, 330, 408, 621):
        end = start - 1
        while end < len(lines) and (not lines[end] or lines[end].startswith(" ")):
            end += 1
        steps.append((start, "exec", textwrap.dedent("\n".join(lines[start - 1 : end])) + "\n"))
    require(len(steps) == 84, "tutorial length")
    return sorted(steps)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def array(a):
    import numpy as np

    data = np.asarray(a)
    if data.dtype.hasobject:
        payload = digest([encode(v) for v in data.flat])
    else:
        payload = hashlib.sha256(data.tobytes()).hexdigest()
    desc = [
        type(a).__name__,
        str(getattr(a, "unit", "")),
        data.dtype.str,
        list(data.shape),
        list(data.strides),
        data.flags.num,
        payload,
    ]
    if hasattr(a, "mask"):
        desc.append(array(a.mask))
    return desc


def encode(value):
    import numpy as np
    from astropy.coordinates import SkyCoord
    from astropy.time import Time, TimeDelta

    if isinstance(value, (Time, TimeDelta)):
        return [value.format, value.scale, value.precision, array(value.jd1), array(value.jd2)]
    if isinstance(value, SkyCoord):
        return [
            value.frame.name,
            type(value.data).__name__,
            [[k, array(getattr(value.data, k))] for k in value.data.components],
        ]
    if isinstance(value, dict):
        return [[encode(k), encode(v)] for k, v in value.items()]
    if isinstance(value, (tuple, list)):
        return [encode(v) for v in value]
    if isinstance(value, (np.ndarray, np.generic)):
        return array(value)
    if value is None or type(value) in (bool, str, int, float):
        return value
    raise TypeError(type(value).__name__)


def snapshot(schedule):
    rows = []
    for slot in schedule.slots:
        block = slot.block
        row = [
            slot.start,
            slot.end,
            slot.duration,
            slot.occupied,
            slot.middle,
            type(block).__name__,
        ]
        if block is not None:
            row += [block.start_time, block.end_time, block.duration]
            if hasattr(block, "target"):
                row += [
                    block.name,
                    block.target.name,
                    block.target.coord,
                    block.priority,
                    block.configuration,
                    getattr(block, "constraints_value", None),
                ]
                for field in ("constraints", "_all_constraints"):
                    constraints = getattr(block, field, None)
                    row.append(
                        None
                        if constraints is None
                        else [(type(c).__name__, vars(c)) for c in constraints]
                    )
            else:
                row.append(block.components)
        rows.append(encode(row))
    return [len(rows), len(schedule.observing_blocks), digest(rows)]


def replay(path, adapted, scope=nullcontext):
    import matplotlib
    import matplotlib.pyplot as plt
    import numpy as np
    from astroplan.constraints import Constraint
    from astroplan.scheduling import Scheduler, Scorer
    from astropy import units as u
    from astropy.coordinates import ICRS, EarthLocation, name_resolve
    from astropy.coordinates.sites import SiteRegistry
    from astropy.utils import iers

    steps = [
        (at, mode, compile(source, f"{RST}@{at}", mode))
        for at, mode, source in statements(path.read_bytes(), adapted)
    ]
    names, displays, figures, schedules, observers, tables, scores, constraints = (
        [] for _ in range(8)
    )
    stdout = io.StringIO()
    original, score, constraint = Scheduler.__call__, Scorer.create_score_array, Constraint.__call__

    def resolve(name, *args, **kwargs):
        names.append(name)
        ra, dec = ICRS_DEG[name]
        return ICRS(ra * u.deg, dec * u.deg)

    def call(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        schedules.append([type(self).__name__, *snapshot(result)])
        tables.append(result)
        if all(self.observer is not other for other in observers):
            observers.append(self.observer)
        return result

    def score_call(self, *args, **kwargs):
        result = score(self, *args, **kwargs)
        scores.append(array(result))
        return result

    def constraint_call(self, *args, **kwargs):
        result = constraint(self, *args, **kwargs)
        constraints.append([type(self).__name__, array(result)])
        return result

    def display(obj):
        if obj is not None:
            displays.append([type(obj).__name__, re.sub(r" at 0x[0-9a-f]+", "", repr(obj))])

    def show():
        figure = plt.gcf()
        figure.canvas.draw()
        # Astroplan iterates set(targets) with identity-hashed objects. Keep
        # both the natural raster and the order-independent scientific curves.
        lines = [line for ax in figure.axes for line in ax.lines]
        order = [line.get_label() for line in lines]
        curves = sorted((line.get_label(), array(line.get_xydata())) for line in lines)
        figures.append(
            [order, hashlib.sha256(figure.canvas.buffer_rgba()).hexdigest(), digest(curves)]
        )
        plt.close(figure)

    shared = {"__name__": "__main__"}
    failure = None
    np.random.seed(0)
    with (
        iers.conf.set_temp("auto_download", False),
        patch.object(EarthLocation, "_site_registry", SiteRegistry.from_json({"apo": APO})),
        patch.object(name_resolve, "get_icrs_coordinates", resolve),
        patch.object(Scheduler, "__call__", call),
        patch.object(Constraint, "__call__", constraint_call),
        patch.object(Scorer, "create_score_array", score_call),
        patch.object(sys, "displayhook", display),
        patch.object(plt, "show", show),
        matplotlib.rc_context({"svg.hashsalt": "rastropy"}),
        redirect_stdout(stdout),
        warnings.catch_warnings(record=True) as caught,
    ):
        iers.IERS_Auto.open()
        warnings.simplefilter("always")
        start = perf_counter_ns()
        with scope():
            for number, (line, mode, compiled) in enumerate(steps, 1):
                namespace = shared if mode == "single" else {"__name__": "__main__"}
                try:
                    exec(compiled, namespace)
                except NameError as exc:
                    if adapted or line != 322 or exc.name != "prior_schedule":
                        raise
                    failure = [line, type(exc).__name__, str(exc)]
                    break
        elapsed = perf_counter_ns() - start
        messages = [[w.category.__name__, str(w.message)] for w in caught]
        tabular = []
        for schedule in tables:
            table = schedule.to_table(show_transitions=True, show_unused=True)
            tabular.append(digest([[k, array(table[k])] for k in table.colnames]))
        caches = [[len(o._altaz_cache), digest(encode(o._altaz_cache))] for o in observers]
    return elapsed, dict(
        steps=number,
        failure=failure,
        schedules=schedules,
        tables=tabular,
        caches=caches,
        constraints=[len(constraints), digest(constraints)],
        scores=[len(scores), digest(scores)],
        figures=figures,
        displays=[len(displays), digest(displays)],
        names=names,
        warnings=[len(messages), digest(messages)],
        stdout=digest(stdout.getvalue()),
    )
