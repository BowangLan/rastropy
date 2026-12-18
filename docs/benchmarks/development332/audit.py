"""Independently compare every flux fit trial of the unmodified Crab tutorial."""

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def worker(role):
    import numpy as np
    from gammapy.datasets import FluxPointsDataset
    from gammapy.maps import Map
    from gammapy.stats.fit_statistics import FitStatistic

    from docs.benchmarks.development332.worker import run

    original = FitStatistic.stat_sum_dataset.__func__
    rows = []

    def field(value):
        a = np.asarray(value)
        return [a.dtype.str, list(a.shape), a.tobytes().hex()]

    @classmethod
    def observe(cls, dataset):
        if type(dataset) is not FluxPointsDataset:
            return original(cls, dataset)
        # Same selection and reduction as FitStatistic.stat_sum_dataset in 2.2.
        full = cls.stat_array_dataset(dataset)
        mask = None
        selected = full
        if dataset.mask is not None:
            mask = dataset.mask.data if isinstance(dataset.mask, Map) else dataset.mask
            selected = full[mask]
        total = np.sum(selected)
        rows.append(
            dict(
                statistic=dataset.stat_type,
                bins=full.size,
                parameters=field(dataset.models.parameters.value),
                array=field(full),
                mask=field(mask) if mask is not None else None,
                total=field(total),
            )
        )
        return total

    with patch.object(FitStatistic, "stat_sum_dataset", observe):
        result = run(role, ROOT / "src")
    Path("trials.json").write_text(
        json.dumps(
            dict(
                rows=rows,
                observed=result["observed"],
                calls=result["calls"],
                native=result["native"],
            ),
            sort_keys=True,
            allow_nan=False,
        )
    )


def compare(out):
    import itertools
    from importlib.metadata import version

    def digest(a):
        return sha(json.dumps(a, sort_keys=True, allow_nan=False).encode())

    a, b = [json.loads((out / role / "trials.json").read_bytes()) for role in ("stock", "current")]
    assert not a["native"] and not a["calls"] and b["native"]
    assert a["rows"] == b["rows"] and a["observed"] == b["observed"]
    fits = []
    for (bins, kind), trial in itertools.groupby(
        a["rows"], key=lambda x: (x["bins"], x["statistic"])
    ):
        data = list(trial)
        fits.append(
            dict(
                bins=bins,
                statistic=kind,
                trials=len(data),
                hashes={
                    k: digest([d[k] for d in data])
                    for k in ("parameters", "array", "mask", "total")
                },
            )
        )
    assert len(fits) == 6
    for kind in ("chi2", "distrib", "profile"):
        count = sum(d["trials"] for d in fits if d["statistic"] == kind)
        prefix = "gammapy.FluxPointsDataset.stat_array|"
        assert b["calls"][prefix + "gammapy|" + kind] == 2
        assert b["calls"][prefix + "rust|" + kind] == count - 2 > 0
    report = dict(
        fits=fits,
        calls=b["calls"],
        native=b["native"],
        observed=digest(a["observed"]),
        python=platform.python_version(),
        versions={n: version(n) for n in ("gammapy", "astropy", "numpy", "scipy", "iminuit")},
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        audit_sha256=sha(Path(__file__).read_bytes()),
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "compare":
        compare(Path(sys.argv[2]))
    else:
        worker(sys.argv[1])
