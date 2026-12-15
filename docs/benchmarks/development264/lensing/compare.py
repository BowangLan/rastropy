"""Check original failures, repeats, cross-backend parity and dispatch before reporting speed."""

import argparse
import json
from pathlib import Path

import replay


def require(ok, what):
    if not ok:
        raise ValueError(what)


def check(folder):
    project = Path(__file__).parent
    metadata = {
        "source": replay.NOTEBOOK,
        "runner": replay.sha((project / "replay.py").read_bytes()),
        "lock": replay.sha((project / "uv.lock").read_bytes()),
    }
    runs = {}
    obs = {}
    reference = None
    for label in ("original", "a", "b"):
        for backend in ("stock", "reuse"):
            key = f"{backend}-{label}"
            run = json.loads((folder / f"{key}.json").read_bytes())
            original = label == "original"
            require(run["alias"] is (not original) and run["backend"] == backend, key)
            for name, value in metadata.items():
                require(run[name] == value, f"{key} wrong {name}")
            if reference is None:
                reference = run["environment"]
            require(run["environment"] == reference, f"{key} runtime drift")
            data = run["observed"]
            times = run["ns"]
            require(all(type(t) is int and t > 0 for t in times.values()), f"{key} interval")
            parts = ("mock_entry", "sampler", "plot_exit")
            require(sum(times[p] for p in parts) == times["total"], f"{key} timer")
            require(len(data["mock"]) == 3 and data["rng"][0] == "MT19937", f"{key} inputs")
            if original:
                require(data["failure"] == ["AttributeError", replay.MISSING], f"{key} error")
                require(not data["outputs_present"] and not data["figures"], f"{key} output leak")
            else:
                require(data["failure"] is None, f"{key} sampler failed")
                require(data["chain"]["shape"] == [10000, 2], f"{key} chain")
                require(data["logp"]["shape"] == [10000], f"{key} log probabilities")
                require(data["pixels"]["shape"][-1] == 4, f"{key} RGBA")
            route = run["dispatch"]
            if backend == "stock":
                require(route is None, f"{key} scoped stock")
            else:
                require(route["restored"] and not route["active"], f"{key} restore")
                require(route["searches"] == 1 and route["fallbacks"] == 0, f"{key} search")
                require(route["hits"] >= (1 if original else 10000), f"{key} cold path")
            obs[key] = data
            runs[key] = run

    for key, data in obs.items():
        baseline = obs["stock-original" if key.endswith("-original") else "stock-a"]
        diff = sorted(k for k in data.keys() | baseline.keys() if data.get(k) != baseline.get(k))
        require(data == baseline, f"{key} observable mismatch {diff}")
        require(data["mock"] == obs["stock-original"]["mock"], f"{key} changed mocks")
    require(runs["reuse-a"]["dispatch"] == runs["reuse-b"]["dispatch"], "dispatch drift")
    return {
        "failure_and_adapted_comparisons": "passed",
        "total_speed_ratios": [
            runs[f"stock-{label}"]["ns"]["total"] / runs[f"reuse-{label}"]["ns"]["total"]
            for label in ("a", "b")
        ],
        "qualified_100x_vote": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(check(parser.parse_args().folder), indent=2))
