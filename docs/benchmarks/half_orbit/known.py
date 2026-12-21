"""Apply the frozen ZTF labels, post-search cuts and later epochs to both width rules."""

from collections import Counter

from docs.benchmarks.bls_objective import analysis as base
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical
from docs.benchmarks.half_orbit import study as s
from docs.benchmarks.score_forecast import analysis as forecast

KEYS = forecast.KEYS
PRIMARY = "weighted_likelihood"


def judged(name, row, original):
    """The label only enters after choosing each winner and recording all tied masks."""
    bands = {}
    for key in s.BANDS:
        band = row.bands[key]
        require(band.get("ties"), "at least one finite solution in each known band")
        ties = [
            dict(index=v["candidate"]["index"], days=v["values"]["period"], mask=v["mask"])
            for v in band["ties"]
        ]
        solution = band["solution"]
        first = solution["candidate"]
        bands[key] = dict(
            candidate=first,
            ties=ties,
            peak=first["power"],
            df=band["df"],
            sha256=dict(mask=solution["mask"]),
            sizes=original["bands"][key]["sizes"],
        )
        require(first["duration"] <= first["days"] / 2, "constrained winner")
    decision = s.snr.decision(bands, original["inputs"])
    require(name == original["inputs"]["name"], "published source")
    return dict(bands=bands, decision=decision)


def catalog(refs, chosen=None):
    stars = []
    for i, table in enumerate(base.published.catalog()):
        name = table["name"]
        base_case = refs[i, "known", "likelihood"]
        meta = base_case["inputs"]
        require(name == meta["name"] and i == meta["index"], "catalog order")
        fits = {}
        for k in KEYS:
            index = i, "known", k
            old = refs[index]
            require(canonical(old["inputs"]) == canonical(meta), "identical epochs and cuts")
            doc = old if chosen is None else judged(name, chosen[index], old)
            fits[k] = base.known_result(doc, table["table"])
            if chosen is not None:
                previous = base.known_result(old, table["table"])
                require(fits[k]["candidate"]["power"] <= previous["candidate"]["power"], "monotone")
                if previous["duration"] <= previous["days"] / 2:
                    for field in ("selected", "candidate", "mask", "direct", "steps", "post"):
                        require(
                            canonical(fits[k][field]) == canonical(previous[field]),
                            "retained first peak",
                        )
        ref = fits["likelihood"]["ref"]
        period = fits["likelihood"]["labels"][ref]["period"]
        cuts = meta["info"]["pre"]
        star = dict(
            index=i,
            name=name,
            table=table["table"],
            n=cuts["epochs"],
            ref=ref,
            period=period,
            primary=table["table"] == "1" and 0.004 <= period <= 0.1,
            periods=sum(b["sizes"][1] for b in base_case["bands"].values()),
            pre=cuts["accepted"],
            **fits,
        )
        stars.append(star)
    require(len(stars) == 33 and sum(s["primary"] for s in stars) == 15, "study subsets")
    require(sum(s["n"] for s in stars) == 20879, "input records")
    return stars


def outcomes(star, key, prediction):
    fit = star[key]
    ref = fit["labels"][star["ref"]]
    phase = prediction["phase"]
    harmonic = ref["harmonic"] in (2, 4)
    eligible = fit["post"]
    return dict(
        direct=fit["direct"],
        accepted_direct=fit["direct"] and eligible,
        after_screen=fit["direct"] and eligible and star["pre"],
        any_equal=fit["closest_steps"] <= 1,
        harmonic=harmonic,
        accepted_harmonic=harmonic and eligible,
        tied=fit["maxima"] > 1,
        accepted=eligible,
        duration=fit["duration"] > fit["days"] / 2,
        veto="veto" in fit["rejected"],
        membership="membership" in fit["rejected"],
        testable=prediction["limit"]["possible"],
        supported=phase["supported"],
        supported_accepted=phase["supported"] and eligible,
    )


def paired(old, new, draws=None):
    result = base.transitions(old, new, draws)
    result["before"] = result.pop("likelihood")
    result["during"] = result.pop("snr")
    return result


def compare(initial, restricted, original_forecasts, limited_forecasts):
    rows = []
    for old, new, f, g in zip(
        initial, restricted, original_forecasts, limited_forecasts, strict=True
    ):
        for key in ("index", "name", "primary", "period", "n", "pre"):
            require(old[key] == new[key] == f[key] == g[key], "same source")
        for key in ("origin", "update", "final", "time", "magnitude"):
            require(f[key] == g[key], "same later data")
        for key in KEYS:
            a, b = old[key], new[key]
            prev, after = (p["fits"][key] for p in (f, g))
            switched = a["days"] != b["days"]
            changed = any(a[k] != b[k] for k in ("days", "duration", "center"))
            if not changed:
                require(canonical(prev["phase"]) == canonical(after["phase"]), "identical forecast")
            rows.append(
                dict(
                    **{
                        k: old[k]
                        for k in ("index", "name", "table", "n", "pre", "ref", "period", "primary")
                    },
                    setting=key,
                    window_changed=changed,
                    period_changed=switched,
                    mask_changed=a["mask"] != b["mask"],
                    before=outcomes(old, key, prev),
                    during=outcomes(new, key, after),
                )
            )
    return rows


def metrics(rows):
    result = {}
    for k in KEYS:
        targets = [r for r in rows if r["setting"] == k]
        groups = {"all": targets, "primary": [r for r in targets if r["primary"]]}
        for table in dict.fromkeys(r["table"] for r in targets):
            groups["table" + table] = [r for r in targets if r["table"] == table]
        result[k] = {}
        for tag, cohort in groups.items():
            differences = {
                name: paired(
                    [r["before"][name] for r in cohort], [r["during"][name] for r in cohort]
                )
                for name in cohort[0]["before"]
            }
            counts = Counter(
                k
                for r in cohort
                for k in ("window_changed", "period_changed", "mask_changed")
                if r[k]
            )
            result[k][tag] = dict(changes=dict(counts), **differences)
    return result


def later(stars, *, prior=False):
    groups = forecast.sample.observations()
    result = forecast.evaluate(stars, groups)
    if prior:
        require(
            forecast.predictions(result) == (forecast.HERE / "full.csv").read_bytes(),
            "original forecasts, cuts, memberships and exact phase tests",
        )
    return result
