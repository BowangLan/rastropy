"""Measure two Astropy controls and two Rust builds on one CPU."""

import json
import sys
from argparse import Namespace
from pathlib import Path

from benchmarks import transit_survey as survey
from docs.benchmarks.development272.report import K, read, signature
from docs.benchmarks.development275.schedule import ROOT, SEED, host, orders, require, sha

HERE = Path(__file__).resolve().parent
ENGINES = ("previous", "current")
CONTROLS = ("stock", "control")
ARMS = CONTROLS + ENGINES


def inputs():
    paths = [
        HERE / "run.py",
        HERE / "replay.sh",
        HERE.parent / "development272/report.py",
        HERE.parent / "development272/kepler_inputs.py",
        Path(survey.__file__),
        ROOT / "benchmarks/ztf.py",
        ROOT / "uv.lock",
        ROOT / "Cargo.lock",
        K / "data.json",
        K / "uv.lock",
        *K.glob("*.py"),
        *K.glob("*.ipynb"),
    ]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def identity(out):
    native = {}
    wheels = {}
    for arm in ENGINES:
        (binary,) = (out / arm / "rastropy").glob("_native*.so")
        (wheel,) = (out / f"wheel-{arm}").glob("*.whl")
        native[arm] = sha(binary)
        wheels[arm] = sha(wheel)
    require(len(set(native.values())) == 2, "expected two different native modules")
    return dict(
        host=host(),
        sources=inputs(),
        kernels=dict(
            previous=sha(out / "old-src/rust/src/bls.rs"),
            current=sha(ROOT / "rust/src/bls.rs"),
        ),
        native=native,
        wheels=wheels,
    )


def checkpoint(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n")
    tmp.replace(path)


def photometry(out, catalog, record, path):
    folder = out / "survey"
    survey.run(
        Namespace(
            output=folder,
            catalog=catalog,
            previous=out / "previous",
            current=out / "current",
            tiers=list(survey.TIERS),
        )
    )
    record["plan"] = read(folder / "plan.json")
    require(record["plan"]["native"] == record["native"], "unexpected ZTF builds")
    record["series"] = {
        tier: [json.loads(line) for line in (folder / f"{tier}.jsonl").read_bytes().splitlines()]
        for tier in survey.TIERS
    }
    checkpoint(path, record)


def capture(folder, arm, out, native):
    from measure import sample

    role = folder / arm
    obs = role / "observations"
    row = sample(role, out / arm if arm in ENGINES else None)
    state = read(obs / "result.json")
    require(state["offline_policy"] == read(K / "data.json"), "product hashes")
    require(row["elapsed_ns"] == read(role / "terminal.json")["elapsed_ns"], "outer clock")
    row["observation"] = signature(obs)
    row["frontend"] = {
        key: state["frontend"][key]
        for key in ("IPython", "matplotlib", "lightkurve", "numpy", "astropy")
    }
    if arm in ENGINES:
        row.update(
            native=state["native"]["sha256"],
            transit=state["candidate_dispatch"],
            workers=state["last_transit_workers"],
            clip=state["clipping"],
            index=state["indices"]["counts"]["accepted"],
            means=state["binning"]["reduction_counts_delta"]["default_mean_accepted"],
        )
        require(row["native"] == native[arm], "unexpected Kepler build")
    print(folder.name, arm, row["elapsed_ns"] / 1e9, flush=True)
    return row


def compare_pair(folder, samples, left, right):
    from check_saved import compare

    result = compare(
        [folder / left, folder / right],
        [samples[name]["terminal_sha256"] for name in (left, right)],
        portable=True,
    )
    require(result["selected_observations_match"], result["different_observations"])
    require(result["inline_pngs_reference"] == 9, "missing plots")
    return {k: v for k, v in result.items() if k not in ("cells", "notebook", "candidate_dispatch")}


def notebook(out, record, path):
    sys.path.insert(0, str(K))
    record.update(seed=SEED, rounds=[])
    for i, order in enumerate([list(ARMS), *orders(ARMS, 2)]):
        folder = out / "notebook" / f"round-{i:02}"
        folder.mkdir(parents=True)
        samples = {arm: capture(folder, arm, out, record["native"]) for arm in order}
        checks = {
            f"{left}-{right}": compare_pair(folder, samples, left, right)
            for left in CONTROLS
            for right in ENGINES
        }
        require(len({row["observation"] for row in samples.values()}) == 1, "observation")
        record["rounds"].append(dict(index=i, order=order, samples=samples, checks=checks))
        checkpoint(path, record)


def main():
    require(__debug__, "assertions required")
    _, dest, kind, *args = sys.argv
    out = Path(dest).resolve()
    record = identity(out)
    path = out / "records" / f"{kind}.json"
    path.parent.mkdir(exist_ok=True)
    require(not path.exists(), "use a new output directory")
    if kind == "ztf":
        (catalog,) = args
        photometry(out, Path(catalog), record, path)
    elif kind == "kepler" and not args:
        notebook(out, record, path)
    else:
        raise ValueError("expected ztf FILE or kepler")
    require(identity(out).items() <= record.items(), "identity changed during run")
    record["complete"] = True
    checkpoint(path, record)


if __name__ == "__main__":
    main()
