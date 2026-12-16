"""Run a balanced matched comparison, one preassigned order per host."""

import hashlib
import json
import os
import platform
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ARMS = ("stock", "control", "current")
ORDERS = ("ABC", "BCA", "CAB", "CBA", "ACB", "BAC")
ROLES = dict(zip("ABC", ARMS, strict=True))
FILES = (
    "worker.py",
    "run.py",
    "products.py",
    "capture.py",
    "measure.sh",
    "METHOD.md",
    "checkpoints.json",
    "inputs.json",
    "consumer/pyproject.toml",
    "consumer/uv.lock",
)
IMPLEMENTATION = (
    "rust/src/asimov.rs",
    "rust/src/lib.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_gammapy_sensitivity.py",
    "src/rastropy/_config.py",
    "Cargo.lock",
    "Cargo.toml",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    paths = [HERE / f for f in FILES] + [ROOT / f for f in IMPLEMENTATION]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def download(folder):
    for name, (url, want) in json.loads((HERE / "inputs.json").read_bytes()).items():
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            subprocess.run(["curl", "-fsSL", "--retry", "4", "-o", str(dest), url], check=True)
        if sha(dest) != want:
            raise ValueError("Input checksum mismatch for " + name)


def evaluate(out, index):
    inputs = Path(os.environ["GAMMAPY_DATA"])
    download(inputs)
    site = out / "site"
    (native,) = site.glob("rastropy/_native*.so")
    (wheel,) = (out / "wheels").glob("*.whl")
    for name in ("_gammapy_sensitivity.py", "__init__.py", "_config.py"):
        assert sha(site / "rastropy" / name) == sha(ROOT / "src" / "rastropy" / name)
    info = dict(
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        sources=sources(),
        native=sha(native),
        wheel=sha(wheel),
        python=sys.version,
        packages={d.name: d.version for d in distributions()},
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        platform=platform.platform(),
        affinity=sorted(os.sched_getaffinity(0)),
        job=os.environ.get("GITHUB_RUN_ID"),
        slot=index,
    )
    assert len(info["affinity"]) == 1
    raw = out / "raw"
    raw.mkdir()
    results = []
    for phase in ("warm", "timed"):
        for key in ORDERS[index]:
            role = ROLES[key]
            dest = out / (phase + "-" + role)
            dest.mkdir()
            with (dest / "stdout").open("xb") as stdout, (dest / "stderr").open("xb") as stderr:
                proc = subprocess.run(
                    [sys.executable, "-sB", str(HERE / "worker.py"), role, str(site)],
                    cwd=dest,
                    stdout=stdout,
                    stderr=stderr,
                )
            if proc.returncode:
                print((dest / "stderr").read_text()[-2000:], flush=True)
                proc.check_returncode()
            row = json.loads((dest / "result.json").read_bytes())
            row["phase"] = phase
            row["observed"].update({k: sha(dest / k) for k in ("stdout", "stderr")})
            (raw / (dest.name + ".json")).write_text(
                json.dumps(row, sort_keys=True, allow_nan=False)
            )
            assert row["role"] == role and row["native"] == (info["native"] if key == "C" else None)
            print(
                phase,
                role,
                round(sum(t[0] for t in row["times"]) / 1e9, 4),
                row["calls"],
                flush=True,
            )
            results.append(row)
    assert info["sources"] == sources()
    report = dict(info=info, results=results)
    (out / "measurements.json").write_text(
        json.dumps(report, sort_keys=True, allow_nan=False) + "\n"
    )
    for row in results:
        if row["observed"] != results[0]["observed"]:
            raise ValueError(
                [k for k, v in row["observed"].items() if v != results[0]["observed"][k]]
            )
        if row["role"] == "current":
            assert sum(v for k, v in row["calls"].items() if "|rust|" in k) > 0


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    evaluate(Path(sys.argv[1]).resolve(), int(sys.argv[2]))
