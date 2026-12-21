"""Read all measured subsets, reconstruct the grids and verify winners with Astropy."""

import argparse
import json
import math
import warnings
from collections import Counter

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_resolution import study
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.record_checks import git_sources
from examples.keller_population import candidate

REVISION = "fc051676874638669e4c0e48df51dcc29111845a"
RUN = 50707649220
JOBS = (
    156470749380,
    156470749489,
    156470749343,
    156470749316,
    156470749257,
    156470749365,
    156470749016,
    156470749333,
    156470749433,
    156470749550,
    156470749293,
)
SOURCES = dict(
    files=384, combined="8204f7d03a674905aa78a6817145e0c58753a27554dc92a211ff92df8a6a6792"
)
HASHES = (
    "71d02f9951ac458fe0e87e0657ae072aa1494fdcbd2044b5e980f062fd0ba6c6",
    "24d6b28f6dcfcb68bcb005ab3a3293c1d7432e8fd41eda61b0cd2a04c1f3b634",
    "6135287d09cf3aa2e1a2a26844dbd6ccb6f1d7204bc844a8b5e942e84881ee2b",
    "96df3395b46505d2eaeb5273a8188bace80585717c247788b9d821a26645a3ea",
    "6ed5fd83ec70e64fcadc1e6a8d833d2e7e1425b7761bc8e93bbb328ac250ac0c",
    "aebc4272ccffe5a388823cd00d6bf9ce47ee49acc6367b7b2d835d4a2a99acbe",
    "525713ae126fd15d4ccded7705281f70b9be6b72a4227a927ffc651e859e46bf",
    "8f11bc64079438bde8ae37cee62d11150d6554030699c9f5f5f4817521a01add",
    "79b86513286d4c1d1b0c93193fc49a6d65646eeaa1c9bb5cc2bb3bc1b5db8502",
    "9a094025324cbd49099c2941ae7a4422fc30f4073953dc66370373cdff66ff18",
    "97275efb9757ed212a9aa693881db655875f276b3da179f38c27d1fc1cd214d5",
    "6f1c7c4b7392f6df280c6e098bdf36d6fc398e144bb97a183e13429d2b8ac3b8",
    "25cd8ff141cebebdb0b6579cb7995367029f4039647e070274a7273c7459813a",
    "d032937b6b507b794f5e6590d64524fe2d82c6689bec1cec5ba6331d9c932694",
    "25d512182e6ee0c57a9316bdc6410d52f1526d2d782838e422c6f11edc442153",
    "a1614367c4c8317eb09dca6c0c0d7fd0abc8fec0245f4a9136fa126eb1c54ca4",
    "6fc170ae2f7836067285375eb3bbe12dbcc0c6fbdd0c6003be0f16a71da20538",
    "a8f03a1f5988beeb5c44d2dc9b4b1b15222fcad34e611ac2d112188dae2585fe",
    "745b970269f189b9a745af80ff309087576d528637b9fc190429240e08bdb070",
    "bffe2fff17fc79c674ed0cfa013854287fe166678c66946ce47c7c46e6bfb139",
    "73de9f92be06c25e69dfe174eb085c4ebe2e1e970abcebb8ce485797d1e4473c",
    "bab5a3001b197273bf0eff191c5e789ea47a4669d71472cafd6569a944d9344b",
    "bc2269ad87383bc2603551760d26d0ae69733ecbe2ccdd8ef7f540b5a860342a",
    "67c3b5fa687081bfc307123020e97065ee0e7a897637dfdd3549529d968100b6",
    "113596d038c9b265251172dde6d54d7df10de4c4db6682de4d0b21f85f893282",
    "4686322b2da6992c7713224f8c48f3ec156966e1ceea986423c2647e558f3143",
    "667897de3d750c5d23e7eb759e469a46b47af5f3e3c77d23f4d30df4ee49136a",
    "cd26c607f51580d06e2d08f1fa5969b0acb1754491a0ce7160cc72b37fd3c608",
    "6b06b90f5626ec8b45801ce77fdc225a82a8ca345d00b66920ad86dabe2a97ed",
    "d2d3cd3846a9a76e725b11883522b5dd1b69be79c8bb6a0c26f9421cf79805c6",
    "d2d60b792beb568a8293b577f1585f7b4319cefa4858149dee58f065de46d874",
    "39d1ce297f92ab85c7392e5ec903a123aa0419bb3455d73bffa171ba78fcceff",
    "0bc42a8025b79e510a4357e53c57c65f5200205c7bd53f3c46b4e54889caf285",
)
RELEASE = "b6811fd329935f35aeb3ea7221e571f1f678d418"
GUARD = "rust/src/timeseries_fp.rs"
GUARD_SHA = "f16367b67e6e1d6e50c3c956ca679c5bbffed29a05c6138ebc59c4e79e79eb84"


def check_sources():
    """Reproduce the run's 384 file digest and separately check the complete release tree."""
    names = (study.HERE.parent / "bls_screen/sources.txt").read_text().splitlines()
    # The older source list predates one ARM guard. Never rewrite the measured manifest.
    package = sorted([*names, GUARD])
    files = git_sources(REVISION, study.FILES, package)
    require(files[GUARD] == GUARD_SHA, "extra guard")
    recorded = {k: v for k, v in files.items() if k != GUARD}
    require(
        dict(files=len(recorded), combined=digest(canonical(recorded))) == SOURCES,
        "source manifest",
    )
    build = ("Cargo.toml", "Cargo.lock", "build.rs", "pyproject.toml")
    release = git_sources(RELEASE, build, package)
    require(release == git_sources(REVISION, build, package), "release sources")


def periods(band, span, slot, indexes=None):
    """Form indices on the finest grid first. Every fourth index belongs to this call."""
    low, high = (100.0, 250.0) if band == "short" else (10.0, 100.0)
    step = 0.0005 / ((1 / low) * span)
    # For these two bands (b/a - 1) / 0.0005 is exactly integral in binary64.
    end = math.floor((3000 if band == "short" else 18000) * span * 4)
    if indexes is None:
        quarter = np.arange(slot, end + 1, 4, dtype=np.float64)
    else:
        quarter = np.asarray([i * 4 + slot for i in indexes], dtype=np.float64)
        require(np.all((quarter >= 0) & (quarter <= end)), "trial index")
    quarter *= step / 4
    quarter += low
    np.minimum(quarter, high, out=quarter)
    np.reciprocal(quarter, out=quarter)
    return quarter


def recheck(t, flux, band, slot, record, *, grids):
    fit, no_fit = record["fit"], record["no_fit"]
    model = BoxLeastSquares(t, flux)
    span = float(t[-1] - t[0])
    width = 0.0005 * 10 ** (0.1 * np.arange(8 if band == "short" else 13))
    require(fit["widths"] == width.tolist(), "duration grid")
    if grids:
        full = periods(band, span, slot)
        require(len(full) == fit["sizes"][1] and np.all(full[:-1] > full[1:]), "grid order")
        require(digest(full) == fit["sha256"]["period"], "period bytes")
        state = snapshot(model, t, flux, full, width)[0]
        require(digest(canonical(state)) == fit["state"], "model and inputs")
        del full
    ties = fit["ties"]
    p = periods(band, span, slot, [r["index"] for r in ties] + no_fit)
    require(p[: len(ties)].tolist() == [r["days"] for r in ties], "maxima periods")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        y = model.power(p, width, objective="likelihood", method="fast", oversample=10)
        require(
            math.isfinite(fit["peak"]) and np.all(y.power[: len(ties)] == fit["peak"]), "peak power"
        )
        require(np.all(np.isneginf(y.power[len(ties) :])), "invalid trial")
        for pos, row in enumerate(ties):
            mask = model.transit_mask(t, p[pos], y.duration[pos], y.transit_time[pos])
            require(digest(mask) == row["mask"], "maximum membership")
            if pos == 0:
                expected = candidate((y, pos, mask)) | {"index": row["index"]}
                require(canonical(expected) == canonical(fit["candidate"]), "first maximum")
    return len(ties), len(no_fit)


def replay(doc, grids=False):
    t, flux, _ = study.photometry(doc["index"], doc["practice"])
    counter = Counter()
    for band in study.app.BANDS:
        for s in range(4):
            record = doc["records"][f"{band}{s}"]
            tied, missing = recheck(t, flux, band, s, record, grids=grids)
            counter.update(
                calls=1,
                trials=record["fit"]["sizes"][1],
                maxima=tied,
                no_fit=missing,
                delegated=int(missing > 0),
            )
    return counter


def read(index, *, expected=None):
    require(type(index) is int and 0 <= index < 33, "target")
    raw = (study.HERE / f"density{index:02d}.json").read_bytes()
    require(digest(raw) == (HASHES[index] if expected is None else expected), "record digest")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "encoding")
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "hosted run")
    require(doc["features"] == ["avx2", "fma"] and doc["sources"] == SOURCES, "implementation")
    study.verify(doc, index)
    return doc


def coverage(docs):
    require(len(JOBS) == len(set(JOBS)) == study.PARTS, "jobs")
    require(len(docs) == 33 and [r["name"] for r in docs] == list(study.TARGETS), "targets")
    require(sum(d["initial"]["epochs"] for d in docs) == 20_879, "observations")
    for shard in range(study.PARTS):
        subset = docs[shard :: study.PARTS]
        require(len(subset) == 3 and all(d["shard"] == shard for d in subset), "partition")
        for k in ("host", "stack", "build", "wheel"):
            require(all(d[k] == subset[0][k] for d in subset), f"different {k}")
    for q, slots in study.app.SLOTS.items():
        totals = tuple(
            sum(d["records"][f"{band}{s}"]["fit"]["sizes"][1] for d in docs for s in slots)
            for band in study.app.BANDS
        )
        require(totals == study.TOTALS[q], "period counts")


def all_records(*, git=False, refit=False, grids=False):
    require(len(HASHES) == len(set(HASHES)) == 33, "complete measurement")
    if git:
        check_sources()
    docs = [read(i) for i in range(33)]
    coverage(docs)
    if refit or grids:
        print(dict(sum((replay(d, grids=grids) for d in docs), Counter())))
    return docs


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--git", action="store_true", help="verify all 384 files at the measured commit")
    p.add_argument(
        "--refit", action="store_true", help="repeat every tied maximum and undefined fit"
    )
    p.add_argument(
        "--grids", action="store_true", help="also reconstruct and hash every trial period"
    )
    results = all_records(**vars(p.parse_args()))
    print(len(results), "stars and", sum(len(d["visits"]) for d in results), "visits verified")
