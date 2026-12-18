"""Verify the stock-only factorial probe and reconstruct both fitted spectra."""

import argparse
import json
from pathlib import Path

import numpy as np
from analysis import read
from run import HERE, require, s, sha
from schedule import ENV
from verify import digest, valid

REVISION = "b3521e52868a9d9cc075f0ebf11ca44230a8f59a"


def verify():
    pins = read("libraries/pins")
    require(set(pins) == {"one", "two", "three"}, "replicas")
    first = read("large")
    second = read("shared/large")
    refs = (first["reference"], second["reference"])
    inputs = (first["processes"]["stock"]["inputs"], second["inputs"])
    require(refs[0]["basis"] == refs[1]["basis"] and refs[0]["fit"] != refs[1]["fit"], "design")
    params = {}
    changed = 0
    binaries = set()
    for name, h in pins.items():
        path = HERE / "libraries" / (name + ".json")
        require(sha(path) == h, "record")
        doc = json.loads(path.read_bytes())
        host = doc["host"]
        require(
            host["revision"] == REVISION
            and host["python"] == "3.12.16"
            and host["environment"] == ENV
            and len(host["cpus"]) == 1
            and host["schedule"] == first["host"]["schedule"],
            "runtime",
        )
        require(
            doc["atlas"] == s.ATLAS
            and doc["script"] == sha(HERE / "diagnostic.py")
            and doc["helper"] == sha(HERE.parent / "development281/blas_probe.py"),
            "probe",
        )
        cases = doc["cases"]
        require([v["tag"] for v in cases] == ["00", "10", "01", "11"], "cross")
        defaults = cases[0]["libraries"]
        for v in cases:
            lib = v["libraries"]
            for j, k in enumerate(("numpy", "scipy")):
                require(
                    lib[k]["core"] == ("Haswell" if v["tag"][j] == "1" else defaults[k]["core"]),
                    "selection",
                )
                require(
                    valid(lib[k]["library"]) and lib["features"] == defaults["features"],
                    "installation",
                )
            binaries.add((lib["numpy"]["library"], lib["scipy"]["library"]))
            core = lib["numpy"]["core"]
            require(core in ("SkylakeX", "Haswell"), "observed cores")
            index = int(core == "Haswell")
            obs = v["observed"]
            require(
                v["inputs"] == inputs[index]
                and obs == {k: r["output"] for k, r in refs[index].items()},
                "reference",
            )
            coeffs = np.asarray(v["coefficients"], dtype="<f8")
            sv = np.asarray(v["singular"], dtype="<f8")
            require(
                coeffs.shape == sv.shape == (4,)
                and digest(coeffs.tobytes()) == obs["fit"]["params"][-1]
                and digest(sv.tobytes()) == obs["fit"]["solver"]["singular_values"][-1],
                "solver values",
            )
            params[index] = coeffs
        changed += int(cases[0]["observed"] != cases[1]["observed"])
        require(
            cases[0]["observed"] == cases[2]["observed"]
            and cases[1]["observed"] == cases[3]["observed"],
            "SciPy",
        )
    require(len(binaries) == 1 and changed > 0 and len(params) == 2, "contrast")
    print(f"12 stock fits verified, NumPy core changed the result on {changed} of 3 hosts")
    print("Maximum coefficient change", float(np.max(np.abs(params[0] - params[1]))))
    return params, refs


def replay(atlas, params, refs):
    from astropy.modeling import models

    import rastropy as rt

    x, y, _ = s._solar(atlas, "large")
    predictions = []
    for i in range(2):
        m = models.Chebyshev1D(3, domain=(x[0], x[-1]))
        m.parameters = params[i]
        stock = m(x)
        with rt.accelerate_polynomial_fits(models=True) as scope:
            current = m(x)
        require(scope.restored and scope.evaluations == 1, "dispatch")
        require(
            stock.tobytes() == current.tobytes()
            and digest(stock.tobytes()) == refs[i]["values"]["output"][0][-1],
            "prediction",
        )
        require(
            digest((y - current).tobytes()) == refs[i]["fit"]["output"]["residual"][-1], "residual"
        )
        predictions.append(stock)
    delta = np.abs(predictions[0] - predictions[1])
    print("Changed fitted samples", int(np.count_nonzero(delta)))
    print("Maximum flux change", float(delta.max()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--atlas", type=Path)
    options = parser.parse_args()
    result = verify()
    if options.atlas:
        replay(options.atlas, *result)
