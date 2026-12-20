"""Compare Astropy, the default Rastropy scope and masks=True, in order of row count."""

import argparse

from docs.benchmarks.development377.analysis import data
from docs.benchmarks.development377.snippets import CONTEXT, action, detail, setup
from docs.benchmarks.development377.study import CLOCKS, MODES, TASKS
from docs.benchmarks.development377.tasks import CATALOGS, HERE
from docs.benchmarks.development377.verify import REVISION
from scripts.method_comparison import PROJECT, generate, pair, portable, view
from scripts.paired_bars import elapsed

ORDER = sorted(TASKS, key=lambda key: -CATALOGS[key].rows)
PAIRS = [
    pair("main", "Astropy vs. Rust scan", "stock", "current"),
    pair("prior", "Astropy vs. default", "stock", "prior"),
    pair("change", "Default vs. Rust scan", "prior", "current"),
]
VIEWS = [
    view(
        "read",
        "Table.read",
        "read",
        ORDER,
        "All three methods keep missing values masked. Choose Astropy or the default "
        "Rastropy scope as a baseline. Rust scan means masks=True, which checks numeric "
        "fields on seven tables. Run one example at a time to limit memory use.",
    ),
    view(
        "map",
        "Read, bin and save",
        "map",
        ORDER,
        "Each job includes the read, binning positions into a 360 × 180 count map and "
        "writing one FITS file. Rust scan means masks=True. Only the read changes. "
        "Use fresh output paths.",
    ),
]
CHARTS = {
    "read": ("Table.read on FITS catalogs", "Astropy vs. Rastropy with masks=True", "read", 0),
    "map": ("From FITS table to sky map", "Read, bin positions and write one FITS file", "map", 0),
    "change": ("Does masks=True help?", "Table.read with two Rastropy settings", "read", 2),
}


def context(group):
    return f"{group['rows']:,} rows · {group['fields']} columns"


def interactive(groups):
    rows = {}
    for key in ORDER:
        g = groups[key]
        examples = {
            c: dict(setup=setup(c), **{m: action(key, c, m) for m in MODES}) for c in CLOCKS
        }
        rows[key] = dict(
            key=key,
            call=g["title"],
            context=context(g),
            rounds=g["rounds"],
            explain=detail(key),
            source=f"{PROJECT}/blob/{REVISION}/examples/catalog_counts.py#L14-L61",
            scopes={p["id"]: "rastropy." + CONTEXT[p["methods"][1]] for p in PAIRS},
            examples=examples,
            clocks=g["clocks"],
        )
    return portable(
        377,
        "Astropy vs. Rastropy on eight FITS tables",
        "Row count",
        dict(stock="Astropy", prior="Default", current="Rust scan"),
        PAIRS,
        VIEWS,
        rows,
    )


def entries():
    groups = data()
    for name, (title, subtitle, clock, pair_index) in CHARTS.items():
        keys = PAIRS[pair_index]["methods"]
        methods = ("Astropy", "Rastropy") if pair_index == 0 else ("Default", "Rust scan")
        rows = []
        for key in ORDER:
            g = groups[key]
            q = g["clocks"][clock]
            rows.append(
                dict(
                    id=key,
                    label=g["title"],
                    detail=context(g),
                    score=q["scores"]["-".join(keys)],
                    times=q["times"],
                )
            )
        for small in (False, True):
            path = HERE / (name + ("-mobile" if small else "") + ".svg")
            yield path, elapsed(rows, title, subtitle, small, names=methods, keys=keys)
    yield HERE / "compare.html", interactive(groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    generate(entries(), parser.parse_args().check)
