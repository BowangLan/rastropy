"""Inspect Python source from the ten profiled releases. No package code is executed."""

import argparse
import collections
import hashlib
import importlib.util
import json
import subprocess
import tarfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
PROFILE = HERE.parents[1] / "workflow-evidence/profile.json"
PREVIOUS = HERE.parent / "development218/direct_calls.py"
INDEX = HERE / "releases.json"
spec = importlib.util.spec_from_file_location("survey_roots", PREVIOUS)
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def get(url):
    assert urlsplit(url).hostname in ("pypi.org", "files.pythonhosted.org")
    return subprocess.check_output(
        [
            "curl",
            "--max-time",
            "100",
            "--max-filesize",
            "140000000",
            "--retry",
            "2",
            "--proto",
            "=https",
            "--fail",
            "--silent",
            "--show-error",
            url,
        ]
    )


def acquire(folder):
    folder.mkdir(parents=True, exist_ok=True)
    locked = json.loads(INDEX.read_bytes()) if INDEX.exists() else None
    records = {}
    for entry in json.loads(PROFILE.read_bytes())["projects"]:
        name = entry["project"].lower()
        version = entry["release"]
        if isinstance(version, dict):
            version = version["tag"]
        version = version.removeprefix("v")
        registry = f"https://pypi.org/pypi/{name}/{version}/json"
        if locked:
            row = locked[name]
            assert row["registry"] == registry and row["version"] == version
        else:
            release = json.loads(get(registry))
            (source,) = [r for r in release["urls"] if r["packagetype"] == "sdist"]
            assert not source["yanked"] and source["filename"].endswith(".tar.gz")
            row = dict(
                registry=registry,
                version=version,
                url=source["url"],
                filename=source["filename"],
                size=source["size"],
                sha256=source["digests"]["sha256"],
            )
        assert Path(row["filename"]).name == row["filename"] and urlsplit(row["url"]).path.endswith(
            "/" + row["filename"]
        )
        target = folder / row["filename"]
        raw = target.read_bytes() if target.exists() else get(row["url"])
        assert sha(raw) == row["sha256"] and len(raw) == row["size"]
        if not target.exists():
            target.write_bytes(raw)
        records[name] = row
        print(name, version, len(raw), flush=True)
    assert len(records) == 10
    if not locked:
        save(INDEX, records)
    return records


def included(path, package):
    folders = path.split("/")
    if folders[0] == "src":
        folders = folders[1:]
    return (
        len(folders) > 1
        and folders[0].lower() == package.replace("-", "_")
        and set(folders[:-1]).isdisjoint(
            {"test", "tests", "docs", "examples", "extern", "_vendor", "benchmarks", "testing"}
        )
        and path.endswith(".py")
        and not folders[-1].startswith("test_")
        and folders[-1] != "conftest.py"
    )


def scan(folder, records):
    hits = collections.defaultdict(list)
    files = {}
    for name, record in records.items():
        found = {}
        with tarfile.open(folder / record["filename"], mode="r:gz") as source:
            for member in source:
                if not member.isfile():
                    continue
                _, _, path = member.name.partition("/")
                if not included(path, name):
                    continue
                assert member.size < 10**7 and path not in found and ".." not in Path(path).parts
                raw = source.extractfile(member).read()
                found[path] = sha(raw)
                for target, site in reader.calls(raw, path):
                    hits[target].append(dict(project=name, **site))
        assert found, name
        print(name, len(found), "modules", flush=True)
        files[name] = found
    ranking = []
    for target, sites in hits.items():
        owners = sorted({r["project"] for r in sites})
        ranking.append(
            dict(
                target=target,
                projects=owners,
                count=len(owners),
                sites=len(sites),
                references=sites,
            )
        )
    ranking.sort(key=lambda r: (-r["count"], -r["sites"], r["target"]))
    return dict(
        profile=sha(PROFILE.read_bytes()),
        index=sha(INDEX.read_bytes()),
        scanner=sha(PREVIOUS.read_bytes()),
        driver=sha(Path(__file__).read_bytes()),
        files=files,
        targets=len(ranking),
        sites=sum(r["sites"] for r in ranking),
        ranking=ranking,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    result = scan(args.folder, acquire(args.folder))
    save(args.output, result)
    print(result["targets"], result["sites"])
