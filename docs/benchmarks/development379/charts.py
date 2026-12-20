"""Present the original constructor, the default collection scope and scalars=True."""

import argparse

from docs.benchmarks.development379.analysis import data
from docs.benchmarks.development379.study import MODES
from docs.benchmarks.development379.tasks import CASES, HERE, TASKS
from docs.benchmarks.development379.verify import REVISION
from scripts.method_comparison import PROJECT, generate, pair, portable, view
from scripts.paired_bars import elapsed

INFO = {
    "scalar": (
        "Python floats",
        "4,096 individual angles",
        "Default leaves scalar creation to Astropy. The repeat check for the primary "
        "comparison failed.",
    ),
    "degrees": (
        "Text unit",
        "4,096 calls with unit='deg'",
        "A simple unit name can use the live Astropy registry in the scalar path.",
    ),
    "angles": (
        "NumPy float64",
        "65,536 individual angles",
        "One Python loop over a NumPy column. Each angle has its own buffer.",
    ),
    "epochs": (
        "NumPy int32",
        "65,536 observing days",
        "The default dtype converts integer inputs to float64. Both methods do that work.",
    ),
    "redshifts": (
        "NumPy float32",
        "4,096 dimensionless values",
        "Preserve each NumPy scalar's precision when constructing a dimensionless quantity.",
    ),
    "tiny": (
        "Public code",
        "38 numeric literals",
        "One pass through individual constructors identified in public tutorials and "
        "packages. Seven unit expressions use Astropy.",
    ),
    "public": (
        "Repeated public code",
        "108 passes · 4,104 literals",
        "Replay the 38 expressions in order. These timings exclude the applications "
        "that contain them.",
    ),
    "catalog": (
        "Read file and make objects",
        "546,856 individual angles",
        "Open the SDSS FITS file, prepare a list of floats, then construct one "
        "independent angle per entry.",
    ),
    "collect": (
        "Collect existing objects",
        "4,096 quantities to one array",
        "Both scopes collect measurements that were constructed outside the clock. This "
        "isolates collection cost.",
    ),
    "packed": (
        "Build and collect",
        "4,096 floats to one array",
        "Construct the independent measurements, then pack them into one array. Both steps count.",
    ),
    "array": (
        "Five bands at once",
        "4,096 rows of five magnitudes",
        "Each value here is a small vector. Both scopes delegate to Astropy.",
    ),
    "flags": (
        "Python booleans",
        "4,096 SDSS quality flags",
        "Both scopes delegate individual booleans to Astropy.",
    ),
    "column": (
        "Single array",
        "546,856 angles in one call",
        "The NumPy input is ready before the clock. This returns one array and leaves "
        "conversion to Astropy.",
    ),
}
SCOPE = dict(prior="rt.accelerate_quantities()", current="rt.accelerate_quantities(scalars=True)")
PAIRS = [
    pair("main", "Astropy vs. scalars=True", "stock", "current"),
    pair("prior", "Astropy vs. default scope", "stock", "prior"),
    pair("change", "Default scope vs. scalars=True", "prior", "current"),
]
VIEWS = [
    view(
        "all",
        "All 13 cases",
        "wall",
        TASKS,
        "Change the pair to isolate the scalar option. Each row measures one batch. "
        "The default scope already collects existing measurements into a single array.",
    ),
    view(
        "measure",
        "Scalar loops",
        "wall",
        TASKS[:5] + ("catalog",),
        "Each entry becomes a separate Astropy Quantity. Only the full catalog row "
        "includes reading the FITS file.",
    ),
    view(
        "use",
        "Public literals",
        "wall",
        ("tiny", "public"),
        "These are individual constructor expressions extracted from public code. "
        "Application runtime is outside the clock.",
    ),
    view(
        "pack",
        "Arrays and delegation",
        "wall",
        TASKS[8:],
        "Only the first two cases use the collector. The last three expose the cost of "
        "delegating to Astropy.",
    ),
]


def scripts(key):
    name = CASES[key].function
    setup = (
        "from pathlib import Path\nimport rastropy as rt\n"
        f"from examples.quantity_scalars import {name}\n"
        "from docs.benchmarks.development379.tasks import prepare\n"
        f"args = prepare(Path('.'), {key!r})"
    )
    call = f"result = {name}(*args)"
    return dict(setup=setup, stock=call, **{k: f"with {s}:\n    {call}" for k, s in SCOPE.items()})


def interactive(groups):
    records = {}
    for k, g in groups.items():
        label, detail, why = INFO[k]
        source = "common_calls" if k in ("collect", "scalar", "angles") else "quantity_scalars"
        records[k] = dict(
            key=k,
            call=label,
            context=detail,
            rounds=g["rounds"],
            explain=why,
            source=f"{PROJECT}/blob/{REVISION}/examples/{source}.py",
            scopes={p["id"]: SCOPE[p["methods"][1]] for p in PAIRS},
            examples={"wall": scripts(k)},
            clocks={"wall": g},
        )
    assert tuple(MODES) == ("stock", "prior", "current")
    return portable(
        379,
        "Astropy vs. Rastropy · Quantity",
        "Study order",
        dict(stock="Astropy", prior="Default", current="Scalars"),
        PAIRS,
        VIEWS,
        records,
    )


def entries():
    groups = data()
    rows = [
        dict(
            id=k,
            label=INFO[k][0],
            detail=INFO[k][1],
            times=g["times"],
            score=g["scores"]["stock-current"],
        )
        for k, g in groups.items()
    ]
    for small in (False, True):
        name = "elapsed-mobile.svg" if small else "elapsed.svg"
        yield (
            HERE / name,
            elapsed(rows, "Creating quantities", "Astropy vs. Rastropy with scalars=True", small),
        )
    yield HERE / "compare.html", interactive(groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    generate(entries(), parser.parse_args().check)
