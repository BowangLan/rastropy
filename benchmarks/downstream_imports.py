"""Audit imports in the ten selected downstream projects without executing their source."""

import argparse
import ast
import hashlib
import importlib
import json
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

try:
    from pytest import skip
except ImportError:
    OPTIONAL_SKIP = ()
else:
    # Astropy wcsaxes calls pytest.importorskip at ordinary import time.
    OPTIONAL_SKIP = (skip.Exception,)

UNAVAILABLE = (AttributeError, ImportError, ValueError, *OPTIONAL_SKIP)

DOCS = Path(__file__).resolve().parents[1] / "docs"
PROFILE = "d3e1ab78e4bfd705681e8250cc41086e0e8fd0c9814a748b7384626ab586edb5"
INDEX = "4fa5c195b820f3b091cb8dd892e3a13339b8c7549996f2dc8d66441fe98d8b5d"
SITES = "1712bc492fdb41336f90f454dfe85a18c29407c99fede1f24966e27054eae67e"
# The pinned Specutils extract ends inside the next function's docstring.
# Line 160 ends the preceding top-level function. The complete upstream
# file at the pinned commit has the same absolute Astropy imports (lines 6-9).
PREFIX = "spectroscopy-radio/sources/specutils/specutils/fitting/fitmodels.py"


def checked(data, expected, path):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected bytes in {path}")
    return data


def imports(source, path):
    """Emit literal absolute import targets, including conditional and local imports."""
    for node in ast.walk(ast.parse(source, filename=path)):
        if isinstance(node, ast.Import):
            targets = [(alias.name, "") for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            targets = [(node.module, alias.name) for alias in node.names]
        else:
            continue
        for module, name in targets:
            if module.split(".")[0] == "astropy":
                yield module, name, node.lineno


def package_prefix(project):
    group = project["source_group"]
    name = project["repository"].split("/")[-1]
    if group == "time-domain":
        return f"{group}/retained/{project['repository']}/{project['commit']}/"
    if group == "spectroscopy-radio" and name in ("spectral-cube", "sunpy"):
        return f"{group}/sources/selected-stable/{name}/"
    return f"{group}/sources/{name}/"


def inventory(evidence):
    def read(file, sha):
        return json.loads(checked((evidence / file).read_bytes(), sha, file))

    projects = read("profile.json", PROFILE)["projects"]
    files, sites = {}, defaultdict(list)
    groups = read("source-index.json", INDEX)["artifacts"]
    # Public checkouts carry the exact AST hits, without redistributing the
    # downstream packages. A partial or changed archive set must still fail.
    if not any((evidence / group["archive"]).exists() for group in groups):
        frozen = read("import-sites.json", SITES)
        files = frozen["files"]
        sites = {(m, n): refs for m, n, refs in frozen["sites"]}
        if {v["project"] for v in files.values()} != {p["id"] for p in projects}:
            raise ValueError("Missing project in frozen inventory")
        return projects, files, sites
    for group in groups:
        path = evidence / group["archive"]
        checked(path.read_bytes(), group["archive_sha256"], path)
        with tarfile.open(path) as archive:
            for project in projects:
                if project["source_group"] != group["id"]:
                    continue
                prefix = package_prefix(project)
                selected = [
                    p
                    for p in group["files"]
                    if p.startswith(prefix) and p.endswith(".py") and Path(p).name != "setup.py"
                ]
                if not selected:
                    raise ValueError(f"No retained modules for {prefix}")
                for p in sorted(selected):
                    sha = group["files"][p]["sha256"]
                    member = archive.getmember(p)
                    if not member.isfile() or p in files:
                        raise ValueError(f"Expected one regular source file for {p}")
                    data = checked(archive.extractfile(member).read(), sha, p)
                    files[p] = {"project": project["id"], "sha256": sha}
                    if p == PREFIX:
                        data = b"".join(data.splitlines(keepends=True)[:160])
                        files[p]["parsed_through_line"] = 160
                    for module, name, line in imports(data, p):
                        sites[module, name].append(dict(file=p, line=line))
    if {v["project"] for v in files.values()} != {p["id"] for p in projects}:
        raise ValueError("Missing project in source inventory")
    return projects, files, sites


def resolve(module, name):
    """Use ordinary module and from-list lookup without executing any downstream code."""
    if not name:
        return importlib.import_module(module)
    if name == "*":
        raise ValueError("Star import requires separate analysis")
    parent = __import__(module, fromlist=(name,))
    return getattr(parent, name)


def compare(module, name):
    values = []
    errors = {}
    for package in ("astropy", "rastropy"):
        try:
            values.append(resolve(package + module[len("astropy") :], name))
        except UNAVAILABLE as exc:
            errors[package] = {"class": type(exc).__name__, "message": str(exc)}
    if "astropy" in errors:
        return "reference_unavailable", errors
    if errors:
        return "replacement_unavailable", errors
    return ("shared" if values[0] is values[1] else "distinct"), errors


def incidence(rows):
    """Unify both units import forms and count each project once per dotted target."""
    owners = defaultdict(set)
    for row in rows:
        path = row["module"]
        if row["member"]:
            path += "." + row["member"]
        owners[path].update(row["projects"])
    return [
        dict(target=path, projects=sorted(ids), project_count=len(ids))
        for path, ids in sorted(owners.items(), key=lambda item: (-len(item[1]), item[0]))
    ]


def audit():
    import astropy

    import rastropy

    evidence = DOCS / "workflow-evidence"
    projects, files, sites = inventory(evidence)
    rows = []
    for (module, name), references in sorted(sites.items()):
        owners = sorted({files[r["file"]]["project"] for r in references})
        result, errors = compare(module, name)
        rows.append(
            dict(
                module=module,
                member=name or None,
                projects=owners,
                project_count=len(owners),
                resolution=result,
                errors=errors,
                sites=references,
            )
        )
    rows.sort(key=lambda r: (-r["project_count"], r["module"], r["member"] or ""))
    counts = Counter(r["resolution"] for r in rows)
    return dict(
        profile_sha256=PROFILE,
        index_sha256=INDEX,
        inventory_source="archives" if (evidence / "imaging.source.tar.gz").exists() else "sites",
        astropy=astropy.__version__,
        rastropy=rastropy.__version__,
        project_count=len(projects),
        file_count=len(files),
        literal_sites=sum(len(v) for v in sites.values()),
        distinct_targets=len(rows),
        resolution_counts=dict(counts),
        project_incidence=incidence(rows),
        files=files,
        targets=rows,
        scope=(
            "Selected Python files only. Conditional imports retained. No usage frequency, "
            "call parity, native coverage or speed inferred. Private names included."
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit()
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    summary = {
        k: v for k, v in result.items() if k not in ("targets", "files", "project_incidence")
    }
    print(json.dumps(summary))
