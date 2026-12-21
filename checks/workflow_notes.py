"""Audit the published ten-project evidence without private source bundles."""

import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
NOTES = DOCS / "workflow-notes"
EVIDENCE = DOCS / "workflow-evidence"
BENCH = DOCS / "benchmarks"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def links(tracked):
    n = 0
    paths = [
        DOCS / "workflow-timings.md",
        *(
            BENCH / study / p
            for study in (
                "development325",
                "development326",
                "development327",
                "development328",
                "development331",
                "development332",
                "development333",
                "development335",
                "development336",
                "development337",
                "development338",
                "development341",
                "development344",
                "development351",
            )
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development334" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md", "CONFIRM.md", "RESULTS.md")
        ),
        *(
            BENCH / "development322" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md", "SCALING.md")
        ),
        *(
            BENCH / "development321" / p
            for p in (
                "README.md",
                "REPORT.md",
                "PROOF.md",
                "METHOD.md",
                "BINNING.md",
                "REPLICATION.md",
            )
        ),
        *(
            BENCH / "development320" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md", "SCALING.md")
        ),
        *(
            BENCH / "development319" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development318" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md", "GRID.md")
        ),
        *(
            BENCH / "development317" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md", "SCALING.md")
        ),
        *(
            BENCH / "development316" / p
            for p in (
                "README.md",
                "REPORT.md",
                "PROOF.md",
                "METHOD.md",
                "SHARED.md",
                "shared/REPORT.md",
            )
        ),
        *(
            BENCH / "development315" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md", "REPEAT.md")
        ),
        *(
            BENCH / "development314" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md", "SCALING.md", "HOSTED.md")
        ),
        *(
            BENCH / "development313" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development312" / p
            for p in ("README.md", "REPORT.md", "initial/REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development352" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development311" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development310" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development305" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        *(
            BENCH / "development304" / p
            for p in ("README.md", "REPORT.md", "PROOF.md", "METHOD.md")
        ),
        BENCH / "development302/README.md",
        BENCH / "development302/PROOF.md",
        BENCH / "development302/REPORT.md",
        BENCH / "development302/METHOD.md",
        BENCH / "development301/README.md",
        BENCH / "development301/PROOF.md",
        BENCH / "development301/CPU.md",
        BENCH / "development301/REPORT.md",
        BENCH / "development301/METHOD.md",
        BENCH / "development300/README.md",
        BENCH / "development300/PROOF.md",
        BENCH / "development300/REPORT.md",
        BENCH / "development300/METHOD.md",
        DOCS / "unit-parsing.md",
        *(
            BENCH / f"development{n}" / p
            for n in (339, 340, 353, 354)
            for p in ("README.md", "REPORT.md", "METHOD.md")
        ),
        BENCH / "development353/PROOF.md",
        BENCH / "development354/PROOF.md",
        BENCH / "development353/sky/METHOD.md",
        BENCH / "development339/PROOF.md",
        BENCH / "development299/README.md",
        BENCH / "development299/PROOF.md",
        BENCH / "development299/REPORT.md",
        BENCH / "development299/METHOD.md",
        DOCS / "workflow-mix.md",
        DOCS / "time-scales.md",
        ROOT / "README.md",
        *sorted((DOCS / "guide").glob("*.md")),
        DOCS / "coordinates.md",
        DOCS / "gaussians.md",
        BENCH / "development266/README.md",
        BENCH / "development266/REPORT.md",
        DOCS / "image-limits.md",
        BENCH / "development296/README.md",
        BENCH / "development296/METHOD.md",
        BENCH / "development296/PROOF.md",
        BENCH / "development296/REPORT.md",
        BENCH / "development296/CONFIRMATION.md",
        BENCH / "development296/HOSTED.md",
        DOCS / "ccdproc-spatial.md",
        BENCH / "development267/README.md",
        BENCH / "development267/REPORT.md",
        BENCH / "development267/PROOF.md",
        DOCS / "polynomial-fits.md",
        BENCH / "development268/README.md",
        BENCH / "development268/REPORT.md",
        DOCS / "wcs-reuse.md",
        BENCH / "development269/README.md",
        BENCH / "development269/REPORT.md",
        BENCH / "development269/METHOD.md",
        DOCS / "bodies.md",
        BENCH / "development270/README.md",
        BENCH / "development270/REPORT.md",
        BENCH / "development270/METHOD.md",
        BENCH / "development271/README.md",
        BENCH / "development271/REPORT.md",
        BENCH / "development271/METHOD.md",
        BENCH / "development272/README.md",
        BENCH / "development272/REPORT.md",
        BENCH / "development272/METHOD.md",
        BENCH / "development272/PROOF.md",
        BENCH / "development273/README.md",
        BENCH / "development273/REPORT.md",
        BENCH / "development273/METHOD.md",
        BENCH / "development273/PROOF.md",
        BENCH / "development273/FITS.md",
        BENCH / "development274/README.md",
        BENCH / "development274/REPORT.md",
        BENCH / "development274/METHOD.md",
        BENCH / "development274/PROOF.md",
        BENCH / "development275/README.md",
        BENCH / "development275/REPORT.md",
        BENCH / "development275/METHOD.md",
        BENCH / "development275/PROOF.md",
        BENCH / "development275/REPLAY.md",
        DOCS / "metadata-copies.md",
        DOCS / "time-offsets.md",
        BENCH / "development277/METHOD.md",
        BENCH / "development277/BOUNDARIES.md",
        BENCH / "development277/README.md",
        BENCH / "development277/REPORT.md",
        BENCH / "development278/METHOD.md",
        BENCH / "development278/PROOF.md",
        BENCH / "development278/README.md",
        BENCH / "development278/REPORT.md",
        DOCS / "solar-geometry.md",
        BENCH / "development279/METHOD.md",
        BENCH / "development279/PROOF.md",
        BENCH / "development279/README.md",
        BENCH / "development279/REPORT.md",
        BENCH / "development280/METHOD.md",
        BENCH / "development280/PROOF.md",
        BENCH / "development280/README.md",
        BENCH / "development280/REPORT.md",
        BENCH / "development281/METHOD.md",
        BENCH / "development281/PROOF.md",
        BENCH / "development281/BLAS.md",
        BENCH / "development281/README.md",
        BENCH / "development281/REPORT.md",
        BENCH / "development282/METHOD.md",
        BENCH / "development282/PROOF.md",
        BENCH / "development282/SCHEDULE.md",
        BENCH / "development282/README.md",
        BENCH / "development282/REPORT.md",
        DOCS / "transit-search.md",
        BENCH / "development283/METHOD.md",
        BENCH / "development283/HOLDOUT.md",
        BENCH / "development283/PROOF.md",
        BENCH / "development283/PARITY.md",
        BENCH / "development283/README.md",
        BENCH / "development283/REPORT.md",
        BENCH / "development284/METHOD.md",
        BENCH / "development284/PROOF.md",
        BENCH / "development284/README.md",
        BENCH / "development284/REPORT.md",
        BENCH / "development285/METHOD.md",
        BENCH / "development285/PROOF.md",
        BENCH / "development285/README.md",
        BENCH / "development285/REPORT.md",
        BENCH / "development285/REPLAY.md",
        BENCH / "development285/GUARD.md",
        BENCH / "development286/METHOD.md",
        BENCH / "development286/PROOF.md",
        BENCH / "development286/README.md",
        BENCH / "development286/REPORT.md",
        BENCH / "development287/INITIAL.md",
        BENCH / "development287/METHOD.md",
        BENCH / "development287/PROOF.md",
        BENCH / "development287/README.md",
        BENCH / "development287/REPLAY.md",
        BENCH / "development287/REPORT.md",
        BENCH / "development287/local/REPORT.md",
        DOCS / "fits-bits.md",
        BENCH / "development288/METHOD.md",
        BENCH / "development288/PROOF.md",
        BENCH / "development288/README.md",
        BENCH / "development288/REPORT.md",
        BENCH / "development289/README.md",
        BENCH / "development289/REPORT.md",
        BENCH / "development289/METHOD.md",
        BENCH / "development289/PROOF.md",
        DOCS / "scripts.md",
        BENCH / "development289/NUMERICS.md",
        BENCH / "development295/README.md",
        BENCH / "development295/METHOD.md",
        BENCH / "development295/REPORT.md",
        BENCH / "development295/PROOF.md",
        DOCS / "lens-ensembles.md",
        BENCH / "development297/README.md",
        BENCH / "development297/PROOF.md",
        BENCH / "development297/REPORT.md",
        BENCH / "development297/METHOD.md",
        BENCH / "development298/README.md",
        BENCH / "development298/PROOF.md",
        BENCH / "development298/REPORT.md",
        BENCH / "development298/METHOD.md",
        BENCH / "development290/README.md",
        BENCH / "development290/REPORT.md",
        BENCH / "development290/METHOD.md",
        BENCH / "development290/PROOF.md",
        BENCH / "development291/README.md",
        BENCH / "development291/REPORT.md",
        BENCH / "development291/METHOD.md",
        BENCH / "development291/PROOF.md",
        BENCH / "development292/README.md",
        BENCH / "development292/REPORT.md",
        BENCH / "development292/METHOD.md",
        BENCH / "development292/PROOF.md",
        BENCH / "development306/README.md",
        BENCH / "development306/METHOD.md",
        BENCH / "development306/REPORT.md",
        BENCH / "development306/PROOF.md",
        BENCH / "development307/README.md",
        BENCH / "development307/METHOD.md",
        BENCH / "development307/REPORT.md",
        BENCH / "development307/PROOF.md",
        BENCH / "development308/README.md",
        BENCH / "development308/METHOD.md",
        BENCH / "development308/REPORT.md",
        BENCH / "development308/PROOF.md",
        BENCH / "development276/README.md",
        BENCH / "development276/METHOD.md",
        BENCH / "development276/REPORT.md",
    ]
    for path in paths + sorted(NOTES.glob("*.md")):
        check(path in tracked, f"unpublished report {path.name}")
        content = path.read_text()
        targets = re.findall(r"\]\(([^)]+)\)", content)
        if path == ROOT / "README.md" or path.parent == DOCS / "guide":
            targets.extend(re.findall(r'(?:src|srcset)="([^"]+)"', content))
        for href in targets:
            url = urlsplit(href)
            if url.scheme or not url.path:
                continue
            destination = (path.parent / unquote(url.path)).resolve()
            check(destination in tracked, f"{path.name} links to unpublished {href}")
            n += 1
    return n


def reports(tracked):
    editions = load(NOTES / "index.json")
    for item in editions:
        path = NOTES / item["file"]
        check(path in tracked and sha(path) == item["sha256"], item["file"])
    check(len(set(item["file"] for item in editions)) == len(editions), "duplicate report")
    profile = EVIDENCE / "profile.json"
    original = load(profile)
    record = load(NOTES / "project-results.json")
    check(record["selection_profile_sha256"] == sha(profile), "project profile mismatch")
    projects = record["projects"]
    fields = ("id", "project", "engineering_weight", "population_weight")
    for a, b in zip(original["projects"], projects, strict=True):
        check(all(a[k] == b[k] for k in fields), f"project selection changed for {a['id']}")
        check(type(b["qualified_100x_vote"]) is bool, "non-boolean speed vote")
    votes = sum(p["qualified_100x_vote"] for p in projects)
    check(len(projects) == record["engineering_denominator"] == 10, "project denominator")
    check(record["engineering_target"] == 9, "project target")
    check(record["qualified_project_speed_votes"] == votes, "project votes")
    check(record["overall_100x_for90percent_achieved"] is (votes >= 9), "outcome")
    edition = next(item for item in editions if item["file"] == "project-results.json")
    solar = next(p for p in projects if p["project"] == "SunPy")
    selected = next(p for p in original["projects"] if p["id"] == solar["id"])
    for key in ("solar_translation", "solar_axes"):
        check_solar(tracked, edition[key], solar, selected, key)
    radio = next(p for p in projects if p["project"] == "spectral-cube")
    check_radio(tracked, edition["radio_moments"], radio)
    check_overlays(tracked, edition["radio_overlays"], radio)
    photo = next(p for p in projects if p["project"] == "photutils")
    check_centroids(tracked, edition["tess_centroids"], photo)
    check_integration(tracked, edition["gaussian_integration"], photo)
    check_aperture(tracked, edition["aperture"], photo)
    check_display(tracked, edition["display"], photo)
    check_rendering(tracked, edition["display"], photo)
    ccd = next(p for p in projects if p["project"] == "ccdproc")
    selected = next(p for p in original["projects"] if p["id"] == ccd["id"])
    check_ccdproc(tracked, edition["ccdproc"], ccd, selected)
    check_ccd_uncertainties(tracked, edition["ccd_uncertainties"], ccd)
    check_ccd_uncertainties(tracked, edition["ccd_palette"], ccd, palette=True)
    check_ccd_uncertainties(tracked, edition["ccd_noise"], ccd, noise=True)
    check_ccd_uncertainties(tracked, edition["ccd_missing_errors"], ccd, missing=True)
    check_ccd_uncertainties(tracked, edition["ccd_lacosmic"], ccd, lacosmic=True)
    check_ccd_uncertainties(tracked, edition["ccd_tiled"], ccd, tiled=True)
    check_ccd_uncertainties(tracked, edition["ccd_arithmetic"], ccd, arithmetic=327)
    check_ccd_uncertainties(tracked, edition["ccd_tiles"], ccd, arithmetic=328)
    check_ccd_uncertainties(tracked, edition["ccd_regions"], ccd, arithmetic=331)
    spec = next(p for p in projects if p["project"] == "Specutils")
    selected = next(p for p in original["projects"] if p["id"] == spec["id"])
    check_specutils(tracked, edition["specutils"], spec, selected)
    project = next(p for p in projects if p["id"] == "reproject_m17_mosaic")
    selected = next(p for p in original["projects"] if p["id"] == project["id"])
    check_m17(tracked, edition["m17"], project, selected)
    check_m17_mapping(tracked, edition["m17_mapping"], project, edition["m17"])
    check_m17_mapping(tracked, edition["m17_guard"], project, edition["m17"], guard=True)
    check_m17_mapping(
        tracked, edition["m17_projection"], project, edition["m17"], project_grid=True
    )
    check_m17_parallel(tracked, edition, project)
    check_m17_parallel(tracked, edition, project, sampling=True)
    check_m17_headers(tracked, edition["wcs_headers"], project)
    check_m17_grid(tracked, edition["m17_grid"], project)
    check_m17_grid(tracked, edition["m17_return"], project, 352, "m17_return")
    project = next(p for p in projects if p["project"] == "Gammapy")
    selected = next(p for p in original["projects"] if p["id"] == project["id"])
    check_crab(tracked, edition["crab_sensitivity"], project, selected)
    check_crab_replay(tracked, edition["crab_covariance"], project, 314, "covariance_replay")
    check_crab_replay(tracked, edition["crab_fits"], project, 317, "fit_replay")
    check_crab_replay(tracked, edition["crab_shared"], project, 320, "shared_model_replay")
    check_crab_replay(tracked, edition["crab_grid"], project, 322, "grid_replay")
    check_crab_replay(tracked, edition["crab_flux"], project, 332, "flux_replay")
    check_crab_replay(tracked, edition["crab_joint"], project, 333, "joint_replay")
    check_crab_replay(tracked, edition["crab_batch"], project, 337, "batch_replay")
    check_crab_replay(tracked, edition["crab_regions"], project, 338, "regions_replay")
    check_crab_replay(tracked, edition["crab_wcs"], project, 341, "wcs_replay")
    check_crab_replay(tracked, edition["crab_maps"], project, 344, "maps_replay")
    check_crab_replay(tracked, edition["crab_minuit"], project, 351, "minuit_replay")
    project = next(p for p in projects if p["id"] == "astroplan-apo-scheduling")
    selected = next(p for p in original["projects"] if p["id"] == project["id"])
    check_astroplan(tracked, edition["astroplan"], project, selected)
    project = next(p for p in projects if p["id"] == "lightkurve-kepler69-transits")
    selected = next(p for p in original["projects"] if p["id"] == project["id"])
    check_kepler(tracked, edition["kepler"], project, selected)
    check_time_indices(tracked, edition["time_indices"], project)
    project = next(p for p in projects if p["id"] == "lenstronomy-cosmographic-posteriors")
    selected = next(p for p in original["projects"] if p["id"] == project["id"])
    check_lensing(tracked, edition["lensing"], project, selected)
    check_distance_replays(tracked, edition["distance_replays"], project, selected)
    check_ensembles(tracked, edition["ensembles"], project, selected)
    check_ensembles(tracked, edition["vector_ensembles"], project, selected, vector=True)
    return len(editions), votes


def check_solar(tracked, edition, project, selected, key):
    """Recompute the SunPy result from the whole example, excluding grid diagnostics."""
    from statistics import median

    study = BENCH / ("development330" if key == "solar_axes" else "development310")
    files = {"measurements.json", "pins.json", "REPORT.md"}
    if key == "solar_translation":
        files.add("initial.json")
    check(set(edition) == files, "solar manifest")
    for file, checksum in edition.items():
        path = study / file
        check(path in tracked and sha(path) == checksum, "solar " + file)
    experiment = project[key]
    check(experiment["additional_grid_votes"] == 0, "extra SunPy weight")
    record = load(study / "measurements.json")
    plan = record["plan"]
    source = selected["recipe"]
    url = "/".join([selected["repository"], source["commit"], source["path"]])
    check(url in (study / "measure.sh").read_text(), "selected SunPy example")
    check(
        plan["source"] == experiment["source_sha256"]
        and plan["sample"] == experiment["sample_sha256"]
        and plan["host"]["revision"] == experiment["revision"]
        and len(plan["host"]["cpus"]) == 1,
        "solar input or measured revision",
    )
    gate, *rounds = record["rounds"]
    check(len(rounds) == experiment["rounds"] == 8, "solar rounds")
    example = gate["entries"]["current"]["series"]["gallery"]
    check(len(example["checkpoints"]) == 28, "solar checkpoints")
    check(
        ["coordinates.CartesianRepresentation.norm", "rust", "components", 11] in example["calls"],
        "solar norm dispatch",
    )
    if key == "solar_axes":
        for tier in ("medium", "large", "super"):
            calls = gate["entries"]["current"]["series"][tier]["calls"]
            check(
                ["coordinates.CartesianRepresentation.norm", "astropy", "reference", 1] in calls,
                "packed norm delegation",
            )
    for op, expected in [("add", 33), ("sub", 11)]:
        name = "coordinates.CartesianRepresentation." + op
        check([name, "rust", "xyz", expected] in example["calls"], "solar " + op)

    def times(arm):
        return [r["entries"][arm]["series"]["gallery"]["wall_ns"] for r in rounds]

    for arm in ("stock", "control", "previous", "current"):
        value = median(times(arm)) / 1e6
        check(round(value, 3) == experiment["median_ms"][arm], "solar wall time")
    for arm, denominator in (("stock", "current"), ("previous", "current"), ("stock", "control")):
        values = zip(times(arm), times(denominator), strict=True)
        gain = median(a / b for a, b in values)
        pair = experiment["paired"][f"{arm}_over_{denominator}"]
        check(round(gain, 3) == pair[0] and pair[1] <= gain <= pair[2], "solar ratio")
    check(experiment["paired"]["stock_over_current"][1] < 100, "solar target")
    check(not project["qualified_100x_vote"], "solar vote")


def check_lensing(tracked, edition, project, selected):
    """Keep the same notebook and project weight through the dependency change."""
    from statistics import median

    study = BENCH / "development275"
    for filename in ("plan.json", "notebook.json", "sdss.json", "execution.txt", "finish.py"):
        path = study / filename
        check(path in tracked and sha(path) == edition[filename], f"lensing {filename}")
    plan = load(study / "plan.json")
    rows = load(study / "notebook.json")
    result = project["controlled_replay"]
    ref = plan["stock"]
    check(ref["notebook"] == selected["recipe"]["source"]["sha256"], "lensing notebook")
    check(ref["grids"] == plan["grid"]["grids"], "interpolation grids")
    check(ref["observed"] == plan["grid"]["observed"], "lensing audit")
    check(len(plan["order"]) == result["rounds"] == 6, "lensing rounds")
    check([r["backend"] for r in rows] == sum(plan["order"], []), "lensing order")
    for row in rows:
        check(row["observed"] == ref["observed"], "lensing observations")
        if row["backend"] == "grid":
            check(row["native"] == plan["binary"], "lensing native")
            check(row["grid"] == dict(hits=17939, fallbacks=0, restored=True), "grid state")
    times = {}
    for arm in ("stock", "repeat", "density", "grid"):
        workers = [r["total_ns"] for r in rows if r["backend"] == arm]
        check(len(workers) == 6, "lensing sample count")
        times[arm] = median(workers) / 1e9
    check(times == result["median_elapsed_s"], "lensing medians")
    check(times["stock"] / times["grid"] < 100, "original grid ratio")
    check(not result["full_state_proven"], "lensing parity scope")


def check_distance_replays(tracked, edition, project, selected):
    """Count only the complete notebook. Exclude unscored runs and overlapping prefixes."""
    from statistics import median

    studies = {
        "flat_models": "development280",
        "hubble_and_angular_distances": "development281",
        "posterior_density": "development289",
        "lens_predictions": "development295",
    }
    results = project["distance_replays"]
    check(studies.keys() == edition.keys() == results.keys(), "distance studies")
    for name, study in studies.items():
        summary = results[name]
        density = name in ("posterior_density", "lens_predictions")
        path = BENCH / study / ("notebook.json" if density else "lens.json")
        check(path in tracked and sha(path) == edition[name], "distance archive")
        check(ROOT / summary["path"] == path.with_name("README.md"), "distance study path")
        audit, *rounds = load(path)["rounds"]
        check(len(rounds) == summary["rounds"] == 8, "distance rounds")
        reference = audit["entries"]["stock"]
        stock = reference if density else reference["rows"]["notebook"]
        if density:
            check(stock["trace"]["likelihood"]["count"] == 53817, "likelihood trace length")
            calls = audit["entries"]["current"]["calls"]
            prefix = "lenstronomy.KDELikelihood.logLikelihood:rust:"
            check(calls[prefix + "prepare"] == 3, "one preparation per lens")
            check(calls[prefix + "reuse"] == 53814, "likelihood reuse count")
            if name == "lens_predictions":
                check(stock["trace"]["predictions"]["count"] == 53817, "prediction trace length")
                key = "hierarc.LensLikelihood.lens_log_likelihood:rust:flat distance grid"
                check(calls[key] == 53817, "native prediction count")
        times = {arm: [] for arm in ("stock", "control", "previous", "current")}
        for group in (audit, *rounds):
            check(group["entries"].keys() == times.keys(), "distance configurations")
            for arm, worker in group["entries"].items():
                check(worker["input"] == selected["recipe"]["source"]["sha256"], "notebook input")
                check(worker["gate"] is (group is audit), "distance timing boundary")
                row = worker if density else worker["rows"]["notebook"]
                check(row["result"] == stock["result"], "distance observations")
                if group is audit:
                    check(row["trace"] == stock["trace"], "distance grid trace")
                else:
                    times[arm].append(row["wall" if density else "wall_ns"])
        medians = {arm: median(values) / 1e9 for arm, values in times.items()}
        check(medians == summary["median_elapsed_s"], "distance times")
        ratios = {}
        for first, second in (("stock", "current"), ("previous", "current"), ("stock", "control")):
            pairs = zip(times[first], times[second], strict=True)
            ratios[f"{first}_{second}"] = median(a / b for a, b in pairs)
        check(ratios == summary["median_paired_ratio"], "distance paired ratios")
        check(ratios["stock_current"] < 100, "historical distance ratio")
        check(not summary["full_state_proven"], "distance parity scope")


def check_ensembles(tracked, edition, project, selected, *, vector=False):
    """Check the same notebook, including the single-CPU restriction on scoring."""
    from statistics import median

    root = BENCH / ("development298" if vector else "development297")
    record = project["vector_ensembles" if vector else "ensembles"]
    path = root / "notebook.json"
    check(path in tracked and sha(path) == edition["notebook"], "ensemble archive")
    check(ROOT / record["path"] == path, "ensemble record")
    doc = load(path)
    check(record["revision"] == doc["host"]["revision"], "ensemble revision")
    if vector:
        check(record["previous_revision"] == doc["before_revision"], "previous build")
        check(record["density_lanes"] == doc["lanes"] in (1, 4, 8), "lane count")
        check(doc["before_binary"] != doc["binary"], "distinct builds")
    audit, *rounds = doc["rounds"]
    stock = audit["entries"]["stock"]
    check(stock["input"] == selected["recipe"]["source"]["sha256"], "same notebook")
    check(len(rounds) == record["rounds"] == 10, "ensemble rounds")
    check(not record["full_state_proven"], "ensemble limits")
    check(len(doc["host"]["cpus"]) == 1 and 2 <= len(doc["group"]) <= 4, "CPU counts")
    for k, n in (("grids", 17939), ("terms", 53817), ("moves", 200)):
        check(stock["trace"][k]["count"] == n, "trace length")
    times = {arm: [] for arm in ("stock", "control", "previous", "serial", "parallel")}
    op = "emcee.EnsembleSampler.compute_log_prob:rust:flat lens ensemble"
    for group in doc["rounds"]:
        check(group["entries"].keys() == times.keys(), "ensemble arms")
        for arm, row in group["entries"].items():
            cpus = doc["group"] if arm == "parallel" else doc["host"]["cpus"]
            check(row["cpus"] == cpus and row["gate"] is (group is audit), "parallel budget")
            check(row["result"] == stock["result"] and row["restored"], "ensemble outcomes")
            if vector:
                accelerated = arm in ("serial", "parallel")
                expected = doc["lanes"] if accelerated else 1 if arm == "previous" else None
                binary = doc["binary"] if accelerated else None
                if arm == "previous":
                    binary = doc["before_binary"]
                check(row["configuration"] == arm and row["native"] == binary, "ensemble build")
                check(row["density_lanes"] == expected, "ensemble vector width")
            if group is audit:
                check(row["trace"] == stock["trace"], "ensemble moves")
                if arm in ("serial", "parallel") or (vector and arm == "previous"):
                    check(row["calls"] == {op: 401}, "ensemble dispatch")
            else:
                times[arm].append(row["wall"])
    seconds = {arm: median(walls) / 1e9 for arm, walls in times.items()}
    check(record["median_elapsed_s"] == seconds, "ensemble elapsed times")
    pairs = [
        ("stock", "serial"),
        ("previous", "serial"),
        ("stock", "parallel"),
        ("serial", "parallel"),
        ("stock", "control"),
    ]
    ratios = {
        a + "_" + b: median(x / y for x, y in zip(times[a], times[b], strict=True))
        for a, b in pairs
    }
    check(record["median_paired_ratio"] == ratios, "ensemble paired ratios")
    # The study verifier separately recomputes both bootstrap endpoints.
    chart = root / "results.html"
    check(chart in tracked and sha(chart) == edition["chart"], "ensemble chart")
    rows = json.loads(
        chart.read_text().split('id="records" type="application/json">')[1].split("</script>")[0]
    )
    (full,) = [r for r in rows if r["phase"] == "complete" and r["task"] == "notebook"]
    score, *_, control = full["pairs"]
    check(score["ratio"] == ratios["stock_serial"] and score["low"] <= score["ratio"], "score")
    stable = control["low"] >= 0.95 and control["high"] <= 1.05
    check(stable is full["stable"], "ensemble control")
    if vector:
        intervals = {}
        for (a, b), result in zip(pairs, full["pairs"], strict=True):
            key = a + "_" + b
            check(result["low"] <= ratios[key] == result["ratio"] <= result["high"], key)
            intervals[key] = [result["low"], result["high"]]
        check(record["paired_95_interval"] == intervals, "ensemble intervals")
        check(project["qualified_100x_vote"] is (stable and score["low"] >= 100), "ensemble vote")
    else:
        check(score["low"] < 100, "historical ensemble study")


def check_time_indices(tracked, edition, project):
    """Verify event retrieval and construction without adding a transit vote."""
    from statistics import median

    experiment = project["time_indices"]
    check(experiment["project_votes"] == 0, "time index vote")
    lookup = {"medium", "large", "super", "windows", "export"}
    builds = {"sampled", "binned", "million", "shuffled"}
    check(set(edition) == set(experiment["results"]) == lookup | builds, "time index jobs")
    for task, expected in edition.items():
        result = experiment["results"][task]
        path = BENCH / "development303" / f"{task}.json"
        check(ROOT / result["measurements"] == path and path in tracked, "time index path")
        check(sha(path) == expected, "time index checksum")
        data = load(path)
        commit = "lookup_commit" if task in lookup else "construction_commit"
        check(data["host"]["revision"] == experiment[commit], "time index source")
        check(data["complete"] and data["task"] == task, "time index task")
        groups = data["rounds"]
        check([r["index"] for r in groups] == list(range(13)), "time index rounds")
        arms = {"stock", "control", "current"} | ({"direct"} if task == "export" else set())
        first = groups[0]["samples"]
        hits = {"windows": 465, "shuffled": 0}.get(task, data.get("builds", 1))
        check(sum(first["current"]["calls"].values()) == hits, "time index dispatch")
        for group in groups:
            check(set(group["samples"]) == arms, "time index methods")
            for visit in group["samples"].values():
                check(visit["observed"] == first["stock"]["observed"], "time index outputs")
                check(visit["restored"] and not visit["warnings"], "time index effects")
        rounds = [g["samples"] for g in groups[1:]]
        for key, arm in (("paired_ratio", "current"), ("control_ratio", "control")):
            ratio = median(row["stock"]["wall"] / row[arm]["wall"] for row in rounds)
            check(result[key] == ratio, "time index " + key)


def check_kepler(tracked, edition, project, selected):
    """Verify Kepler-69 process medians without counting survey cases or nested clocks."""
    from statistics import median

    path = BENCH / "development272/measurements.json"
    check(path in tracked and ROOT / edition["path"] == path, "transit archive")
    check(sha(path) == edition["sha256"], "transit digest")
    individual = path.with_name("individual.json")
    check(individual in tracked and sha(individual) == edition["individual_sha256"], "ZTF stars")
    source = selected["recipe"]["source"]
    result = project["controlled_replay"]
    check(result["measurements"] == edition["path"], "Kepler ledger")
    original = BENCH / "development215/notebook" / Path(source["path"]).name
    check(original in tracked and sha(original) == source["sha256"], "Kepler source")
    check(result["upstream_commit"] == source["ref"], "Kepler revision")
    data = load(path)
    rounds = data["notebook"]["rounds"]
    check(len(rounds) == 6 and rounds[0]["warmup"], "Kepler warmup")
    check(data["survey"]["plan"]["source"] == result["survey_commit"], "survey revision")
    times = {}
    for role in ("reference", "control", "candidate"):
        samples = [r["samples"][role] for r in rounds if not r["warmup"]]
        check(len(samples) == result["rounds"] == 5, "Kepler rounds")
        check(all(len(r["cell_wall_ns"]) == 17 for r in samples), "Kepler cells")
        times[role] = median(r["elapsed_ns"] for r in samples) / 1e9
    for group in rounds:
        check(len({r["observation"] for r in group["samples"].values()}) == 1, "Kepler state")
        check(set(group["checks"]) == {"reference", "control"}, "Kepler checks")
        for item in group["checks"].values():
            check(item["selected_observations_match"], "Kepler mismatch")
            check(item["inline_pngs_reference"] == 9, "Kepler plots")
            check(not item["speed_qualified"] and not item["full_state_proven"], "scope")
        trial = group["samples"]["candidate"]
        check(trial["transit"] == dict(accepted=2, declined=0, restored=True), "Kepler route")
        check(trial["native"] == data["survey"]["plan"]["native"]["current"], "Kepler native")
    check(times == result["median_process_s"], "Kepler process times")
    grid = project["grid_replay"]
    archive = BENCH / "development283/kepler.json"
    check(archive in tracked and ROOT / grid["measurements"] == archive, "Kepler grid data")
    check(sha(archive) == edition["grid_sha256"], "Kepler grid digest")
    replay = load(archive)["kepler"]
    check(grid["timed_commit"] == replay["host"]["revision"], "Kepler grid revision")
    groups = replay["rounds"]
    check([g["index"] for g in groups] == list(range(9)), "Kepler grid rounds")
    check(grid["rounds"] == len(groups) - 1, "Kepler grid validation round")
    for group in groups:
        samples = group["samples"]
        check(set(samples) == {"stock", "control", "previous", "current"}, "Kepler arms")
        check(len({v["observation"] for v in samples.values()}) == 1, "Kepler grid state")
        check(len(group["checks"]) == 4, "Kepler grid comparisons")
        for item in group["checks"].values():
            check(item["selected_observations_match"], "Kepler grid comparison")
            check(item["inline_pngs_reference"] == 9 and not item["full_state_proven"], "scope")
    timed = [g["samples"] for g in groups[1:]]
    times = {k: median(g[k]["elapsed_ns"] for g in timed) / 1e9 for k in timed[0]}
    check(times == grid["median_process_s"], "Kepler grid clock")
    for key, clock, arm in (
        ("paired_ratio", "elapsed_ns", "current"),
        ("control_ratio", "elapsed_ns", "control"),
        ("search_cells_ratio", "search_cell_ns", "current"),
    ):
        ratio = median(g["stock"][clock] / g[arm][clock] for g in timed)
        check(ratio == grid[key], f"Kepler {key}")
    for name, study in (("unit", 299), ("fits", 339), ("plot", 353)):
        record = project[f"{name}_replay"]
        path = BENCH / f"development{study}/kepler.json"
        check(path in tracked and ROOT / record["measurements"] == path, "Kepler archive")
        check(sha(path) == edition[f"{name}_sha256"], "Kepler digest")
        data = load(path)
        check(data["complete"] and data["task"] == "kepler", "Kepler study")
        check(data["host"]["revision"] == record["timed_commit"], "Kepler revision")
        check(data["native"]["current"] == data["native"]["previous"], "Kepler build")
        groups = data["rounds"]
        check([g["index"] for g in groups] == list(range(9)), "Kepler rounds")
        check(record["rounds"] == len(groups) - 1, "Kepler validation round")
        expected = record["validation_dispatch"]
        reference = groups[0]["samples"]["stock"]["observation"]
        for i, group in enumerate(groups):
            samples = group["samples"]
            check(set(samples) == {"stock", "control", "previous", "current"}, "Kepler arms")
            check(all(s["observation"] == reference for s in samples.values()), "Kepler state")
            check(len(group["checks"]) == 4, "Kepler comparisons")
            for item in group["checks"].values():
                check(item["selected_observations_match"], "Kepler comparison")
                check(item["inline_pngs_reference"] == 9 and not item["full_state_proven"], "scope")
            if name == "unit":
                audit = group["unit_parsing"]
                check(
                    audit["restored"] and audit["counts"] == (expected if i == 0 else {}),
                    "Kepler unit audit",
                )
            else:
                check(set(expected) == {"current", "previous"}, f"Kepler {name} audits")
                for arm, calls in expected.items():
                    audit = group["dispatch"][arm]
                    check(
                        audit["restored"] and audit["counts"] == (calls if i == 0 else {}),
                        f"Kepler {name} audit",
                    )
        active = expected if name == "unit" else expected["current"]
        check(active["units.parse|rust|generic"] > 0, "Kepler parser")
        if name == "fits":
            card = "fits.Card.__getitem__|rust|scalar fields"
            check(active[card] > 0 and card not in expected["previous"], "Kepler card decoding")
        if name == "plot":
            calls = active.copy()
            check(calls.pop("Bbox.count_contains|rust|open rectangle") > 0, "Kepler Rust counts")
            check(calls.pop("Legend._auto_legend_data|numpy|packed offsets") > 0, "packed offsets")
            check(calls == expected["previous"], "Kepler incremental dispatch")
        timed = [g["samples"] for g in groups[1:]]
        times = {k: median(g[k]["elapsed_ns"] for g in timed) / 1e9 for k in timed[0]}
        check(times == record["median_process_s"], "Kepler process clock")
        for key, numerator, denominator in (
            ("paired_ratio", "stock", "current"),
            ("incremental_ratio", "previous", "current"),
            ("control_ratio", "stock", "control"),
        ):
            ratio = median(g[numerator]["elapsed_ns"] / g[denominator]["elapsed_ns"] for g in timed)
            check(ratio == record[key], f"Kepler {name} {key}")
        check(record["paired_ratio"] < 100 and not project["qualified_100x_vote"], "Kepler vote")


def check_overlays(tracked, hashes, project):
    """Count the partial H I and both Herschel draws as one unqualified project."""
    from statistics import median

    folder = BENCH / "development318"
    check(hashes == load(folder / "pins.json"), "overlay pins")
    for file, digest in hashes.items():
        path = folder / file
        check(path in tracked and sha(path) == digest, "overlay record")
    results = project["overlay_replay"]
    check(set(results) == {"tutorial", "hhli", "explicit"}, "overlay variants")
    for name, entry in results.items():
        data = load(folder / f"{name}.json")
        check(data["complete"] and data["host"]["revision"] == entry["revision"], "WCSAxes build")
        times = [
            {k: v["ns"]["total"] for k, v in group["samples"].items()}
            for group in data["rounds"][1:]
        ]
        check(len(times) == entry["rounds"] == (16 if name == "tutorial" else 8), "overlay rounds")
        for num, den, metric in (
            ("stock", "current", "speed"),
            ("previous", "current", "extra"),
            ("stock", "control", "control"),
        ):
            check(median(t[num] / t[den] for t in times) == entry[metric][0], "overlay timing")
    check(not project["qualified_100x_vote"], "partial tutorial")


def check_radio(tracked, hashes, project):
    """Bind both adaptations and the three overlapping map tasks to one entry."""
    from statistics import median

    study = BENCH / "development300"
    guides = project["moment_replay"]
    check(set(guides) == {"tutorial", "hhli"}, "radio guides")
    check(set(hashes) == set(guides) | {"medium", "large", "super"}, "radio jobs")
    check(hashes == load(study / "pins.json"), "radio pins")
    check(not project["qualified_100x_vote"], "adapted radio workflows")
    for task, expected in hashes.items():
        path = study / f"{task}.json"
        check(path in tracked and sha(path) == expected, "radio archive " + task)
        data = load(path)
        check(data["complete"] and data["task"] == task, "radio job")
        guide = task in guides
        arms = {"stock", "control", "current"} | ({"previous"} if guide else set())
        methods = {"guide"} if guide else {"auto", "slice", "ray"}
        rounds = data["rounds"]
        check([g["index"] for g in rounds] == list(range(9 if guide else 13)), "radio rounds")
        reference = rounds[0]["samples"]["stock"]["rows"]
        for i, group in enumerate(rounds):
            check(sorted(group["order"]) == sorted(arms), "radio schedule")
            check(set(group["samples"]) == arms, "radio arms")
            for sample in group["samples"].values():
                check(sample["gate"] is (i == 0), "radio audit")
                check(set(sample["rows"]) == methods, "radio methods")
                for key, row in sample["rows"].items():
                    check(row["digest"] == reference[key]["digest"], "radio observations")
                    check(row["restored"] and row["ns"]["total"] > 0, "radio state")
        if not guide:
            continue
        item = guides[task]
        check(ROOT / item["measurements"] == path, "radio tutorial archive")
        check(item["timed_commit"] == data["host"]["revision"], "radio revision")
        times = [
            {k: s["rows"]["guide"]["ns"]["total"] for k, s in g["samples"].items()}
            for g in rounds[1:]
        ]
        check(len(times) == item["rounds"], "radio scored rounds")
        seconds = {k: median(t[k] for t in times) / 1e9 for k in arms}
        check(seconds == item["median_wall_s"], "radio wall time")
        for field, a, b in (
            ("paired_ratio", "stock", "current"),
            ("incremental_ratio", "previous", "current"),
            ("control_ratio", "stock", "control"),
        ):
            check(median(t[a] / t[b] for t in times) == item[field], "radio " + field)


def check_astroplan(tracked, edition, project, selected):
    """Keep the upstream failure separate from the timed, corrected workflow."""
    from statistics import median

    path = BENCH / "development271/measurements.json"
    check(path in tracked and ROOT / edition["path"] == path, "Astroplan archive")
    check(sha(path) == edition["sha256"], "Astroplan digest")
    data = load(path)
    source = selected["recipe"]["source"]
    result = project["controlled_replay"]
    check(result["measurements"] == edition["path"], "Astroplan ledger")
    check(result["timed_commit"] == data["revision"], "Astroplan build")
    check(result["upstream_commit"] == source["ref"] == selected["commit"], "Astroplan commit")
    original, adapted = (data["cases"][k] for k in ("original", "adapted"))
    check(
        original["input"] == adapted["input"] == source["sha256"] == result["source_sha256"],
        "tutorial",
    )
    failure = [322, "NameError", "name 'prior_schedule' is not defined"]
    check(original["output"]["failure"] == result["failure"] == failure, "original failure")
    check(original["output"]["steps"] == 45 and len(original["samples"]) == 4, "original prefix")
    check(all(x["job"][1] == 0 for x in original["samples"]), "timed a failed schedule")
    out = adapted["output"]
    check(out["failure"] is None and out["steps"] == result["steps"] == 84, "adapted steps")
    check(len(out["schedules"]) == len(out["tables"]) == result["schedules"] == 10, "schedules")
    check(out["constraints"][0] == result["constraints"] == 1808, "constraints")
    check(out["scores"][0] == result["scores"] == 9, "scores")
    times = {}
    for arm in ("stock", "control", "previous", "scope"):
        samples = [s for s in adapted["samples"] if s["job"][2] == arm]
        check([s["job"][1] for s in samples] == list(range(9)), "Astroplan rounds")
        if arm in ("previous", "scope"):
            for name in ("epv00", "pnm06a"):
                n = samples[0]["trace"][name]["evaluated"]
                check(n == result["rows_evaluated"][arm][name] > 0, "Astroplan row counts")
        times[arm] = median(s["elapsed_ns"] for s in samples[1:])
    check(times["stock"] / 1e9 == result["stock_median_s"], "stock schedule")
    check(times["scope"] / 1e9 == result["scoped_median_s"], "scoped schedule")
    check(times["stock"] / times["control"] == result["control_ratio"][0], "schedule control")
    check(times["stock"] / times["scope"] == result["scope_ratio"][0], "adapted ratio")
    check(times["previous"] / times["scope"] == result["prior_over_new"][0], "cache ratio")
    check(not project["qualified_100x_vote"], "no original Astroplan vote")
    followup = project["time_arithmetic"]
    for name, key in (
        ("original", "original_failure"),
        ("adapted01", "failed_historical_check"),
        ("adapted", "measurements"),
    ):
        path = BENCH / "development282" / f"{name}.json"
        check(path in tracked and ROOT / followup[key] == path, "time study path")
        check(sha(path) == edition["time_arithmetic"][name], "time study hash")
    original = load(ROOT / followup["original_failure"])["records"]
    check(len(original) == 4, "original arm count")
    for row in original:
        check(row["output"]["failure"] == failure and row["round"] == 0, "original replay")
    stopped = load(ROOT / followup["failed_historical_check"])["incomplete"]
    check(list(stopped) == ["0"] and stopped["0"]["arm"] == "stock", "rejected stock")
    rows = load(ROOT / followup["measurements"])["records"]
    check(len(rows) == 36 and rows[0]["host"]["revision"] == followup["timed_commit"], "revision")
    clocks = {}
    for arm in ("stock", "control", "previous", "current"):
        samples = [r for r in rows if r["arm"] == arm]
        check([s["round"] for s in samples] == list(range(9)), "time study rounds")
        clocks[arm] = [s["elapsed_ns"] for s in samples[1:]]
        check(median(clocks[arm]) / 1e9 == followup["seconds"][arm], "time study seconds")
    for a, b, name in (
        ("stock", "current", "stock_over_current"),
        ("previous", "current", "previous_over_current"),
        ("stock", "control", "stock_control"),
    ):
        paired = median(x / y for x, y in zip(clocks[a], clocks[b], strict=True))
        check(paired == followup[name]["ratio"], "time study paired ratio")


def check_crab(tracked, edition, project, selected):
    """Bind the original recipe, search counts and matched times to one project."""
    from statistics import median

    base = BENCH / "development292"
    manifest = base / "digests.json"
    replay = project["sensitivity_replay"]
    check(manifest in tracked and ROOT / edition["path"] == manifest, "Crab manifest")
    check(sha(manifest) == edition["sha256"], "Crab manifest changed")
    check(edition["path"] == replay["measurements"], "Crab published measurements")
    inputs = load(base / "inputs.json")
    source = selected["recipe"]["source"]
    check(inputs["spectral_analysis.py"][1] == source["sha256"], "Crab source")
    files = load(manifest)
    required = {"qualification.json", *(f"slot{i}.json" for i in range(6))}
    check(required <= files.keys(), "Crab slots")
    for name, digest in files.items():
        path = base / name
        check(path in tracked and sha(path) == digest, "Crab record changed")
    audit = load(base / "qualification.json")
    calls = audit["calls"]
    check(sum(calls.values()) == sum(g["count"] for g in audit["searches"]) == 4600, "trials")
    check(len(audit["searches"]) == 41 and replay["full_state_proven"] is False, "searches")
    ratios = []
    for i in range(6):
        record = load(base / f"slot{i}.json")
        check(record["info"]["revision"] == replay["timed_commit"], "Crab revision")
        rows = {x["role"]: x for x in record["results"] if x["phase"] == "timed"}
        trial_counts = rows["current"]["calls"]
        check(sum(trial_counts.values()) == replay["trial_counts"][i], "Crab dispatch")
        check(sum(v for k, v in trial_counts.items() if "|rust|" in k) > 0, "Crab native")
        results = rows["stock"]["observed"]
        check(all(x["observed"] == results for x in record["results"]), "Crab observation")
        check(len(results["snapshots"]) == 19 and len(results["plots"]) == 8, "Crab snapshots")
        elapsed = {k: sum(t[0] for t in x["times"]) for k, x in rows.items()}
        ratios.append(elapsed["stock"] / elapsed["current"])
    check(median(ratios) == replay["median_paired_ratio"], "Crab ratio")
    check(median(ratios) < 100 and project["qualified_100x_vote"] is False, "Crab vote")


def check_crab_replay(tracked, edition, project, study, key):
    from statistics import median

    folder = BENCH / f"development{study}"
    manifest = folder / "digests.json"
    replay = project[key]
    check(ROOT / edition["path"] == manifest and manifest in tracked, "Crab source")
    check(sha(manifest) == edition["sha256"], "Crab archive")
    check(edition["path"] == replay["measurements"], "Crab results")
    pins = load(manifest)
    for name, digest in pins.items():
        path = folder / name
        check(path in tracked and sha(path) == digest, "Crab records")
    clocks = []
    for i in range(8):
        record = load(folder / f"slot{i}.json")
        check(record["info"]["revision"] == replay["timed_commit"], "Crab revision")
        check(record["info"]["job"] == replay["run"], "Crab job")
        rows = record["results"]
        if study in (317, 320, 322, 332, 333, 337, 338, 341, 344, 351):
            current = next(r for r in rows if r["phase"] == "timed" and r["role"] == "current")
            prefix = "gammapy.WStatFitStatistic.stat_sum_dataset|"
            for label, suffix in (("native", "rust|profile"), ("reference", "gammapy|reference")):
                check(current["calls"][prefix + suffix] == replay[label][i] > 0, "WStat route")
            if study in (322, 332, 333, 337, 338, 341, 344, 351):
                route = "gammapy.ParameterSensitivityEstimator.ts_asimov|rust|grid"
                calls = current["calls"][route]
                check(calls == replay["grid"][i] > 3000, "sensitivity grid")
                check(len(current["searches"]) == 41, "sensitivity search count")
            if study == 351:
                count = current["calls"]["gammapy.Datasets.stat_sum|rust|minuit norm"]
                check(count == replay["minuit"][i] > 0, "Minuit normalization batch")
                check(len(current["optimizations"]) == 132, "Minuit fits")
            if study in (344, 351):
                count = current["calls"]["gammapy.RegionNDMap._init_copy|rust|geometry"]
                check(count == replay["maps"][i] > 0, "spectrum map copy")
            if study in (341, 344, 351):
                count = current["calls"]["wcs.deepcopy|rust|celestial components"]
                check(count == replay["components"][i] > 0, "WCS component copy")
                direct = current["calls"]["wcs.deepcopy|python|direct initialization"]
                check(direct == replay["direct"][i] >= count, "WCS initialization")
            if study in (338, 341, 344, 351):
                prefix = "gammapy.RegionGeom._init_copy|rust|"
                for label, kind in (("circles", "Circle"), ("compounds", "Compound")):
                    count = current["calls"][prefix + kind + "SkyRegion"]
                    check(count == replay[label][i] > 0, "region copy")
                check(len(current["slices"]) == 41, "energy slices")
            if study in (337, 338, 341, 344, 351):
                total = current["calls"]["gammapy.Datasets.stat_sum|rust|shared norm"]
                check(total == replay["batch"][i] > 0, "batched WStat")
                check(4 * total <= replay["native"][i], "native observations")
            if study in (333, 337, 338, 341, 344, 351):
                for name, operation in (
                    ("joint", "WStatFitStatistic.stat_sum_dataset|rust"),
                    ("integrals", "MapEvaluator.compute_flux_spectral|reuse"),
                    ("covariances", "Datasets.models|rust"),
                ):
                    count = current["calls"]["gammapy." + operation + "|joint spectrum"]
                    check(count == replay[name][i] > 0, "joint fit dispatch")
            if study in (332, 333, 337, 338, 341, 344, 351):
                for kind in ("chi2", "distrib", "profile"):
                    prefix = "gammapy.FluxPointsDataset.stat_array|"
                    check(
                        current["calls"][prefix + "rust|" + kind] == replay[kind][i] > 0,
                        "flux trials",
                    )
                    check(current["calls"][prefix + "gammapy|" + kind] == 2, "flux first trials")
            if study in (320, 322, 332, 333, 337, 338, 341, 344, 351):
                prefix = "gammapy.Datasets.models|"
                for label, suffix in (
                    ("shared", "rust|shared variance"),
                    ("delegated", "gammapy|reference"),
                ):
                    check(current["calls"][prefix + suffix] == replay[label][i] > 0, "models route")
        check(
            len(rows) == 8 and all(r["observed"] == rows[0]["observed"] for r in rows),
            "Crab observations",
        )
        clocks.append(
            {r["role"]: sum(t[0] for t in r["times"]) for r in rows if r["phase"] == "timed"}
        )
    check(len(clocks) == replay["rounds"], "Crab rounds")
    for name, seconds in replay["median_seconds"].items():
        check(median(r[name] for r in clocks) / 1e9 == seconds, "Crab elapsed time")
    for a, b, key in (
        ("stock", "current", "stock"),
        ("previous", "current", "extra"),
        ("stock", "control", "control"),
    ):
        check(median(r[a] / r[b] for r in clocks) == replay[key][0], "Crab ratio")
    check(replay["stock"][1] < 100 and not project["qualified_100x_vote"], "Crab vote")


def check_m17(tracked, edition, project, selected):
    """Only the eight-tile M17 guide has the selected scope."""
    from statistics import median

    result = project["controlled_replay"]
    path = BENCH / "development269/measurements.json"
    check(path in tracked and ROOT / edition["path"] == path, "M17 file")
    check(sha(path) == edition["sha256"], "M17 digest")
    check(result["measurements"] == edition["path"], "M17 ledger")
    data = load(path)
    manifest = path.with_name("inputs.json")
    check(
        manifest in tracked and sha(manifest) == data["environment"]["manifest_sha256"], "M17 data"
    )
    recipe = selected["recipe"]
    check(result["upstream_commit"] == selected["commit"], "M17 commit")
    check(result["timed_commit"] == data["environment"]["commit"], "M17 build")
    check(
        result["source_sha256"] == recipe["source_sha256"] == load(manifest)["guide.rst"]["sha256"],
        "M17 source",
    )
    check(
        result["source_lines"] == [recipe["start_line"], recipe["end_line"]] == [17, 305],
        "M17 selection",
    )
    guide = data["observations"]["super"]
    check(len(guide["steps"]) == result["executed"] == 26, "M17 units")
    check(len(guide["arrays"]) == result["arrays"] == 6, "M17 mosaics")
    check(len(guide["plot_sha256"]) == result["renders"] == 3, "M17 plots")
    check(len(guide["tables"]["ordinary"][1]) == result["tiles"] == 8, "M17 tiles")
    observed = hashlib.sha256(
        json.dumps(guide, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()
    samples = [s for s in data["samples"] if s["tier"] == "super"]
    check(
        len(samples) == 24 and all(s["evidence_sha256"] == observed for s in samples),
        "M17 evidence",
    )
    durations = []
    for arm in ("stock", "control", "reuse"):
        group = [s for s in samples if s["arm"] == arm]
        check([s["round"] for s in group] == list(range(8)), "M17 rounds")
        if arm == "reuse":
            for sample in group:
                route = sample["route"]
                check(route["hits"] == result["hits"] == 64, "M17 reuse")
                check(route["stores"] == result["stores"] == 32, "M17 grids")
                check(route["restored"] and route["retained_bytes"] == 0, "M17 teardown")
        else:
            check(all(s["route"] is None for s in group), "M17 controls")
        durations.append(median(s["elapsed_ns"] for s in group[1:]))
    a, b, c = durations
    check(a / b == result["aa_ratio"] and a / c == result["speedup"] < 100, "M17 speed")
    check(not project["qualified_100x_vote"], "M17 vote")


def check_m17_mapping(tracked, edition, project, history, *, guard=False, project_grid=False):
    """Recompute round ratios for the same full source and recorded science outputs."""
    from statistics import median

    if project_grid:
        result = project["projection_replay"]
        path = BENCH / "development286/super.json"
    else:
        result = project["guard_replay" if guard else "mapping_replay"]
        path = BENCH / "development285" / ("guard-super.json" if guard else "super.json")
    check(path in tracked and path == ROOT / edition["path"], "mapping measurements")
    check(sha(path) == edition["sha256"] and result["measurements"] == edition["path"], "M17 hash")
    data = load(path)["super"]
    check(
        data["tier"] == "super" and data["host"]["revision"] == result["timed_commit"], "M17 host"
    )
    check(data["previous"] == result["previous_commit"], "M17 baseline")
    guide = load(ROOT / history["path"])["observations"]["super"]
    check(data["reference"]["mosaic"] == guide, "M17 outputs changed")
    expected = hashlib.sha256(
        json.dumps(data["reference"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    visits = [row["arms"] for row in data["samples"]]
    check(len(visits) == result["rounds"] == 8, "M17 mapping rounds")
    for visit in [data["warmup"], *visits]:
        check(set(visit) == {"stock", "control", "previous", "current"}, "M17 roles")
        for arm, record in visit.items():
            check(record["observed"] == expected, "M17 observation")
            mosaic = record["mosaic"]
            check(len(mosaic["stages"]) == 3 and mosaic["wall"] > 0, "M17 times")
            route = mosaic["route"]
            if arm in ("stock", "control"):
                check(route is None, "M17 stock dispatch")
                continue
            count = 8 if project_grid or arm == "current" else 32
            if project_grid:
                check(route["projected"] == (8 if arm == "current" else 0), "M17 first passes")
                changing = record["changing"]
                check(len(changing["calls"]) == 8, "M17 detector grid count")
                check(
                    changing["route"]["hits"] == changing["route"]["peak_bytes"] == 0,
                    "M17 no cache",
                )
            check(route["stores"] == route["misses"] == count, "M17 misses")
            check(route["hits"] == 2 * count, "M17 hits")
            check(route["restored"] and route["retained_bytes"] == 0, "M17 lifetime")
            if arm == "current":
                check(route["peak_bytes"] == result["peak_bytes"], "M17 retained payload")
    times = {a: [v[a]["mosaic"]["wall"] for v in visits] for a in visits[0]}
    seconds = {k: median(t) / 1e9 for k, t in times.items()}
    check(result["median_seconds"] == seconds, "M17 times")
    for interval, (key, a, b) in zip(
        result["intervals"],
        (
            ("stock", "stock", "current"),
            ("previous", "previous", "current"),
            ("control", "stock", "control"),
        ),
        strict=True,
    ):
        ratio = median(x / y for x, y in zip(times[a], times[b], strict=True))
        check(result["ratios"][key] == interval["ratio"] == ratio, "M17 paired ratio")
        check(interval["low"] <= ratio <= interval["high"], "M17 interval")
    check(result["ratios"]["stock"] < 100 and not project["qualified_100x_vote"], "M17 vote")


def check_m17_parallel(tracked, edition, project, *, sampling=False):
    """Count only the elapsed time of the original complete eight-tile guide."""
    from statistics import median

    key = "sampling" if sampling else "parallel"
    result = project[f"{key}_replay"]
    info = edition[f"m17_{key}"]
    path = BENCH / ("development291" if sampling else "development290") / "super.json"
    check(path in tracked and path == ROOT / info["path"], "M17 parallel path")
    check(info["path"] == result["measurements"] and sha(path) == info["sha256"], "M17 job")
    data = load(path)
    check(data["tier"] == "super" and data["host"]["revision"] == result["timed_commit"], "build")
    baseline = load(ROOT / edition["m17_projection"]["path"])["super"]["reference"]
    if sampling:
        check(data["reference"]["mosaic"] == baseline["mosaic"], "M17 guide outputs")
        check(len(data["reference"]["planes"]) == 8, "M17 sampling planes")
    else:
        check(data["reference"] == baseline, "M17 parallel outputs")
    expected = hashlib.sha256(
        json.dumps(data["reference"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    first, second = ("mapping", "sample") if sampling else ("serial", "parallel")
    names = ("stock", "control", first, second)
    cpus = data["host"]["cpus"]
    check(len(cpus) == result["logical_cpus"] and 2 <= len(cpus) <= 4, "CPU counts")
    visits = [r["entries"] for r in data["rounds"]]
    check(len(visits) - 1 == result["rounds"] == 8, "M17 parallel rounds")
    for visit in visits:
        check(set(visit) == set(names), "M17 parallel roles")
        for arm, record in visit.items():
            check(record["observed"] == expected and record["cpus"] == cpus, "M17 observation")
            mosaic = record["mosaic"]
            check(len(mosaic["stages"]) == 3 and min(mosaic["wall"], mosaic["cpu"]) > 0, "clock")
            route = mosaic["route"]
            if arm in names[:2]:
                check(route is None and record["binary"] is None, "M17 controls")
                continue
            check(record["binary"] == data["binary"], "M17 shared build")
            check(route["hits"] == 16 and route["projected"] == route["stores"] == 8, "maps")
            check(route["restored"] and route["fallbacks"] == route["retained_bytes"] == 0, "exit")
            check(route["peak_bytes"] == result["peak_bytes"], "M17 cache peak")
            if sampling:
                check(route["sample_fallbacks"] == 0, "M17 unexpected sampler fallback")
                check(route["sampled"] == (24 if arm == "sample" else 0), "M17 sampling")
                check(result["sampled"] == 24, "M17 sampler calls")
            if arm == "serial":
                check(route["max_partitions"] == 1 and route["parallel"] == 0, "serial")
            else:
                check(
                    2 <= route["max_partitions"] == result["max_partitions"] <= len(cpus), "tasks"
                )
                check(1 <= route["parallel"] == result["parallel_maps"] <= 8, "parallel maps")
    times = {a: [v[a]["mosaic"]["wall"] for v in visits[1:]] for a in names}
    cpu = {a: [v[a]["mosaic"]["cpu"] for v in visits[1:]] for a in names}
    check(result["median_seconds"] == {k: median(t) / 1e9 for k, t in times.items()}, "wall")
    check(result["median_cpu_seconds"] == {k: median(t) / 1e9 for k, t in cpu.items()}, "CPU")
    pairs = (("stock", second), (first, second), ("stock", "control"))
    for estimate, (a, b) in zip(result["intervals"], pairs, strict=True):
        ratio = median(x / y for x, y in zip(times[a], times[b], strict=True))
        check(estimate["low"] <= estimate["ratio"] == ratio <= estimate["high"], "M17 ratio")
    check(result["intervals"][0]["ratio"] < 100 and not project["qualified_100x_vote"], "M17 vote")


def check_m17_headers(tracked, edition, project):
    """Only the complete eight-image guide contributes to the Reproject result."""
    from statistics import median

    source = project["wcs_headers"]
    study = BENCH / "development304"
    cases = {"kepler", "tiles", "tess", "raw", "export", "mosaic"}
    check(set(edition) == set(source["results"]) == cases, "WCS measurements")
    for task, h in edition.items():
        path = study / (task + ".json")
        info = source["results"][task]
        check(path in tracked and path == ROOT / info["measurements"], "WCS result path")
        check(sha(path) == h, "WCS checksum")
        data = load(path)
        check(data["host"]["revision"] == info["commit"] and data["complete"], "WCS source")
        guide = task == "mosaic"
        check(data["task"] == task and info["selected_guide"] is guide, "WCS workflow")
        arms = {"stock", "control", "current"} | ({"previous"} if guide else set())
        rows = [r["samples"] for r in data["rounds"]]
        check(len(rows) == 13 and all(set(r) == arms for r in rows), "WCS rounds")
        expected = rows[0]["stock"]["observed"]
        check(
            all(v["observed"] == expected and v["restored"] for r in rows for v in r.values()),
            "WCS outputs or restoration",
        )
        for k, a, b in [
            ("pair", "stock", "current"),
            ("control", "stock", "control"),
            *([("previous", "previous", "current")] if guide else []),
        ]:
            ratio = median(r[a]["wall"] / r[b]["wall"] for r in rows[1:])
            check(
                info[k]["median"] == ratio and info[k]["low"] <= ratio <= info[k]["high"],
                "WCS paired ratio",
            )
        if guide:
            reference = load(BENCH / "development290/super.json")["reference"]["mosaic"]
            check(data["reference"] == reference, "archived M17 outcome")
            check(rows[0]["current"]["calls"] == {"wcs.init|rust|image": 80}, "WCS dispatch")
            check(info["pair"]["low"] < 100 and not project["qualified_100x_vote"], "WCS vote")


def check_m17_grid(tracked, edition, project, study_number=311, run_key="m17_grid"):
    """The background-matched coadd is nested inside the complete guide."""
    from statistics import median

    study = BENCH / f"development{study_number}"
    runs = project[run_key]
    tiers = {"medium": 2, "large": 4, "super": 8}
    pins = load(study / "pins.json")
    check(set(tiers) == set(runs["results"]) == set(pins["records"]), "grid tiers")
    check(runs["hosted_run"] == pins["run"] and runs["timed_commit"] == pins["revision"], "source")
    check(
        set(edition) == {t + ".json" for t in tiers} | {"pins.json", "REPORT.md", "boundary.json"},
        "grid files",
    )
    for name, digest in edition.items():
        path = study / name
        check(path in tracked and sha(path) == digest, "M17 grid checksum")
    if study_number == 352:
        for name, digest in pins["checks"].items():
            path = study / name
            check(path in tracked and sha(path) == digest, "M17 return observer")
    for t, n in tiers.items():
        path = study / (t + ".json")
        result = runs["results"][t]
        check(ROOT / result["measurements"] == path and pins["records"][t] == sha(path), "grid")
        doc = load(path)
        plan = doc["plan"]
        check(plan["tier"] == t and result["selected_guide"] is (n == 8), "M17 guide")
        check(plan["host"]["revision"] == pins["revision"], "grid build")
        check(len(plan["host"]["cpus"]) == runs["logical_cpus"] == 1, "grid CPU count")
        ref = load(BENCH / f"development290/{t}.json")["reference"]["mosaic"]
        payload = json.dumps(ref, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
        check(plan["digest"] == hashlib.sha256(payload).hexdigest(), "grid science")
        visits = [r["entries"] for r in doc["rounds"]]
        check(len(visits) - 1 == runs["rounds"] == 8, "grid rounds")
        for row in visits:
            check(set(row) == {"stock", "control", "previous", "current"}, "grid roles")
            for item in row.values():
                check(item["restored"] and item["digest"] == plan["digest"], "grid observations")
                check(item["cpus"] == plan["host"]["cpus"], "grid affinity")
            route = row["current"]["clocks"]["route"]
            hits = n * (2 if n == 8 else 1)
            check(route["sampled"] == n + hits and route["projected"] == n, "grid dispatch")
            check(route["hits"] == row["current"]["status"]["fused"] == hits, "grid reuse")
            check(route["retained_bytes"] == 0 and route["restored"], "grid exit")
            if study_number == 352:
                check(row["previous"]["status"]["bounded"] == 0, "previous return test")
                count = row["current"]["status"]["bounded"]
                check(count == result["bounded"] and count >= n * 500_000, "bounded pixels")
        if n == 8:
            check(len(ref["steps"]) == 26 and len(ref["arrays"]) == 6, "M17 guide products")
            check(["wcs.init", "rust", "image", 80] in visits[0]["current"]["calls"], "headers")
        rows = visits[1:]
        times = {arm: [v[arm]["clocks"]["wall"] for v in rows] for arm in rows[0]}
        check(result["median_seconds"] == {k: median(v) / 1e9 for k, v in times.items()}, "wall")
        for key, top, bottom in (
            ("stock", "stock", "current"),
            ("previous", "previous", "current"),
            ("control", "stock", "control"),
        ):
            mid, low, high = result["full_ratios"][key]
            nums = [a / b for a, b in zip(times[top], times[bottom], strict=True)]
            check(low <= mid == median(nums) <= high, "grid paired speed")
            if key == "control":
                check(0.95 <= low <= high <= 1.05, "grid repeat")
        final = [
            v["stock"]["clocks"]["stages"][-1] / v["current"]["clocks"]["stages"][-1] for v in rows
        ]
        check(median(final) == result["final_pass_stock"][0], "grid last pass")
        if study_number == 352:
            first = [
                v["stock"]["clocks"]["stages"][0] / v["current"]["clocks"]["stages"][0]
                for v in rows
            ]
            check(median(first) == result["first_pass_stock"][0], "grid first pass")
        check(
            result["full_ratios"]["stock"][1] < 100 and not project["qualified_100x_vote"], "vote"
        )


def check_specutils(tracked, edition, spec, selected):
    """Only the complete SDSS quickstart is the selected project."""
    from statistics import median

    result = spec["controlled_replay"]
    path = BENCH / "development268/measurements.json"
    prior = path.with_name("first-attempt.json")
    for p, info in (
        (path, edition),
        (prior, edition["initial"]),
        (path.with_name("interrupted.json"), edition["interrupted"]),
    ):
        check(p in tracked and ROOT / info["path"] == p, "Specutils file")
        check(sha(p) == info["sha256"], "Specutils digest")
    data = load(path)
    first = load(prior)
    check(first["failure"]["timed_rounds"] == 0, "initial gate failure")
    recipe = selected["recipe"]
    check(result["measurements"] == edition["path"], "spectroscopy ledger")
    check(result["upstream_commit"] == recipe["commit"] == selected["commit"], "Specutils source")
    check(result["guide_blob"] == recipe["git_blob_sha"], "Specutils source blob")
    check(result["source_lines"] == recipe["source_lines"] == [83, 145], "Specutils lines")
    check(data["environment"]["git_commit"] == result["timed_commit"], "Specutils build")
    (item,) = [r for r in data["records"] if r["case"] == "specutils_quickstart"]
    f = item["fixture"]
    check(f["code_sha256"] == result["code_sha256"], "Specutils code")
    check(f["spectrum_sha256"] == result["spectrum_sha256"], "Specutils SDSS")
    check(f["units"] == result["units"] == 24 and f["plots"] == 2, "Specutils selection")
    check(item["status"] == "passed" and f["scope_inside_clock"], "Specutils clock")
    gate = item["gate"]
    outputs = gate["arrays"]
    check(outputs == first["records"][0]["gate"]["arrays"], "unchanged SDSS outputs")
    control = item["numpy_gate"]["arrays"]
    check(
        outputs["astropy"] == outputs["rastropy"] == control["control"] == control["astropy"],
        "Specutils observations",
    )
    check(len(outputs["astropy"]) == result["observations"] == 12, "Specutils products")
    check(gate["ew"] == result["equivalent_width_angstrom"], "equivalent width")
    check(gate["state"]["equivalent_width"][2] == "Angstrom", "equivalent width unit")
    (call,) = item["dispatch"]
    check(
        call["operation"] == "modeling.polynomial_fit"
        and call["backend"] == "rust"
        and call["calls"] == result["matrices"] == 5,
        "Specutils routing",
    )
    t = item["timings"]
    check(all(len(v["seconds"]) == 21 for v in t.values()), "Specutils samples")
    a, b, c, d = (
        median(t[k]["seconds"]) for k in ("astropy", "astropy_control", "rastropy", "control:numpy")
    )
    check(a / b == item["aa_ratio"] == result["aa_ratio"], "Specutils A/A")
    check(a / c == item["speedup"] == result["speedup"] < 100, "Specutils speed")
    check(d / c == result["numpy_ratio"], "Specutils vectorized control")
    check(item["performance_verdict"] == result["verdict"], "Specutils verdict")
    check(all(r["fixture"]["project_votes"] == 0 for r in data["records"]), "spectroscopy weight")
    check(not spec["qualified_100x_vote"], "Specutils vote")


def check_ccdproc(tracked, edition, ccd, selected):
    """Retain the original guide series, its follow-up and a single project weight."""
    from statistics import median

    path = BENCH / "development267/measurements.json"
    check(path in tracked and ROOT / edition["path"] == path, "CCD measurement path")
    check(sha(path) == edition["sha256"], "CCD measurement digest")
    data = load(path)
    result = ccd["controlled_replay"]
    check(result["measurements"] == edition["path"], "CCD ledger link")
    check(result["timed_commit"] == data["environment"]["git_commit"], "CCD revision")
    check(result["upstream_commit"] == selected["commit"], "CCD source revision")
    recipe = selected["recipe"]
    check(recipe["source_sha256"] == result["source_sha256"], "CCD source")
    check(recipe["line_slice_sha256"] == result["slice_sha256"], "CCD excerpt")
    rows = [r for r in data["records"] if r["case"] == "ccdproc_reduction"]
    check([r["repeats"] for r in rows] == [7, 31], "CCD series")
    for row, summary in zip(rows, result["series"], strict=True):
        f = row["fixture"]
        check(f["blocks"] == result["blocks"] == 31, "CCD statements")
        check(f["guide_sha256"] == result["source_sha256"], "CCD guide")
        check(f["slice_sha256"] == result["slice_sha256"], "CCD lines")
        check(f["code_sha256"] == result["code_sha256"], "CCD code")
        check(row["status"] == "passed" and f["scope_inside_clock"], "CCD scope")
        arrays = row["gate"]["arrays"]
        check(arrays["astropy"] == arrays["rastropy"], "CCD outputs")
        check(len(arrays["astropy"]) == result["observations"] == 62, "CCD observations")
        check(arrays == rows[0]["gate"]["arrays"], "CCD repeatability")
        (dispatch,) = row["dispatch"]
        check(dispatch["operation"] == "ccdproc.cosmicray_median", "CCD call")
        check(
            dispatch["backend"] == "rust" and dispatch["calls"] == result["filters"] == 1,
            "CCD dispatch",
        )
        times = row["timings"]
        check(
            all(len(t["seconds"]) == summary["rounds"] == row["repeats"] for t in times.values()),
            "CCD samples",
        )
        a, b, c = (median(times[k]["seconds"]) for k in ("astropy", "astropy_control", "rastropy"))
        check(a / b == summary["aa_ratio"] == row["aa_ratio"], "CCD A/A")
        check(a / c == summary["speedup"] == row["speedup"] < 100, "CCD speed")
        check(row["performance_verdict"] == summary["verdict"], "CCD verdict")
    check(abs(rows[0]["aa_ratio"] - 1) > 0.05, "CCD initial stability")
    check(rows[0]["performance_verdict"] == "inconclusive", "CCD initial verdict")
    check(all(r["fixture"]["project_votes"] == 0 for r in data["records"]), "CCD weights")
    check(not ccd["qualified_100x_vote"], "CCD vote")


def check_ccd_uncertainties(
    tracked,
    edition,
    ccd,
    *,
    palette=False,
    noise=False,
    missing=False,
    lacosmic=False,
    tiled=False,
    arithmetic=None,
):
    from statistics import mean, median

    study, key = "development284", "uncertainty_replay"
    if palette:
        study, key = "development287", "palette_replay"
    if noise:
        study, key = "development306", "noise_replay"
    if missing:
        study, key = "development313", "missing_errors"
    if lacosmic:
        study, key = "development325", "lacosmic"
    if tiled:
        study, key = "development326", "tiled_detector"
    if arithmetic:
        study, key = (
            f"development{arithmetic}",
            {327: "ccd_arithmetic", 328: "ccd_tiles", 331: "ccd_regions"}[arithmetic],
        )
    path = BENCH / study / "guide.json"
    check(path in tracked and ROOT / edition["path"] == path, "CCD follow-up")
    check(sha(path) == edition["sha256"], "CCD follow-up digest")
    result = ccd[key]
    data = load(path) if lacosmic or tiled or arithmetic else load(path)["guide"]
    check(result["measurements"] == edition["path"], "CCD follow-up link")
    check(result["timed_commit"] == data["host"]["revision"], "CCD build")
    check(data["processes"]["stock"]["input"] == ccd["controlled_replay"]["code_sha256"], "code")
    check(len(data["gate"]["reduction"]["arrays"]) == result["observations"] == 62, "outputs")
    check(
        len(data["samples"]) == result["rounds"] == (40 if arithmetic in (328, 331) else 32),
        "paired rounds",
    )
    times = {}
    arms = ["stock", "control", "previous", "current"]
    if arithmetic in (328, 331):
        arms.append("baseline")
    for arm in arms:
        batches = [r["arms"][arm]["reduction"] for r in data["samples"]]
        check(all(len(batch) == 3 for batch in batches), "guide batch")
        if arm in ("current", "baseline"):
            expected = [1, 5, 3]
            if palette or noise:
                expected = dict(medians=1, errors=[5, 3], palette=0, resolved=0)
                if noise:
                    expected["deviations"] = 1
            if missing:
                expected = [8, 0]
            if lacosmic:
                expected = 5
            if tiled:
                expected = [1, 1, 0]
            if arithmetic:
                expected = [14, 8, 15, 0, 0]
                if arithmetic == 331:
                    expected = [1, 1, 0, *expected]
            check(all(v["route"] == expected for b in batches for v in b), "CCD dispatch")
        times[arm] = [mean(v["wall"] for v in batch) for batch in batches]
        check(median(times[arm]) / 1e9 == result["median_seconds"][arm], "guide median")
    pairs = (("stock", "current"), ("previous", "current"), ("stock", "control"))
    if arithmetic in (328, 331):
        pairs = (*pairs[:2], ("baseline", "current"), pairs[-1])
    for (a, b), ratio in zip(pairs, result["ratios"], strict=True):
        point = median(x / y for x, y in zip(times[a], times[b], strict=True))
        check(ratio["low"] <= point == ratio["ratio"] <= ratio["high"], "paired guide ratio")
    check(result["ratios"][0]["low"] < 100 and not ccd["qualified_100x_vote"], "CCD target")


def check_centroids(tracked, edition, photo):
    """Validate public observations separately from the aperture guide vote."""
    from statistics import median

    folder = BENCH / "development302"
    experiment = photo["tess_centroids"]
    check(experiment["project_votes"] == 0 and not photo["qualified_100x_vote"], "TESS vote")
    check(edition == load(folder / "pins.json"), "TESS file checksums")
    catalog = {"medium", "large", "super"}
    check(set(edition) == catalog | {"series", "exposure", "astropy", "photutils"}, "TESS jobs")
    check(set(experiment["results"]) == set(edition), "TESS records")
    for task, expected in edition.items():
        result = experiment["results"][task]
        path = folder / f"{task}.json"
        check(ROOT / result["measurements"] == path and path in tracked, "TESS path")
        check(sha(path) == expected, "TESS checksum")
        data = load(path)
        check(data["complete"] and data["task"] == task, "TESS task")
        check(data["host"]["revision"] == experiment["timed_commit"], "TESS code")
        groups = data["rounds"]
        check([r["index"] for r in groups] == list(range(13)), "TESS rounds")
        first = groups[0]["samples"]
        count = {"astropy": 16384, "photutils": 16384, "series": 10}.get(task, 1)
        check(sum(first["current"]["calls"].values()) == count, "TESS dispatch")
        arms = {"stock", "control", "current"} | ({"array"} if task in catalog else set())
        for group in groups:
            check(set(group["samples"]) == arms, "TESS methods")
            for visit in group["samples"].values():
                check(visit["observed"] == first["stock"]["observed"], "TESS outputs")
                check(visit["restored"] and not visit["warnings"], "TESS effects")
        rounds = [g["samples"] for g in groups[1:]]
        for key, arm in (("paired_ratio", "current"), ("control_ratio", "control")):
            ratio = median(row["stock"]["wall"] / row[arm]["wall"] for row in rounds)
            check(result[key] == ratio, "TESS " + key)


def check_integration(tracked, edition, photo):
    """Keep a separate sampling method outside the selected aperture guide."""
    from statistics import median

    folder = BENCH / "development301"
    experiments = photo["integrated_gaussians"]
    check(experiments["project_votes"] == 0 and not photo["qualified_100x_vote"], "M67 vote")
    check(edition == load(folder / "pins.json"), "Gaussian measurement pins")
    check(set(edition) == {"medium", "large", "super", "field", "spectrum"}, "Gaussian tasks")
    check(set(experiments["results"]) == set(edition), "Gaussian result set")
    for task, expected in edition.items():
        path = folder / f"{task}.json"
        check(path in tracked and sha(path) == expected, "Gaussian archive")
        data = load(path)
        check(data["complete"] and data["task"] == task, "Gaussian task identity")
        check(experiments["timed_commit"] == data["host"]["revision"], "Gaussian source")
        item = experiments["results"][task]
        check(ROOT / item["measurements"] == path, "Gaussian path")
        rounds = data["rounds"]
        check([r["index"] for r in rounds] == list(range(13)), "Gaussian visits")
        validation = rounds[0]["samples"]
        calls = validation["current"]["calls"]
        count = {"medium": 4, "large": 16, "super": 64}.get(task, 1)
        check(sum(calls.values()) == count, "Gaussian dispatches")
        for r in rounds:
            for arm in ("stock", "control", "current"):
                sample = r["samples"][arm]
                check(sample["observed"] == validation["stock"]["observed"], "Gaussian parity")
                check(sample["restored"] and sample["wall"] > 0, "Gaussian observation")
        times = [r["samples"] for r in rounds[1:]]
        for name, arm in (("paired_ratio", "current"), ("control_ratio", "control")):
            value = median(r["stock"]["wall"] / r[arm]["wall"] for r in times)
            check(value == item[name], "Gaussian " + name)


def check_aperture(tracked, edition, photo):
    """Tie the controlled replay to the selected source and the original project."""
    from statistics import median

    path = BENCH / "development266/measurements.json"
    check(path in tracked and ROOT / edition["path"] == path, "aperture measurement path")
    check(sha(path) == edition["sha256"], "aperture measurement digest")
    data = load(path)
    (item,) = [r for r in data["records"] if r["case"] == "photutils_aperture"]
    recipe = item["fixture"]
    sources = load(EVIDENCE / "source-index.json")["artifacts"]
    check(
        any(
            name.endswith("/aperture.rst") and meta["sha256"] == recipe["guide_sha256"]
            for source in sources
            for name, meta in source["files"].items()
        ),
        "aperture selection",
    )
    result = photo["controlled_replay"]
    check(result["measurements"] == edition["path"], "aperture ledger link")
    check(result["timed_commit"] == data["environment"]["git_commit"], "aperture revision")
    check(result["blocks"] == recipe["blocks"] == 35, "aperture blocks")
    check(result["code_sha256"] == recipe["selected_code_sha256"], "aperture code")
    outputs = item["comparison"]["arrays"]
    check(outputs["astropy"] == outputs["rastropy"], "aperture outputs")
    check(len(outputs["astropy"]) == result["observations"] == 28, "aperture observations")
    (dispatch,) = item["dispatch"]
    check(dispatch["backend"] == "rust" and dispatch["calls"] == result["images"] == 2, "images")
    timings = item["timings"]
    a, b, c = (median(timings[k]["seconds"]) for k in ("astropy", "astropy_control", "rastropy"))
    check(a / b == result["aa_ratio"] == item["aa_ratio"], "aperture control")
    check(a / c == result["speedup"] == item["speedup"], "aperture timing")
    check(abs(a / b - 1) > 0.05 and item["aa_screen"] == "failed", "aperture stability")
    check(item["performance_verdict"] == result["verdict"] == "inconclusive", "aperture verdict")
    check(recipe["project_votes"] == 0 and not photo["qualified_100x_vote"], "aperture vote")


def check_display(tracked, edition, photo):
    """Retain the earlier display measurements and their two original hosts."""

    result = photo["display"]
    path = BENCH / "development296/guide.json"
    check(path in tracked and ROOT / result["path"] == path, "display path")
    check(sha(path) == edition["hosted"], "guide pin")
    replica = path.with_name("replica.json")
    check(replica in tracked and sha(replica) == edition["replica"], "local guide pin")
    run = load(path)
    old = load(ROOT / photo["controlled_replay"]["measurements"])
    (guide,) = [v for v in old["records"] if v["case"] == "photutils_aperture"]
    check(run["inputs"] == {"aperture.rst": guide["fixture"]["guide_sha256"]}, "guide source")
    check(run["host"]["revision"] == result["revision"], "guide revision")
    calls = run["audit"]["current"]["calls"]
    check(
        calls["photutils.datasets.make_model_image:rust:ordered Gaussian stamps"] == 2,
        "guide image count",
    )
    check(
        calls["visualization.AsymmetricPercentileInterval.get_limits:rust:"] == 1,
        "guide percentile count",
    )
    ref = run["audit"]["stock"]["output"]
    check(len(ref) == 28 and ref == load(replica)["audit"]["stock"]["output"], "render match")
    warm, *rounds = run["rounds"]
    check(len(rounds) == result["rounds"] == 20, "display rounds")
    times = {k: [] for k in ("stock", "control", "previous", "current")}
    for group in ({"entries": run["audit"]}, warm, *rounds):
        check(group["entries"].keys() == times.keys(), "display configurations")
        for row in group["entries"].values():
            check(
                row["output"] == ref and row["restored"] and not row["warnings"], "display parity"
            )
    check_display_times(result, photo, rounds)


def check_rendering(tracked, edition, photo):
    """Only the guide carries project weight. Require parity on the same CPU setting."""
    from docs.benchmarks.development354.verify import guide_checks, reference, verify

    path = BENCH / "development354/guide.json"
    result = photo["rendering"]
    check(path in tracked and ROOT / result["path"] == path, "color replay")
    check(sha(path) == edition["rendering"], "color pin")
    run = load(path)
    check(run["host"]["revision"] == result["revision"], "color revision")
    check(len(run["rounds"]) - 1 == result["rounds"] == 24, "color rounds")
    guide_checks()
    verify("guide", run, load(path.with_name("pins.json"))["sources"], reference("guide"))
    check_display_times(result, photo, run["rounds"][1:])


def check_display_times(result, photo, rounds):
    from statistics import median

    times = {k: [] for k in ("stock", "control", "previous", "current")}
    for group in rounds:
        for arm, row in group["entries"].items():
            times[arm].append(row["wall"])
    check(
        result["median_elapsed_s"] == {k: median(v) / 1e9 for k, v in times.items()},
        "display times",
    )
    for a, b in (("stock", "current"), ("previous", "current"), ("stock", "control")):
        ratio = median(x / y for x, y in zip(times[a], times[b], strict=True))
        check(result["median_paired_ratio"][a + "_" + b] == ratio, "display ratios")
    check(
        result["median_paired_ratio"]["stock_current"] < 100
        and not photo["qualified_100x_vote"]
        and not result["full_state_proven"],
        "display vote",
    )


def calls():
    index = EVIDENCE / "source-index.json"
    profile = EVIDENCE / "profile.json"
    imports = load(BENCH / "development211/downstream-imports.json")
    direct = load(BENCH / "development218/direct_calls.json")
    check(sha(profile) == direct["profile"] == imports["profile_sha256"], "survey profile")
    check(sha(index) == direct["source_index"] == imports["index_sha256"], "source index")
    check(sha(BENCH / "development218/direct_calls.py") == direct["driver"], "scanner")
    sources = {k: v for group in load(index)["artifacts"] for k, v in group["files"].items()}
    files = direct["files"]
    check(files == imports["files"] and len(files) == 49, "source inventory")
    projects = {p["id"] for p in load(profile)["projects"]}
    check({m["project"] for m in files.values()} == projects, "project membership")
    for path, meta in files.items():
        check(sources[path]["sha256"] == meta["sha256"], f"source digest for {path}")
    ranking = direct["ranking"]
    check(len({row["target"] for row in ranking}) == len(ranking) == direct["targets"], "targets")
    for row in ranking:
        refs = row["references"]
        check(len(refs) == row["sites"], "call count")
        owners = sorted({ref["project"] for ref in refs})
        check(owners == row["projects"] and len(owners) == row["count"], "project incidence")
        for ref in refs:
            check(files[ref["file"]]["project"] == ref["project"], "call owner")
            check(ref["line"] > 0 and ref["import_line"] > 0 and ref["column"] >= 0, "position")
    check(sum(r["sites"] for r in ranking) == direct["sites"] == 563, "total sites")
    check(sum(r["count"] >= 2 for r in ranking) == 24, "shared targets")
    return len(ranking)


def replay_observations(tracked):
    """Verify the new observations separately from the historical selection."""
    import sys

    root = BENCH / "development264"
    manifest = root / "observations.json"
    check(manifest in tracked, "missing observation manifest")
    edition = next(
        item for item in load(NOTES / "index.json") if item["file"] == "project-results.json"
    )
    supplement = edition["supplement"]
    check(ROOT / supplement["path"] == manifest, "supplement path")
    check(supplement["sha256"] == sha(manifest), "supplement digest")
    sources = {
        p["project"]: p["supplement"]
        for p in load(NOTES / "project-results.json")["projects"]
        if "supplement" in p
    }
    check(set(sources) == {"lenstronomy", "spectral-cube"}, "downstream supplements")
    check(all(ROOT / path in tracked for path in sources.values()), "unpublished supplement")
    files = load(manifest)["sha256"]
    expected = {
        f"raw/{arm}-{label}.json" for arm in ("stock", "reuse") for label in ("original", "a", "b")
    }
    expected.update(
        f"raw/radio-{arm}-{label}.json" for arm in ("stock", "scoped") for label in ("a", "b")
    )
    check(set(files) == expected, "observation matrix")
    for name, digest in files.items():
        path = root / name
        check(path in tracked and sha(path) == digest, f"observation digest {name}")
    for recipe in ("lensing", "radio"):
        directory = root / recipe
        for filename in ("compare.py", "replay.py", "uv.lock", "pyproject.toml"):
            check(directory / filename in tracked, f"missing {recipe} {filename}")
    # report.py runs both comparisons, checks the model grids, and re-derives
    # all five plot series without importing the notebook dependencies.
    subprocess.run(
        [sys.executable, "-B", "-S", "report.py"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        check=True,
    )
    return len(files)


def check_inventory():
    """Keep the fixed API selection and README counts separate from project votes."""
    data = (DOCS / "api-inventory.md").read_text()
    rows = re.findall(r"^\| (\d+) \| [^|]+ \| ([GPR]) \|", data, re.MULTILINE)
    check(sorted(int(i) for i, _ in rows) == list(range(1, 104)), "API inventory ids")
    direct, partial, reference = (sum(route == tag for _, route in rows) for tag in "GPR")
    check(
        f"{direct} G rows, {partial} P rows and {reference} R rows" in data,
        "API inventory counts",
    )
    readme = " ".join((ROOT / "README.md").read_text().split())
    check(
        f"Of the {len(rows)} entries in the [API inventory](docs/api-inventory.md), "
        f"{direct} have a guarded native path, {partial} can use native work for part "
        f"of the operation, and {reference} delegate entirely to Astropy." in readme,
        "README inventory counts",
    )


def main():
    # Only the index can tell an ignored local artifact from a published one.
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    tracked = {ROOT / name for name in names.decode().split("\0") if name}
    tracked.update(
        parent for path in tuple(tracked) for parent in path.parents if parent.is_relative_to(ROOT)
    )
    check_inventory()
    n = links(tracked)
    count, votes = reports(tracked)
    workers = replay_observations(tracked)
    print(
        f"{count} records, {n} local links, {calls()} call targets, "
        f"{workers} replay workers, {votes}/10 qualified projects"
    )


if __name__ == "__main__":
    main()
