"""Check installed failures and replay with the missing upstream astronomy data."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import hierarc

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INSTALLED = Path(hierarc.__file__).parents[1]
REV = "9642a1206fbaf4ab5780843095850e28ec18375d"
BASE = f"https://raw.githubusercontent.com/sibirrer/hierarc/{REV}/hierarc/Data/"


def fixture_files(cache):
    lines = (HERE / "assets.sha256").read_text().splitlines()
    if len(lines) != 6:
        raise ValueError("fixture count")
    for line in lines:
        digest, name = line.split()
        path = cache / name
        if not path.resolve().is_relative_to(cache.resolve()):
            raise ValueError(name)
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            raw = subprocess.check_output(
                ["curl", "--proto", "=https", "-fsSL", "--retry", "3", BASE + str(Path(name))]
            )
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(name)
            with path.open("xb") as stream:
                stream.write(raw)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
        yield name, path


def check(folder, enabled):
    docs = []
    for name in ("stock", "scoped"):
        target = folder / (name + ".json")
        doc = json.loads(target.read_bytes())
        docs.append(doc)
    rows = docs[0]["observations"]
    if len(rows) != 9 or rows != docs[1]["observations"]:
        raise ValueError("status, exception, warnings or random state differ")
    failures = {k: v["exception"] for k, v in rows.items() if v["exception"]}
    expected = (
        {}
        if enabled
        else {
            "cosmo_likelihood.test_kde_likelihood_integration": "Planck/base/",
            "cosmo_likelihood.test_sne_likelihood_integration": "SNe/pantheon_",
        }
    )
    if failures.keys() != expected.keys() or any(
        failures[k][0] != "FileNotFoundError" or path not in failures[k][1]
        for k, path in expected.items()
    ):
        raise ValueError(failures)
    prefix = "hierarc.LensLikelihood.lens_log_likelihood:"
    if docs[0]["dispatch"] or docs[1]["dispatch"] != {
        prefix + "rust:flat distance grid": 3,
        prefix + "hierarc:reference": 8,
    }:
        raise ValueError("unexpected routing")
    return docs[1]


def run(folder, cache, enabled):
    site = folder / "site"
    folder.mkdir()
    if enabled:
        module = site / "hierarc"
        shutil.copytree(INSTALLED / "hierarc", module, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(INSTALLED / "test/test_Likelihood", site / "test/test_Likelihood")
        for name, path in fixture_files(cache):
            dest = module / "Data" / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, dest)
    imports = [str(ROOT / "src")]
    if enabled:
        imports.insert(0, str(site))
    for name in ("stock", "scoped"):
        command = [
            sys.executable,
            "-Bs",
            str(HERE / "upstream.py"),
            name,
            str(folder / (name + ".json")),
        ]
        subprocess.run(
            command, check=True, env=dict(os.environ, PYTHONPATH=os.pathsep.join(imports))
        )
    return check(folder, enabled)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--installed-only", action="store_true")
    args = parser.parse_args()
    saved = json.loads((HERE / "upstream.json").read_bytes())
    with tempfile.TemporaryDirectory() as temp:
        for case in ("installed", "restored"):
            if case == "restored" and args.installed_only:
                break
            if run(Path(temp) / case, args.cache, case == "restored") != saved[case]:
                raise ValueError("changed observations for " + case)
            print("Reproduced", case)
