"""No timing result is attributable to wide SIMD without the trial and an exact match."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from docs.benchmarks.bls_wide import study, verify
from docs.benchmarks.development275.schedule import ENV, ROOT, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest


def build():
    return dict(
        crate_version="0.13.0",
        opt_level="3",
        profile="release",
        debug_assertions=False,
        fast_math=False,
        kernel_threads=1,
        jackknife_variance_lanes=8,
        jackknife_variance_min_rows=512,
        lens_ensemble_default_workers=1,
        lens_ensemble_max_workers=8,
        target="x86_64-unknown-linux-gnu",
        threading="serial kernels, with per-call parallelism for geometry, BLS and lens ensembles",
    )


def jsonl(rows):
    return b"".join(canonical(row) + b"\n" for row in rows)


def hardware(eligible):
    flags = sorted(study.FEATURES) if eligible else ["avx2", "fma"]
    return dict(
        hardware=dict(eligible=eligible, models=["CPU"], cpus=4, flags=flags),
        run=str(verify.RUN),
        attempt="1",
    )


@pytest.mark.parametrize("key", ["eligible", "flags", "models", "cpus", "run", "attempt"])
def test_unavailable_cpu_has_no_clock_or_speed_claim(key):
    probe = hardware(False)
    raw = jsonl([probe])
    assert verify.inspect({"hardware.json": raw}) == probe
    assert not verify.qualify([probe] * 3)
    with pytest.raises(ValueError, match="unsupported CPU"):
        verify.inspect({"hardware.json": raw, "journal.jsonl": b""})
    if key in ("attempt", "run"):
        probe[key] = "2"
    else:
        probe["hardware"][key] = {
            "eligible": True,
            "flags": ["avx512f", "avx512f"],
            "cpus": 0,
            "models": [],
        }[key]
    with pytest.raises(ValueError):
        verify.hardware(jsonl([probe]))


def example(*, cost=500, repeat=None, warmup=50_000):
    """Artificial minutes and hashes. The tests concern auditing, never performance."""

    def stamp(n):
        return (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=2 * n)).isoformat()

    probe = hardware(True)
    plan = study.sequence(False)
    machine = dict(
        model="CPU",
        cpus=[2],
        platform="Linux-x86_64",
        environment=ENV,
        schedule=sha(ROOT / "docs/benchmarks/development275/schedule.py"),
        revision=verify.REVISION,
        python="3.12.16",
    )
    baseline = dict(avx2=1000, control=1000, wide=cost, repeat=repeat or cost)
    binaries = dict(
        avx2=dict(native="0" * 64, wheel="1" * 64), wide=dict(native="2" * 64, wheel="3" * 64)
    )
    head = dict(
        **probe,
        plan=plan,
        practice=False,
        host=machine,
        binaries=binaries,
        sources=verify.SOURCES,
        started=stamp(0),
    )
    events = [head]
    for i, (mark, arm) in enumerate(plan):
        mode = study.variant(arm)
        events.append(dict(i=i, mark=mark, arm=arm, started=stamp(2 * i + 1)))
        timings = {}
        if mark >= 0:
            for k, label in enumerate(study.SETTINGS, 1):
                t = k * (baseline[arm] if mark else warmup)
                timings[label] = dict(cpu=t, wall=2 * t)
        visit = dict(
            arm=arm,
            round=mark,
            pid=i + 1,
            host=machine,
            stack=study.scores.STACK,
            warnings=[],
            build=build() if mode != "stock" else None,
            native=binaries.get(mode, {}).get("native"),
            wide=172 if mode == "wide" else None,
            kib=99,
            calls=0 if mode == "stock" else 264,
            outcome="a" * 64,
            timings=timings,
        )
        events.append(dict(i=i, visit=visit, completed=stamp(2 * i + 2)))
    events.append(
        dict(
            count=len(plan),
            reference="a" * 64,
            dense=172,
            prefix=digest(jsonl(events)),
            finished=stamp(100),
        )
    )
    return json.loads(json.dumps(events))


def decoded(rows):
    return verify.journal(jsonl(rows), hardware(True), "a" * 64, 172)[1]


@pytest.mark.parametrize(
    "bad",
    [
        "prefix",
        "counter",
        "duplicate",
        "arm",
        "reference",
        "host",
        "late",
        "timezone",
        "overlap",
        "lanes",
        "attempt",
        "sources",
        "clock",
        "warmup",
        "order",
        "schema",
        "worker",
        "truncate",
    ],
)
def test_reject_one_forged_field_even_inside_a_new_seal(bad):
    rows = example()
    item = rows[6]["visit"]
    if bad == "counter":
        item["wide"] = 0
    elif bad == "duplicate":
        item["pid"] = 1
    elif bad == "arm":
        item["arm"] = "control"
    elif bad == "reference":
        item["outcome"] = "b" * 64
    elif bad == "host":
        item["host"]["cpus"] = [3]
    elif bad == "lanes":
        item["build"]["jackknife_variance_lanes"] = 4
    elif bad == "timezone":
        rows[-1]["finished"] = "2026-01-01T01:00:00+01:00"
    elif bad == "late":
        rows[-1]["finished"] = rows[1]["started"]
    elif bad == "overlap":
        rows[3]["started"] = rows[1]["started"]
    elif bad == "attempt":
        rows[0]["attempt"] = "2"
    elif bad == "sources":
        rows[0]["sources"]["count"] -= 1
    elif bad == "clock":
        rows[8]["visit"]["timings"]["snr"]["wall"] = 10**11
    elif bad == "warmup":
        rows[8]["visit"]["timings"] = {}
    elif bad == "order":
        rows[11]["mark"] = 1
    elif bad == "schema":
        rows[2]["retry"] = True
    elif bad == "worker":
        rows[1]["i"] = 42
    elif bad == "truncate":
        del rows[-3:-1]
    rows[-1]["prefix"] = digest(jsonl(rows[:-1])) if bad != "prefix" else "f" * 64
    with pytest.raises(ValueError):
        decoded(rows)


def test_include_all_hosts_but_exclude_untimed_and_warmup_visits():
    def measure(**kwargs):
        return dict(**hardware(True), estimates=verify.estimates(decoded(example(**kwargs))))

    faster = measure()
    slower = measure(cost=1200)
    unstable = measure(repeat=1300)
    tied = measure(cost=995)
    absent = hardware(False)
    stats = faster["estimates"]["all"]["cpu"]
    assert stats["decision"] == "Faster" and stats["ratio"] == (2.0, 2.0, 2.0)
    assert stats["median"]["avx2"] == 10000 / 1e9
    assert faster == measure(warmup=1)
    assert unstable["estimates"]["all"]["cpu"]["decision"] == "Withheld"
    assert tied["estimates"]["all"]["cpu"]["decision"] == "Inconclusive"
    assert verify.qualify([absent, tied, faster])
    assert not verify.qualify([absent, unstable, tied])
    assert not verify.qualify([faster, absent, slower])
    faster["estimates"]["weighted_snr"] = slower["estimates"]["weighted_snr"]
    assert not verify.qualify([absent, tied, faster])
    with pytest.raises(ValueError, match="all allocations"):
        verify.qualify([faster, tied])


def test_native_tests_cannot_be_replaced_by_a_generic_success():
    names = [
        "every_start_in_full_masks_and_overlapping_tails",
        "exact_bins_at_ulp_neighbors_cycles_and_all_tails",
        "period_order_collisions_and_worker_boundaries",
    ]
    summary = "test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured;\n"
    raw = "".join(f"test bls::unit::wide::tests::{name} ... ok\n" for name in names) + summary
    assert verify.native(raw.encode()) == 3
    for altered in [
        summary,
        raw.replace("3 passed", "4 passed"),
        raw.replace("0 ignored", "1 ignored"),
    ]:
        with pytest.raises(ValueError):
            verify.native(altered.encode())


@pytest.fixture(scope="module")
def actual():
    return verify.read()


def test_all_three_machines_pass_the_preregistered_rule(actual):
    assert [m["tests"] for m in actual] == [26] * 3
    assert all(len(m["visits"]) == 39 for m in actual)
    assert len({m["reference"] for m in actual}) == 1
    assert all(m["dense"] == 2_156_728 for m in actual)
    assert verify.qualify(actual)
    assert [m["estimates"]["all"]["cpu"]["decision"] for m in actual] == [
        "Faster",
        "Inconclusive",
        "Faster",
    ]


def test_published_plots_and_every_plotted_median(actual):
    from statistics import median

    from docs.benchmarks.bls_wide import charts

    outputs = charts.artifacts(actual)
    for name, data in outputs.items():
        assert (study.HERE / name).read_bytes() == data.encode()
    html = outputs["compare.html"]
    content = json.loads(html.split('id="records">', 1)[1].split("</script>", 1)[0])
    assert "%%" not in html and len(content) == 3
    assert len(outputs["visits.csv"].splitlines()) == 118
    for m, row in zip(actual, content, strict=True):
        for k in verify.METRICS:
            for clock in ("cpu", "wall"):
                vals = row["visits"][k][clock]
                for arm, v in vals.items():
                    assert len(v) == 8
                    assert median(v) / 1e9 == m["estimates"][k][clock]["median"][arm]
                ratio = median(a / b for a, b in zip(vals["avx2"], vals["wide"], strict=True))
                assert ratio == row["stats"][k][clock]["ratio"][0]
