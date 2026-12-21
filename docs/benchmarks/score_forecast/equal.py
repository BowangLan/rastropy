"""Reproduce just the equal-weight forecasts without running the later weighted fits."""

import argparse

from docs.benchmarks.bls_objective import verify
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.score_forecast import analysis as a
from docs.benchmarks.score_forecast import graphic


def files(rows):
    return {
        "equal.csv": a.csv_bytes([a.flat(row, k) for row in rows for k in a.KEYS[:2]]),
        "contrast.svg": graphic.primary(rows).encode(),
        "contrast-mobile.svg": graphic.primary(rows, mobile=True).encode(),
    }


def publish(*, git=False, check=False, refit=False):
    records, _ = verify.known_records(git=git, grids=refit, refit=refit)
    rows = a.evaluate(a.base.systems(records), a.sample.observations(), a.KEYS[:2])
    for name, data in files(rows).items():
        path = a.HERE / name
        if check:
            require(path.read_bytes() == data, "rebuild " + name)
        else:
            path.write_bytes(data)
    for key in a.KEYS[:2]:
        stats = a.metrics(rows, key)
        print(key, stats["contrast"], stats["limits"], stats["selected"])
    d = a.compare(rows, 0, 1)
    print({k: v for k, v in d.items() if k != "fraction"})
    print(a.sensitivity(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="verify measured source files")
    parser.add_argument("--refit", action="store_true", help="verify grids and replay tied peaks")
    parser.add_argument("--check", action="store_true", help="verify the charts and CSV")
    publish(**vars(parser.parse_args()))
