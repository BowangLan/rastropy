"""Untimed replay from measured flux conversions and independent Astropy edge pairs."""

import argparse
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import audit, search
from docs.benchmarks.infrared_alerts import verify as previous
from docs.benchmarks.infrared_survey import archive, check, convert, photometry
from docs.benchmarks.infrared_survey.audit import check_predictions
from docs.benchmarks.wise_batch import study, verify, worker
from docs.benchmarks.wise_platform import reconstruct
from examples import infrared_search as app
from examples import wise_batch


def rust_edges(visits):
    import rastropy
    from rastropy.stats import bayesian_blocks

    with rastropy.capture_dispatch(details=True) as calls:
        edges = app.fit(visits, bayesian_blocks)
    count = sum(2 for a in edges if a is not None)
    require(calls == {("stats.bayesian_blocks", "rust", "measures"): count}, "Rust routes")
    return edges


def changed(reference, raw):
    left, right = map(verify.candidates, (reference, raw))
    delta = {"review": [], "run": []}
    for a, b in zip(left, right, strict=True):
        require(a[:-1] == b[:-1], "alert category, priority or date changed")
        x, y = float(a[-1]), float(b[-1])
        if a[-1] != b[-1]:
            require(x != 0, "relative change at zero")
            delta[a[3]].append(abs((x - y) / x))
    return {k: dict(changed=len(v), maximum=max(v, default=0)) for k, v in delta.items()}


def hosts(folder, record, native=False):
    """Use all known WISE photometry tables even when this CPU has different rounding."""
    reference = record["result"]
    expected = (verify.EVIDENCE / "hosts/hosts.csv").read_bytes()
    require(digest(expected) == reference["csv"], "published CSV")
    path = folder / "hosts.fits"
    require(convert.build(path, *convert.source(archive.HERE)) == study.FITS, "same FITS")
    ids, rows = app.read(path)
    v, selection = app.prepare(ids, rows)
    require(check.arrays(ids, rows) == reference["exposures"], "FITS arrays")
    require(check.arrays(*selection) == reference["selection"], "selection")
    reports = []
    for key, cohort in reconstruct.programs().items():
        obs = photometry.reconstruct(v, selection, rows, cohort["report"]["table"])
        start = check.arrays(*obs)
        fitted = app.fit(obs)
        same = start == reference["samples"]
        previous_answer = None
        for version, edges in enumerate([fitted, rust_edges(obs)] if native else [fitted]):
            for batch in (False, True):
                choices, states, alerts = worker.select(obs, edges, batch)
                result = SimpleNamespace(
                    sample=obs,
                    edges=edges,
                    choices=choices,
                    states=states,
                    alerts=alerts,
                    ids=ids,
                    rows=rows,
                    selection=selection,
                )
                output = folder / f"{key}-{version}-{int(batch)}.csv"
                wise_batch.save(output, choices, alerts)
                outcome = worker.fingerprint("hosts", path, result, output, True)
                require(outcome["edges"] == reference["edges"], "block boundaries")
                require(check.arrays(*obs) == start, "visit mutation")
                if previous_answer is None:
                    previous_answer = outcome
                    check_predictions(obs, edges, choices, states)
                require(
                    canonical(outcome) == canonical(previous_answer), "different review or solver"
                )
                if same:
                    require(
                        outcome == reference and expected == output.read_bytes(),
                        "published host result",
                    )
        reports.append(
            dict(
                hosts=cohort["hosts"],
                table=key,
                samples=start,
                csv=outcome["csv"],
                matched=same,
                changes=changed(expected, output.read_bytes()),
            )
        )
    require(len(reports) == 3 and sum(x["matched"] for x in reports) == 1, "three flux conversions")
    require(study.sha(path) == study.FITS, "file mutation")
    return reports


def injections(record, refit=False, native=False):
    """Recompute the original decisions, then reuse those edges in the batch example."""
    p = previous.read(refit=refit)
    orig, r = p["paired"], p["result"]
    reference = record["result"]
    require(study.calendar.identity(orig) == record["head"]["input"], "original pairs")
    for edges in [r.edges, rust_edges(r.sample)] if native else [r.edges]:
        choices, states, alerts = worker.select(r.sample, edges, True)
        kinds, ticks = search.score(len(search.fields(orig).parents), r.calendar, choices, alerts)
        updated = search.Result(r.calendar, r.sample, edges, choices, states, alerts, kinds, ticks)
        require(
            worker.fingerprint("injections", orig, updated, None, True) == reference,
            "injected outcomes",
        )
        require(audit.archive(updated)[1] == p["reference"]["raw"], "individual fits and credits")
    require(study.calendar.identity(orig) == record["head"]["input"], "paired input mutated")
    return reference["fits"]


def replay(*, git=False, refit=False, native=False):
    with tempfile.TemporaryDirectory() as tmp:
        samples = hosts(Path(tmp), verify.read("hosts", git=git), native)
    count = injections(verify.read("injections", git=git), refit, native)
    return dict(hosts=samples, fits=count)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--refit", action="store_true", help="Repeat all injection fits with Astropy")
    cli.add_argument("--native", action="store_true", help="Repeat all fits in Rust")
    cli.add_argument("--check", action="store_true")
    options = vars(cli.parse_args())
    compare = options.pop("check")
    raw = (json.dumps(replay(**options), indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    dest = study.HERE / "replayed.json"
    if compare or dest.exists():
        require(dest.read_bytes() == raw, "replay")
    else:
        with dest.open("xb") as f:
            f.write(raw)
    print(digest(raw), dest.name)
