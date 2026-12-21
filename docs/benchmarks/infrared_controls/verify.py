"""Recover timing pairs, exact visits and both fits. Optional independent stock refit."""

import argparse
import json
import lzma
import subprocess
import warnings
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_controls import sample, science, study
from docs.benchmarks.infrared_survey import audit, check, convert
from docs.benchmarks.record_checks import paired
from examples import infrared_search as app

HERE = study.HERE
EVIDENCE = HERE / "evidence"
REVISION = "71bc20f5511670c816979fb0bb44d2d787b7dec7"
JOURNAL = "e39bcfdbf9dd34e9ad39c5d52118920364e4c7e6256b60e8164728a4bfc41ea0"
RUN = 50749358277


def sources(files, revision):
    require(len(revision) == 40 and all(c in "0123456789abcdef" for c in revision), "revision")
    expected = tuple(study.FILES) + tuple(
        f"docs/benchmarks/infrared_controls/{k}" for k in study.DATA
    )
    require(set(files) == set(expected), "source inventory")
    for name in expected:
        data = subprocess.check_output(["git", "show", revision + ":" + name], cwd=ROOT)
        require(digest(data) == files[name], name)


def stamp(value):
    result = datetime.fromisoformat(value)
    require(result.utcoffset() == timedelta(), "timestamp timezone")
    return result


def journal(raw, *, practice=False):
    """Check identity, sequence, round boundaries and the seal before resampling."""
    lines = raw.splitlines(keepends=True)
    order = study.schedule(practice)
    require(len(lines) == 2 + 2 * len(order), "journal size")
    records = [json.loads(line) for line in lines]
    require(
        all(canonical(r) + b"\n" == line for r, line in zip(records, lines, strict=True)),
        "encoding",
    )
    head, *visits, seal = records
    require(head["practice"] is practice and head["schedule"] == [list(x) for x in order], "plan")
    study.check_header(head)
    require(seal["prefix"] == digest(b"".join(lines[:-1])) and seal["visits"] == len(order), "seal")
    seen, checks, rounds, stable = set(), {}, [], []
    last = stamp(head["started"])
    for i, (round_id, arm) in enumerate(order):
        launch, done = visits[2 * i : 2 * i + 2]
        require(launch["index"] == done["index"] == i, "visit number")
        require(launch["arm"] == arm and launch["round"] == round_id, "visit order")
        start, finish = map(stamp, (launch["start"], done["finish"]))
        require(last <= start < finish, "overlapping jobs")
        last = finish
        row = done["item"]
        study.validate(head, checks, round_id, arm, row, seen)
        if round_id < 0:
            continue
        t = row["timings"]
        require(t["wall"] <= (finish - start).total_seconds() * 1e9 + 1e3, "elapsed time")
        stable.append(
            dict(
                index=i,
                round=round_id,
                arm=arm,
                start=launch["start"],
                finished=done["finish"],
                pid=row["pid"],
                kib=row["kib"],
                rust=row["rust"],
                output=row["digest"],
                **t,
            )
        )
        if round_id:
            if len(rounds) < round_id:
                rounds.append({})
            rounds[-1][arm] = {**t, "kib": row["kib"]}
    require(last <= stamp(seal["completed"]), "end time")
    require(
        len(rounds) == (0 if practice else 8) and all(set(r) == set(study.ARMS) for r in rounds),
        "paired rounds",
    )
    return head, checks, stable, rounds


def costs(rounds):
    require(len(rounds) == 8, "eight scored rounds")
    values = {
        prefix + clock: paired(rounds, 3802026, study.ARMS, prefix + clock)
        for prefix in ("", "fit_")
        for clock in study.CLOCKS
    }
    values["mib"] = {
        arm: float(np.median([r[arm]["kib"] for r in rounds])) / 1024 for arm in study.ARMS
    }
    return values


def reproduced(v, locked, outcome, file, refit):
    edges = [
        None if pair is None else tuple(np.array(e, dtype=np.float64) for e in pair)
        for pair in locked["edges"]
    ]
    require(len(edges) == len(v.parents), "edge pairs")
    saved = check.arrays(*v)
    if refit:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            again = app.fit(v)
        for old, new in zip(edges, again, strict=True):
            if old is None:
                require(new is None, "unavailable fit")
            else:
                require(check.arrays(*old) == check.arrays(*new), "independent refit")
    choices, bases = app.detect(v, edges)
    validation = check.partitions(v, edges, bases, choices)
    audit.check_predictions(v, edges, choices, bases)
    require(check.arrays(*v) == saved, "replay mutation")
    validation["file"] = check.check_file(file, choices)
    require(canonical(validation) == canonical(outcome), "edge, decision or prediction mismatch")
    require(canonical(choices) == canonical(locked["choices"]), "predictions")
    return choices


def replay(folder, head, checks, *, refit=False):
    """Recompute all baselines, peak selection and injected flux from archived visits."""
    raw = (folder / "inputs.json").read_bytes()
    require(digest(raw) == head["input"], "input file")
    original = json.loads(raw)
    archive = (folder / "stock" / "replay.json.xz").read_bytes()
    require(digest(archive) == checks["archive"], "replay archive")
    trace = lzma.decompress(archive)
    require(digest(trace) == checks["replay"], "replay content")
    state = json.loads(trace)
    require(canonical(state) == trace, "data encoding")
    v = app.Visits(*(np.array(x) for x in state["visits"]))
    n = head["pairs"]
    require(check.arrays(*v) == original["visits"] == head["samples"], "visit bytes")
    require(v.parents.tolist() == original["parents"] and len(v.parents) == 2 * n, "parent list")
    require(np.diff(v.offsets).tolist() == original["lengths"], "visit counts")
    require(sum(state["clean"]) == original["sizes"][4], "clean count")
    require(original["fits"] == head["fits"], "fits")

    def review(v, key):
        return reproduced(
            v, state[key], checks["results"][key], folder / "stock" / (key + ".csv"), refit
        )

    choices = review(v, "original")
    field = science.fields(v)
    injected = {}
    for level in science.LEVELS:
        key = "add" + str(level)
        altered, starts = science.inject(field, level)
        require(starts == state[key]["starts"], "injection indices")
        injected[level] = review(altered, key)
    labels = {int(r["ParentSamp"]): r for r in convert.labels(sample.LITERATURE)}
    rows = science.rows(v, state["clean"], choices, injected, labels)
    return state, rows, original


def preparation(state, inputs):
    """Reconstruct membership from the raw input columns, allowing for host math libraries."""
    ids, rows = sample.source()
    visits = app.Visits(*(np.array(x) for x in state["visits"]))
    require(check.arrays(ids, rows) == inputs["exposures"], "normalized exposures")
    local, masks = app.prepare(ids, rows)
    require(check.arrays(*masks) == inputs["selection"], "local membership")
    for k in ("parents", "offsets", "times", "counts"):
        require(check.arrays(getattr(local, k)) == check.arrays(getattr(visits, k)), k)
    clean = np.bincount(np.searchsorted(ids, rows["parent"][masks.clean]), minlength=len(ids))
    require(clean.tolist() == state["clean"], "per-object clean exposures")
    errors = audit.check_visits(rows, visits, masks)
    return dict(
        **errors,
        changed_flux=int(np.count_nonzero(local.flux != visits.flux)),
        changed_error=int(np.count_nonzero(local.errors != visits.errors)),
    )


def verify(
    folder=EVIDENCE,
    *,
    git=False,
    refit=False,
    prepare=False,
    practice=False,
    revision=REVISION,
    expected=JOURNAL,
):
    if not practice:
        require(len(expected) == 64 and len(revision) == 40, "supply journal SHA256 and revision")
    raw = (folder / "journal.jsonl").read_bytes()
    if not practice:
        require(digest(raw) == expected, "journal SHA256")
    head, checks, visits, rounds = journal(raw, practice=practice)
    if not practice:
        require(head["host"]["revision"] == revision, "source revision")
        if git:
            sources(head["sources"], revision)
        require(head["sources"] == study.inputs(), "changed source")
    state, rows, inputs = replay(folder, head, checks, refit=refit)
    if not practice:
        pairs = sample.selection()
        require([p["parent"] for p in pairs] == [r["parent"] for r in rows], "matched identities")
    return dict(
        head=head,
        checks=checks,
        inputs=inputs,
        state=state,
        rows=rows,
        stats=science.summarize(rows),
        visits=visits,
        costs=costs(rounds) if rounds else {},
        preparation=preparation(state, inputs) if prepare else None,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true")
    cli.add_argument("--refit", action="store_true")
    cli.add_argument("--prepare", action="store_true")
    cli.add_argument("--folder", type=Path, default=EVIDENCE)
    cli.add_argument("--revision", default=REVISION, help="source revision for a separate run")
    cli.add_argument("--expected", default=JOURNAL, help="SHA256 of that run's journal")
    args = cli.parse_args()
    result = verify(**vars(args))
    print(json.dumps({k: result[k] for k in ("checks", "stats", "costs", "preparation")}, indent=2))
