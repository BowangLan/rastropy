"""Exercise negative checks, including the timing-control veto."""

from copy import deepcopy

from report import HERE, analyze, read, require, validate_all


def must_reject(inputs, key):
    try:
        validate_all(*inputs)
    except ValueError as exc:
        require(str(exc) == key, f"unexpected failure for {key}")
    else:
        raise AssertionError(key)


def verify():
    plan, rows, sdss = [read(HERE / name) for name in ("plan.json", "notebook.json", "sdss.json")]
    validate_all(plan, rows, sdss)
    original = (plan, rows, sdss)
    grid = next(i for i, r in enumerate(rows) if r["backend"] == "grid")
    for path, value, key in [
        ((0, "grid", "grids", "digest"), "", "grid observations"),
        ((1, grid, "grid", "restored"), False, "grid dispatch"),
        ((1, grid, "grid", "fallbacks"), 1, "grid dispatch"),
        ((1, grid, "observed", "chain", "sha256_c"), "", "observed"),
        ((1, grid, "observed", "warnings"), [["UserWarning", "changed"]], "observed"),
        ((1, grid, "observed", "rng", 2), -1, "observed"),
        ((1, grid, "native"), None, "native extension"),
        ((1, 0, "backend"), "repeat", "arm"),
        ((1, 0, "total_ns"), 0, "elapsed"),
        ((1, 0, "cpus"), [], "affinity"),
        ((2, "cases", 0, "records", 2, "hits"), 0, "SDSS dispatch"),
        ((2, "cases", 2, "records", 51, "digest"), "", "SDSS result"),
        ((2, "cases", 2, "output", "strides"), [16], "output"),
    ]:
        data = deepcopy(original)
        obj = data
        for field in path[:-1]:
            obj = obj[field]
        obj[path[-1]] = value
        must_reject(data, key)
    must_reject((plan, rows[:-1], sdss), "notebook rounds")
    must_reject((plan, rows + rows[:1], sdss), "notebook rounds")

    arms = ("stock", "repeat", "scope", "local")
    for control, expected in ((100, "Clears 100×"), (200, "Inconclusive")):
        samples = [
            dict(backend=k, total_ns=v) for k, v in zip(arms, (100, control, 1, 1), strict=True)
        ]
        result = analyze("unit", samples * 6, arms, arms[1:])
        require(result["comparisons"][-1]["decision"] == expected, "control veto")
    print("15 malformed records rejected and both threshold outcomes verified")


if __name__ == "__main__":
    verify()
