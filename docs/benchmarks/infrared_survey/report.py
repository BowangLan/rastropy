"""Generate tables from integer nanoseconds, the dated catalog and all control draws."""

from docs.benchmarks.infrared_survey import signals, study, verify


def interval(v, digits=3):
    return f"{v[0]:.{digits}f} [{v[1]:.{digits}f}, {v[2]:.{digits}f}]"


def row(*fields):
    return "| " + " | ".join(map(str, fields)) + " |"


def count_cols(v):
    return (v["n"], v["passing"], v["candidates"], v["matched"], v["overlap"], v["both"])


def timing(doc, s):
    lines = [
        "## Time on one logical CPU",
        "",
        "The primary comparison uses elapsed time from opening FITS to closing",
        "the CSV with the direct call. The scope variant keeps the original",
        "Astropy import. Each row includes both bands. Brackets give the central",
        "95% bootstrap interval. All times are in milliseconds.",
        "",
        "| Code | Clock | Work | Astropy | Rastropy | Paired speedup | Saved | Repeat check |",
        "|---|---|---|---:|---:|---:|---:|---|",
    ]
    checks = []
    for mode, title in (("direct", "Direct"), ("scope", "Scope")):
        old, _, new, _ = study.PAIRS[mode]
        for clock in study.CLOCKS:
            q = s["stats"][mode][clock]
            kind = "CPU" if clock.endswith("cpu") else "Elapsed"
            task = "Fits only" if clock.startswith("fit_") else "FITS to CSV"
            base, candidate = q["median"][old], q["median"][new]
            speed = interval(q["ratio"]) + "×" if q["decision"] == "Faster" else q["decision"]
            lines.append(
                row(
                    title,
                    kind,
                    task,
                    f"{1000 * base:.3f}",
                    f"{1000 * candidate:.3f}",
                    speed,
                    interval([x * 1000 for x in q["saving"]]),
                    q["decision"],
                )
            )
            checks.append(
                row(title, kind, task, interval(q["checks"][old], 4), interval(q["checks"][new], 4))
            )
    lines.extend(
        [
            "",
            "The stage medians below are elapsed times. A warm file cache and",
            "a single local FITS file are part of the experiment. Interpreter",
            "startup, imports, input downloads and CSV-to-FITS conversion are",
            "excluded. The first round is for warm-up. The six workers are",
            "invoked serially. The second instance of each method is a control.",
            "",
            "| Method | Read and prepare (ms) | Fit (ms) | "
            "Detect and save (ms) | Total (ms) | Peak MiB |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for arm, title in zip(
        study.ARM,
        ("Astropy", "Astropy repeat", "Direct", "Direct repeat", "Scope", "Scope repeat"),
        strict=True,
    ):
        p = s["phases"][arm]
        times = [f"{p[k]:.3f}" for k in ("prepare_wall", "fit_wall", "finish_wall", "wall")]
        lines.append(row(title, *times, f"{s['mib'][arm]:.2f}"))
    speed = s["stats"]["direct"]["wall"]
    phase = s["phases"]
    a, b = (phase[k]["fit_wall"] / phase[k]["wall"] for k in ("stock", "rust"))
    lines.extend(
        [
            "",
            f"Dividing stage and whole-job medians puts fitting at {a:.1%} of",
            f"Astropy elapsed time and {b:.1%} after acceleration. The medians need",
            "not add to the median total. Peak process RSS includes setup and",
            "validation during the matched rounds. All six recorded the same",
            "high water mark. Kernel memory differences cannot be resolved here.",
            "",
            "### Repeatability",
            "",
            "Each control ratio divides one process by another running the same",
            "method on the same host. Withhold the speedup for a row if either",
            "95% interval extends outside 0.95–1.05. Bootstrap 10,000 samples",
            "of the 36 whole rounds with replacement, preserving the pairings.",
            "Only the first comparison is primary. The intervals describe timing",
            "variation on this machine, with no correction for multiple comparisons.",
            "",
            "| Code | Clock | Work | Astropy / repeat | Rastropy / repeat |",
            "|---|---|---|---:|---:|",
            *checks,
            "",
            f"The primary estimate rounded to five decimals is {speed['ratio'][0]:.5f}×.",
            "Compute the factor as the median of ratios and the saving as the",
            "median of differences. Subtract paired integer nanoseconds, then",
            "convert each difference to seconds before taking its median.",
            "",
            f"Host model **{doc['host']['model']}**. Linux x86-64 on CPython 3.12.16,",
            "NumPy 2.5.5 and Astropy 7.2.4 with a release build of Rastropy.",
        ]
    )
    return lines


def science(doc, m):
    n, gate, peaks, matched, overlap, both = count_cols(m["observed"])
    lines = [
        "## Recovery on known flare hosts",
        "",
        f"Both implementations wrote the same {n}-row CSV. {matched} of {n}",
        f"hosts ({matched / n:.1%}) matched a catalog date within 90 days.",
        f"Among the {peaks} candidates, {m['early']} peaked more than 90 days early",
        f"and {m['late']} more than 90 days late. Another {m['no_run']} had usable",
        f"fits with no joint run. {m['too_short']} had too few visits. No host was",
        "removed from the primary denominator.",
        "",
        f"The median signed offset among candidates was {m['median']:+.4f} d",
        f"and the median absolute offset was {m['median_abs']:.4f} d. Both times",
        "derive from related infrared observations. Agreement at this scale",
        "does not establish timing accuracy for an independent experiment.",
        "",
        "An overlap is an intersection with each published band interval.",
        "It can occur far from the catalog peak. ‘Both’ requires a date",
        "match and overlap. ‘Pass cut’ means both bands have a reduced sum",
        "of squared standardized deviations from the median above one.",
        "The primary analysis fits all eligible hosts before testing this cut.",
        "",
        "| Visits | Hosts | Pass cut | Candidates | Date matches | "
        "Overlaps | Both | Matched / hosts | Shuffled mean matches |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k in signals.BINS:
        v = m["strata"][k]
        lines.append(
            row(
                k, *count_cols(v), f"{v['matched'] / v['n']:.1%}", f"{v['shuffled']['matched']:.2f}"
            )
        )
    avg = sum(m["controls"]["matched"]["counts"]) / signals.TRIALS
    lines.append(
        row("All", n, gate, peaks, matched, overlap, both, f"{matched / n:.1%}", f"{avg:.2f}")
    )
    lost = m["lost"]
    lines.extend(
        [
            "",
            f"A preselection would skip {lost} otherwise eligible hosts, or {2 * lost}",
            f"of {doc['inputs']['fits']:,} band fits ({2 * lost / doc['inputs']['fits']:.1%}).",
            f"It would remove {peaks - m['observed']['passing_candidate']} candidates and",
            f"{matched - m['observed']['passing_match']} matches in this sample. These counts",
            "do not establish the safety or runtime savings of this gate elsewhere.",
            "The apparent advantage at high visit counts is descriptive. Other",
            "properties of the targets and observations may explain it.",
            "",
            "### Paired shuffles",
            "",
            "Each draw moves a host's W1 and W2 fluxes with their uncertainties,",
            "holding dates fixed. Every draw uses all 823 hosts. Brackets give",
            "the linearly interpolated central 95% of the 100 draw counts.",
            "These are empirical ranges. Shuffled hosts still contain flare fluxes.",
            "They cannot establish the background or contamination rate on quiet sources.",
            "",
            "| Outcome | Observed | Shuffled median [95% range] | Min–max | Draws ≥ observed |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for k, t in zip(
        signals.METRICS,
        (
            "Candidate",
            "Date match",
            "Overlap",
            "Both",
            "Pass cut",
            "Candidate passing cut",
            "Match passing cut",
        ),
        strict=True,
    ):
        c = m["controls"][k]
        lines.append(
            row(
                t,
                m["observed"][k],
                interval([c["median"], c["low"], c["high"]], 3),
                "–".join(map(str, c["extrema"])),
                c["at_least"],
            )
        )
    return lines


def build(doc, s, m):
    p = verify.PROJECT
    points = doc["inputs"]["sizes"]
    names = (
        "Exposure rows in local FITS",
        "Before MJD 59945",
        "Assigned to preferred source",
        "Nearest measurement per time",
        "Both bands pass quality tests",
        "Exposures in retained visits",
        "Visits with at least three exposures",
    )
    lines = [
        "# WISE flare search on one CPU",
        "",
        "[Summary](README.md) · [Frozen method](METHOD.md) · [Every host](recovery.csv) ·",
        "[Visit fluxes and errors](visits.csv) · [Raw "
        "clocks](times.csv) · [Measured record](full.json)",
        "",
        f"[Study revision]({p}/commit/{verify.REVISION}) · "
        f"[Hosted job]({p}/actions/runs/{verify.RUN}/job/{verify.JOB}) · "
        f"[NumPy diagnostic]({p}/actions/runs/50692185337/job/156421764358)",
        "",
        *timing(doc, s),
        "",
        *science(doc, m),
        "",
        "## Input checks",
        "",
        "| Selection stage | Count |",
        "|---|---:|",
        *(row(name, f"{x:,}") for name, x in zip(names, points, strict=True)),
        "",
        "The unchanged selection between association and nearest measurement",
        "is a result on this sample. The implementation also handles duplicate",
        "dates and equal separations. The detector uses one time for both",
        "bands. W1 and W2 get their own visit fluxes, errors and fits.",
        "",
        f"Each run returned {doc['observed']['counts'][0]:,} boundary values across",
        f"{doc['observed']['fits']:,} fits. {doc['observed']['counts'][1]:,} fits split",
        "their input into multiple blocks. Each accelerated run reported",
        "1,610 Rust dispatches and no fallbacks. Both stock processes ran",
        "without Rastropy. Across 222 chronological jobs including warm-up",
        "and 200 shuffled jobs there were no observed within-pair differences",
        "in partition fingerprints, decisions or file bytes.",
        "",
        "The [cross-processor check](README.md#why-can-a-replay-differ-on-another-computer)",
        "explains why the magnitude conversion must be specified before comparing",
        "serialized outputs between two machines.",
        "",
    ]
    return "\n".join(lines)
