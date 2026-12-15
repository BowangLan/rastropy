"""Compare all observations before computing descriptive paired timing ratios."""

import argparse
import json
from pathlib import Path
from statistics import median

import replay


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_observation(d, mapped):
    for field, shape, unit in (
        ("cube", [450, 150, 150], "K"),
        ("sub_cube", [450, 38, 57], "K"),
        ("sub_cube_slab", [226, 38, 57], "K"),
        ("moment_0", [38, 57], "K km / s"),
        ("moment_1", [38, 57], "km / s"),
        ("hi_column_density", [38, 57], "1 / cm2"),
    ):
        data = d[field]["values"]
        require(data["shape"] == shape and data["unit"] == unit, f"wrong {field}")
        require(0 < data["finite"] and len(data["c_order"]) == 64, f"empty {field}")
    require(d["closed"] is True, "HI FITS leak")
    require(len(d["plots"]) == (6 if mapped else 3), "wrong figure count")
    require(("alias" in d) == mapped, "wrong map variant")
    if mapped:
        require(d["alias"] and d["closed_hhli"], "HHLI alias or file lifetime")
        require(d["input_unit"] == "Jy/beam", "wrong HHLI calibration")
        require(d["herschel_data_nonans"]["shape"] == [2141, 2407], "wrong HHLI shape")
        for field in ("_", "rescaled_herschel_data_nonans"):
            require(d[field]["shape"] == [38, 57], "wrong reprojected dimensions")


def check(folder):
    base = Path(__file__).parent
    code = replay.sha((base / "replay.py").read_bytes())
    lock = replay.sha((base / "uv.lock").read_bytes())
    runtime = None
    observations = {}
    routes = {}
    times = {}
    for label in ("a", "b"):
        for arm in ("stock", "scoped"):
            key = f"radio-{arm}-{label}"
            report = json.loads((folder / f"{key}.json").read_bytes())
            require(report["runner"] == code and report["lock"] == lock, f"{key} stale runner")
            require(report["sources"] == replay.SOURCES, f"{key} changed dataset")
            require(report["backend"] == arm and len(report["runs"]) == 8, f"{key} incomplete")
            config = tuple(report[field] for field in ("versions", "python", "affinity"))
            if runtime is None:
                runtime = config
            require(runtime == config, f"{key} changed runtime")
            for idx, row in enumerate(report["runs"]):
                mapped = idx % 4 in (1, 2)
                require(row["hhli"] is mapped and row["iteration"] == idx // 2, f"{key} order")
                d = row["observed"]
                verify_observation(d, mapped)
                ref = observations.setdefault(mapped, d)
                diff = sorted(k for k in ref.keys() | d.keys() if ref.get(k) != d.get(k))
                require(d == ref, f"{key} {idx} observable mismatch {diff}")
                if arm == "stock":
                    require(not row["dispatch"], f"{key} contaminated stock run")
                else:
                    native = {op: n for op, route, _, n in row["dispatch"] if route == "rust"}
                    for op in ("Quantity.stack", "fits.header"):
                        require(native.get(op, 0) > 0, f"{key} missing {op}")
                    require(native == routes.setdefault(mapped, native), f"{key} changed route")
                ns = row["ns"]
                require(all(type(t) is int and t > 0 for t in ns.values()), f"{key} clock")
                require(ns["hi"] + ns["map"] + ns["render_exit"] == ns["total"], f"{key} total")
                if idx >= 2:
                    times[arm, label, idx] = ns["total"]

    for field in ("cube", "sub_cube", "sub_cube_slab", "moment_0", "moment_1", "hi_column_density"):
        require(observations[True][field] == observations[False][field], f"map changed {field}")
    result = {}
    for mapped in (False, True):
        keys = [
            (label, i) for label in ("a", "b") for i in range(2, 8) if (i % 4 in (1, 2)) == mapped
        ]
        ratios = [times["stock", *k] / times["scoped", *k] for k in keys]
        result["hi_hhli" if mapped else "hi"] = {
            "observations_matched": 16,
            "native": routes[mapped],
            "median_seconds": {
                arm: median(times[arm, *k] for k in keys) / 1e9 for arm in ("stock", "scoped")
            },
            "warm_ratios": ratios,
            "median_ratio": median(ratios),
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(check(parser.parse_args().folder), indent=2))
