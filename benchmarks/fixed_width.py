"""Opt-in Table.read benchmarks. The survey is real, the scaling data are synthetic."""

import gzip
import hashlib
import re
from itertools import accumulate, islice
from pathlib import Path

from .sky_search import SDSS_ROWS, SDSS_SHA

OBSERVED = {
    "read_sdss": "Read RA, Dec and redshift from the gzip SDSS DR7 quasar file",
    "read_sdss_all": "Read all 74 fields from the gzip SDSS DR7 quasar file",
}
READ_CASES = {
    **OBSERVED,
    "read_fixed": "Parse six fixed-width fields from a decoded synthetic survey",
    "read_projected": "Parse RA and Dec from a decoded six-field synthetic survey",
}
SIZES = dict(smoke=512, medium=100_000, large=500_000, super=1_500_000)
SCHEMA = ["id", "ra", "dec", "z", "mag", "flag"]


def estimate(case, tier):
    if case in OBSERVED:
        return (1900 if case == "read_sdss_all" else 1600), False
    if tier not in SIZES:
        return float(1 << 31), True
    return 400 + SIZES[tier] * 1120 / 2**20, tier in ("large", "super")


def _options(names, fields, include=None, skip=0):
    # Input positions are one-based and inclusive, as in the DR7 data dictionary.
    options = dict(
        format="ascii.fixed_width_no_header",
        names=names,
        data_start=skip,
        col_starts=[a - 1 for a, _ in fields],
        col_ends=[b - 1 for _, b in fields],
        guess=False,
    )
    if include is not None:
        options["include_names"] = include
    return options


def sdss_options(path, all_columns=False):
    if (
        not path.is_file()
        or not 0 < path.stat().st_size <= 16 * 2**20
        or hashlib.sha256(path.read_bytes()).hexdigest() != SDSS_SHA
    ):
        raise ValueError("requires the pinned SDSS DR7 quasar catalogue")
    with gzip.open(path, "rt", encoding="ascii") as handle:
        header = list(islice(handle, 80))
    fields = [
        (int(m[1]), int(m[2]))
        for line in header[:77]
        if (m := re.match(r"^\s*\d+\s+(\d+)\s+(\d+)\s", line))
    ]
    if len(fields) != 74 or fields[1:4] != [(19, 29), (30, 40), (41, 47)]:
        raise ValueError("unexpected SDSS header")
    names = ["sdss_id", "ra", "dec", "z"] + [f"field{i}" for i in range(5, 75)]
    # Astropy removes two blank lines before applying data_start.
    return _options(names, fields, None if all_columns else names[1:4], skip=78)


def synthetic(n, seed, project):
    import random

    rng = random.Random(seed)
    widths = (10, 12, 12, 9, 9, 3)
    fields = [(end - width + 1, end) for end, width in zip(accumulate(widths), widths, strict=True)]
    text = "".join(
        f"{i:010d}{rng.uniform(0, 360):12.7f}{rng.uniform(-90, 90):12.7f}"
        f"{rng.uniform(0, 5):9.6f}{rng.uniform(12, 24):9.5f}{rng.randrange(8):3d}\n"
        for i in range(n)
    )
    return text, _options(SCHEMA.copy(), fields, SCHEMA[1:3] if project else None)


def build_read(case, tier, seed, path):
    import numpy as np
    from astropy.table import Table

    from rastropy.table import Table as Candidate

    from .workloads import Workload

    if case in OBSERVED:
        if path is None or tier != "medium":
            raise ValueError("use --sdss-dr7 and --tier medium for the complete survey")
        source = Path(path)
        options = sdss_options(source, case == "read_sdss_all")
        sha, n = SDSS_SHA, SDSS_ROWS
    else:
        if path is not None or tier not in SIZES:
            raise ValueError("generated reader cases require smoke through super and no input")
        n = SIZES[tier]
        source, options = synthetic(n, seed, case == "read_projected")
        sha = hashlib.sha256(source.encode("ascii")).hexdigest()
    selected = options.get("include_names", options["names"])

    def evaluate(cls):
        table = cls.read(source, **options)
        if type(table) is not cls or len(table) != n or table.colnames != selected:
            raise AssertionError("unexpected returned table")
        arrays = {}
        for name, col in table.columns.items():
            data = np.asarray(col)
            if data.dtype.kind in "US":
                # The artifact format accepts only numeric dtypes. A zero-copy
                # view retains every byte, including padding and byte order.
                key = f"{name}@{data.dtype.str}"
                arrays[key] = data.view(np.uint8).reshape(n, data.dtype.itemsize)
            else:
                arrays[name] = data
            if np.ma.isMaskedArray(col):
                arrays[name + "_mask"] = np.ma.getmaskarray(col)
        return arrays

    return Workload(
        case,
        lambda: evaluate(Table),
        lambda: evaluate(Candidate),
        n,
        rtol=0,
        atol=0,
        category="table",
        description=READ_CASES[case],
        fixture_metadata=dict(
            rows=n,
            selected=selected,
            fields=len(options["names"]),
            observations=case in OBSERVED,
            gzip_in_clock=case in OBSERVED,
            input_sha256=sha,
            project_votes=0,
        ),
    )
