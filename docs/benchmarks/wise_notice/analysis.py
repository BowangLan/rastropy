"""Follow the same unmodified histories up to each potential first affected visit."""

import csv
import io

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.wise_history import analysis as baseline
from docs.benchmarks.wise_history import tables
from docs.benchmarks.wise_notice import review
from examples import wise_alerts as app

PLAN = "f24e8a6245a725def4069c18a5638cd41340db38499044477746d8af711ac5d3"
PRIOR = review.HERE.parent / "wise_history"
N = baseline.N
P = review.POLICIES
SAMPLES = ("host", "field")
RULES = baseline.RULES
MEMBERS = [1, 2, 3, 0]


def reference(v, answers):
    original = baseline.evaluate(v, *answers)
    dates = baseline.dates(v)
    seen = baseline.observed(v, original.flags, [float(r["ref_mjd"]) for r in dates])
    sources = list(tables.observations(dates, seen))
    visits = list(tables.visits(v, dates, original))
    require(tables.tabulate(sources) == (PRIOR / "sources.csv").read_bytes(), "original host dates")
    require(
        tables.tabulate(visits) == (PRIOR / "first_visits.csv").read_bytes(),
        "all unmodified and simulated flags",
    )
    return original, sources, visits


def policy_flags(v, answers):
    """One decision for each qualifying (source, visit, baseline, policy)."""
    entries = [review.validate(v, u) for _, u in answers]
    require(len(entries) == 2, "two baselines")
    return np.stack(entries, axis=1)


def groups(v, reports, sources):
    """Use the catalog dates only when evaluating the saved report choices."""
    emitted = np.zeros((len(sources), 2, 4), dtype=np.int64)
    near = np.zeros_like(emitted)
    for i, (r, a, b) in enumerate(zip(sources, v.offsets[:-1], v.offsets[1:], strict=True)):
        times = v.times[a:b]
        date = float(r["ref_mjd"])
        mask = np.abs(times - date) <= 90
        emitted[i] = reports[a:b].sum(axis=0)
        near[i] = reports[a:b][mask].sum(axis=0)
        for rule, name in enumerate(RULES):
            require(
                emitted[i, rule, 0] == r[name + "_alerts"]
                and near[i, rule, 1] == r[name + "_first"]
                and bool(near[i, rule, 0]) == bool(r[name + "_any"]),
                "all alerts and date matches",
            )
            for k in range(len(P)):
                first = times[reports[a:b, rule, k]]
                require((first[0] if len(first) else "") == r[name + "_mjd"], "same first report")
    return emitted, near


def alternative(v, first, j, increase, sent):
    """Independent report rule at j. Only an earlier report in this episode can veto a rise."""
    earlier = np.flatnonzero(sent[first:j, 3])
    start = not sent[j - 1, 0]
    rise = start or review.rises(v, first + earlier[-1], increase)
    return True, not len(earlier), start, rise


def branches(v, prior, flags):
    """A simulated visit changes only the state of its private branch."""
    field = search.fields(v)
    begin = int(v.offsets[N])
    delta = search.amounts(field)
    notified = np.zeros((*prior.new.shape, len(P)), dtype=bool)
    for i, (a, b) in enumerate(zip(v.offsets[N:-1], v.offsets[N + 1 :], strict=True)):
        for rule in range(2):
            state = app.State()
            sent = flags[:, rule]
            for j in range(a + 2, b):
                current = app.reading(v, j)
                for k, (dy, dz) in enumerate(delta[i]):
                    if prior.new[j - begin, k, rule]:
                        require(not prior.flags[j, rule], "already flagged")
                        changed = current._replace(
                            w1=float(current.w1 + dy), w2=float(current.w2 + dz)
                        )
                        _, policy = app.decide(state, True, changed)
                        require(
                            policy == alternative(v, a, j, changed, sent),
                            "independent decision from prior reports",
                        )
                        notified[j - begin, k, rule] = policy
                state, decision = app.decide(state, prior.flags[j, rule], current)
                require(np.array_equal(sent[j], decision), "untouched original state")
    require(np.array_equal(prior.new, notified[..., 0]), "all new flags")
    chain = notified[..., MEMBERS]
    require(not np.any(chain[..., :-1] & ~chain[..., 1:]), "nested injection outcomes")
    return notified


def injected(v, original, visits, notified):
    """Sum exact calendar intervals, verifying the original totals before comparisons."""
    owners = np.repeat(np.arange(N), np.diff(search.fields(v).offsets))
    require(len(owners) == len(visits) == len(notified), "first visit order")
    data = (PRIOR / "settings.csv").read_text()
    lookup = {(int(r["days"]), r["level"]): r for r in csv.DictReader(io.StringIO(data))}
    require(len(lookup) == 49, "all pulse settings")
    for d, days in enumerate(search.DAYS):
        span = search.windows.span(days)
        require(0 < span * N < 2**63, "calendar precision")
        eligible = span - original.missed[:, d] - original.short[:, d]
        lengths = np.asarray([r["ticks_" + str(days)] for r in visits], dtype=np.int64)
        for k, level in enumerate(search.LEVELS):
            row = lookup[days, level]
            total = np.zeros((N, len(RULES), len(P)), dtype=np.int64)
            np.add.at(total, owners, lengths[:, None, None] * notified[:, k])
            require(int(row["ticks"]) == span * N, "all starts")
            require(int(row["eligible_ticks"]) == eligible.sum(), "enough history")
            require(np.all(total <= eligible[:, None, None]), "no excess credit")
            for r, name in enumerate(RULES):
                require(int(row[name + "_ticks"]) == total[:, r, 0].sum(), "all original matches")
            yield days, level, span, eligible, total


def difference(delta, weights):
    """The distribution of the paired total over the 582 sampled rows."""
    require(delta.dtype == np.int64 and delta.shape == (N,), "integer count")
    low, high = np.percentile(weights @ delta, (2.5, 97.5), method="linear")
    return [int(delta.sum()), float(low), float(high)]


def counts(emitted, near, weights):
    result = {}
    for i, sample in enumerate(SAMPLES):
        out = result[sample] = {}
        subset = slice(i * N, (i + 1) * N)
        for k, name in enumerate(RULES):
            methods = out[name] = {}
            sent = emitted[subset, k]
            matched = near[subset, k]
            yes = (matched > 0).astype(np.int64)
            for p, label in enumerate(P):
                n = int(sent[:, p].sum())
                n_sources = int(np.count_nonzero(sent[:, p]))
                methods[label] = dict(
                    reports=n,
                    sources=n_sources,
                    repeats=n - n_sources,
                    near=int(matched[:, p].sum()),
                    matched=int(yes[:, p].sum()),
                    saved=difference(sent[:, 0] - sent[:, p], weights),
                    lost=difference(yes[:, 0] - yes[:, p], weights),
                    restored=int((yes[:, p] - yes[:, 2]).sum()) if label == "rise" else None,
                )
    return result


def pulse(days, level, span, eligible, total, weights):
    """Report the absolute and relative-to-every counts at each duration and amplitude."""
    primary = days == 90 and level == "flux50"
    result = {}
    all_starts = span * N
    with_history = int(eligible.sum())
    require(with_history > 0, "observable starts")
    for k, name in enumerate(RULES):
        methods = result[name] = {}
        for p, label in enumerate(P):
            per_source = total[:, k, p]
            losses = total[:, k, 0] - per_source
            ticks = int(per_source.sum())
            methods[label] = dict(
                ticks=ticks,
                all=ticks / all_starts * 100,
                observed=ticks / with_history * 100,
                loss=baseline.interval(losses, span, weights) if primary else None,
                observed_loss=baseline.interval(losses, eligible, weights) if primary else None,
            )
    return dict(days=days, level=level, starts=all_starts, eligible=with_history, **result)


def evaluate(v, answers):
    require(sha(review.HERE / "METHOD.md") == PLAN, "review plan")
    flags = policy_flags(v, answers)
    original, sources, visits = reference(v, answers)
    require(np.array_equal(original.flags, flags[..., 0]), "all decisions")
    emitted, near = groups(v, flags, sources)
    changed = branches(v, original, flags)
    weights = baseline.replicates()
    result = counts(emitted, near, weights)
    settings = [pulse(*data, weights) for data in injected(v, original, visits, changed)]
    return result, settings, sources, flags, emitted, near, changed
