"""Differential checks on real prepared inputs for both Astropy fast BLS objectives."""

import argparse
import hashlib
import json
import os
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import methods

import rastropy
from benchmarks import transit_survey as survey
from docs.benchmarks.development272.report import K, read
from docs.benchmarks.development275.schedule import require, sha
from rastropy import _native

RAW = K.parents[1] / "development209/raw"
C_KERNEL = methods.bls_impl


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def kepler():
    import lightkurve as lk
    import requests
    from astropy.table import Table

    for name, expected in read(K / "data.json").items():
        require(sha(RAW / name) == expected, "changed MAST file")
    table = Table.read(RAW / "kepler69-query209/search-table.ecsv", format="ascii.ecsv")
    with (
        patch.object(requests.Session, "request", side_effect=ValueError("network access")),
        lk.conf.set_temp("cache_dir", str(RAW / "kepler69-acquisition209")),
    ):
        collection = lk.SearchResult(table).download_all()
    require(len(collection) == 17 and lk.__version__ == "2.6.0", "wrong Kepler input")
    curve = collection.stitch().flatten(window_length=901).remove_outliers()
    first = curve.to_periodogram(
        method="bls", period=np.linspace(1, 20, 10000), frequency_factor=500
    )
    mask = first.get_transit_mask(
        period=first.period_at_max_power,
        transit_time=first.transit_time_at_max_power,
        duration=first.duration_at_max_power,
    )
    curve[~mask].to_periodogram("bls", period=np.linspace(1, 300, 10000), frequency_factor=500)
    return ["short", "long"]


def ztf(catalog):
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        survey.prepare(catalog, folder)
        with np.load(folder / "stars.npz", allow_pickle=False) as f:
            curves = [(int(key), f[key]) for key in f.files]
    survey.search(curves)
    return [key for key, _ in curves]


def run(kernel, args):
    before = [digest(a) for a in args[:5]]
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        result = kernel(*args)
    require(before == [digest(a) for a in args[:5]], "input mutation")
    require(len(result) == 7, "field count")
    for i, a in enumerate(result):
        require(type(a) is np.ndarray and a.shape == args[3].shape, "result type or shape")
        require(a.dtype == np.dtype("f8") and a.base is None, "dtype or ownership")
        for b in [*result[:i], *args[:5]]:
            require(not np.shares_memory(a, b), "result alias")
    return result, [[w.category.__name__, str(w.message)] for w in recorded]


def verify(label, args, reference):
    a = args[:5]
    row = dict(
        label=label,
        sizes=[len(x) for x in a],
        inputs=[digest(x) for x in a],
        oversample=args[5],
        results={},
    )
    for flag, name in [(True, "likelihood"), (False, "snr")]:
        data = (*args[:6], flag)
        expected, notices = reference if flag else run(C_KERNEL, data)
        actual_workers = []
        for limit in (1, 3):
            with rastropy.accelerate_transit_search(workers=limit) as scope:
                answer, emitted = run(methods.bls_impl, data)
            require(scope.restored and methods.bls_impl is C_KERNEL, "restoration")
            require((scope.accepted, scope.declined) == (1, 0), "delegation")
            require(1 <= scope.last_workers <= limit and notices == emitted, "workers or warnings")
            actual_workers.append(scope.last_workers)
            require(type(answer) is type(expected), "container")
            for x, y in zip(answer, expected, strict=True):
                require(x.strides == y.strides and x.flags.num == y.flags.num, "layout")
                require(x.tobytes() == y.tobytes(), f"unequal {label} {name} output")
        row["results"][name] = dict(
            outputs=[digest(x) for x in expected], warnings=notices, used=actual_workers
        )
    print(label, row["sizes"], actual_workers, flush=True)
    return row


def compare(catalog):
    calls = []

    def save(*args):
        require(len(args) == 7 and args[-1] is True, "expected likelihood")
        result, notices = run(C_KERNEL, args)
        # Consumers can mutate results. Retain a separate snapshot for comparison.
        calls.append((tuple(x.copy() for x in args[:5]) + args[5:], (result, notices)))
        return type(result)(x.copy() for x in result)

    require(_native.build_info()["profile"] == "release", "release wheel required")
    with patch.object(methods, "bls_impl", save):
        labels = kepler() if catalog is None else ztf(catalog)
    require(methods.bls_impl is C_KERNEL, "unexpected environment")
    require(len(calls) == (2 if catalog is None else 32), "wrong call count")
    return dict(
        versions=[sys.version.split()[0], astropy.__version__, np.__version__],
        native=sha(Path(_native.__file__)),
        kernel=sha(Path(sys.modules[C_KERNEL.__module__].__file__)),
        cpus=sorted(os.sched_getaffinity(0)),
        driver=sha(Path(__file__)),
        rows=[verify(key, *call) for key, call in zip(labels, calls, strict=True)],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ztf", type=Path, help="Use ZTF DR24 instead of Kepler-69")
    args = parser.parse_args()
    data = compare(args.ztf)
    with args.output.open("x") as output:
        output.write(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")
