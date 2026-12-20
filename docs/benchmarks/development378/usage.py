"""Names and signatures selected by the public-source survey, independent of any timing."""

import json
from collections import Counter
from pathlib import Path

from checks.public_api.survey import ranking
from docs.benchmarks.development368.collect import pins, require
from docs.benchmarks.development368.survey import notebooks, summary

HERE = Path(__file__).resolve().parent


def usage():
    public = summary()
    names = [k for k, v in public.items() if v["notebooks"] >= 25 or v["libraries"] >= 7]
    rows = {r["blob"]: r for r in notebooks() if r["calls"]}
    counts = {r["target"]: r["sites"] for r in ranking()}
    record = json.loads((HERE / "forms.json").read_bytes())
    forms = record["methods"]
    sources = record["sources"]
    require(len(names) == 11 and set(names) == set(forms), "method selection")
    require(len(counts) == 260 and sum(counts.values()) == 2848, "package survey")
    require(len(rows) == 214, "direct call notebooks")
    aggregate = {k: Counter() for k in names}
    selected = set(names)
    revisions = pins()
    for blob, doc in rows.items():
        wanted = {k: n for k, n in doc["calls"].items() if k in selected}
        hits = sources.get(blob, {})
        require(
            {k: sum(counter.values()) for k, counter in hits.items()} == wanted,
            "sites per notebook",
        )
        for k, counter in hits.items():
            aggregate[k].update(counter)
    require(set(sources) <= set(rows), "known notebooks")
    methods = {}
    for k in names:
        v = public[k]
        stats = forms[k]
        choices = aggregate[k]
        require(choices == stats["forms"] and sum(choices.values()) == v["sites"], "total sites")
        require(sum(stats["arg0"].values()) == v["sites"], "first argument")
        mode, hits = choices.most_common(1)[0]
        require(sum(n == hits for n in choices.values()) == 1, "unique most common form")
        for key, info in stats["examples"].items():
            blob = info["blob"]
            require(sources[blob][k][key] > 0, "linked example")
            require(all(rows[blob][m] == info[m] for m in ("repo", "path")), "source path")
        info = stats["examples"][mode]
        methods[k] = dict(
            notebooks=v["notebooks"],
            sites=v["sites"],
            libraries=v["libraries"],
            library_sites=counts.get(k, 0),
            form=mode,
            hits=hits,
            example=info,
            revision=revisions[info["repo"]][0],
        )
    full = sum(set(x["calls"]) <= selected for x in rows.values())
    matching = {
        b: sum(shape.get(methods[k]["form"], 0) for k, shape in obs.items())
        for b, obs in sources.items()
    }
    require(sum(matching.values()) == sum(m["hits"] for m in methods.values()), "form cross-check")
    return dict(
        names=len(names),
        any_name=len(sources),
        all_names=full,
        name_sites=sum(v["sites"] for v in methods.values()),
        any_form=sum(x > 0 for x in matching.values()),
        all_forms=sum(matching.get(b) == sum(doc["calls"].values()) for b, doc in rows.items()),
        form_sites=sum(matching.values()),
        library_sites=sum(v["library_sites"] for v in methods.values()),
        methods=methods,
    )


if __name__ == "__main__":
    print(json.dumps(usage(), indent=2))
