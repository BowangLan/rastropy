"""Build an opt-in Astropy 8 source tree with the existing two time-series implementations."""

import argparse
import ast
import shutil
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PYTHON = (
    "_config.py",
    "_compat.py",
    "_timeseries_checks.py",
    "stats/_events.py",
    "_bls_scope.py",
    "_probe.py",
    "_demo.py",
    "_demo_observations.py",
    "_demo_report.py",
    "_profile.py",
    "__main__.py",
    "benchmark.py",
    "_benchmark_report.py",
)
EXPORTS = ("accelerate_bayesian_blocks", "accelerate_transit_search")
STATS = '''"""Direct Bayesian Blocks acceleration. All other exports come from Astropy."""

from astropy import stats as _reference

from rastropy._compat import cache_loaded_aliases

from ._events import bayesian_blocks as bayesian_blocks

cache_loaded_aliases(_reference)
__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
'''


def package(version):
    """Take the public Python functions verbatim, without importing the working tree."""
    source = (ROOT / "src/rastropy/__init__.py").read_text()
    functions = {
        node.name: node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)
    }
    parts = [
        f'''"""Opt-in time-series preview for Astropy 8.0.3."""

import importlib as _importlib

import astropy as _astropy

from ._compat import install_aliases as _install_aliases
from ._config import capture_dispatch as capture_dispatch
from ._config import use_backend as use_backend

__version__ = "{version}"
__astropy_version__ = _astropy.__version__
_TIMESERIES_REFERENCE = "8.0.3"
__all__ = list(_astropy.__all__) + [
    "accelerate_bayesian_blocks",
    "accelerate_transit_search",
    "capture_dispatch",
    "use_backend",
]
_install_aliases()'''
    ]
    for name in (*EXPORTS, "__getattr__", "__dir__"):
        fn = functions[name]
        if fn.decorator_list:
            raise ValueError(f"check decorators for {name}")
        parts.append(ast.get_source_segment(source, fn))
    result = "\n\n\n".join(parts) + "\n"
    ast.parse(result)
    return result


def stage(folder):
    """Copy only selected sources to a new directory. Keep Rust dependencies locked."""
    folder.mkdir(parents=True)
    for name in ("pyproject.toml", "uv.lock", "README.md"):
        shutil.copyfile(HERE / name, folder / name)
    project = tomllib.loads((HERE / "pyproject.toml").read_text())["project"]
    source = tomllib.loads((ROOT / "Cargo.toml").read_text())["package"]
    version = project["version"]
    if version != source["version"] + "+astropy8":
        raise ValueError("preview version and source release differ")
    for name in ("Cargo.toml", "Cargo.lock"):
        cargo = (ROOT / name).read_text()
        old = f'name = "rastropy-native"\nversion = "{source["version"]}"'
        if cargo.count(old) != 1:
            raise ValueError(f"cannot identify the root package in {name}")
        updated = cargo.replace(old, f'name = "rastropy-native"\nversion = "{version}"')
        (folder / name).write_text(updated)
    files = [
        "LICENSE",
        "build.rs",
        "scripts/build_sdist.py",
        "scripts/verify_wheel.py",
        "src/rastropy/THIRD_PARTY_NOTICES.txt",
        *("src/rastropy/" + f for f in PYTHON),
        *(f.relative_to(ROOT) for f in sorted((ROOT / "rust").rglob("*.rs"))),
    ]
    for name in files:
        dest = folder / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / name, dest)
    package_dir = folder / "src/rastropy"
    (package_dir / "__init__.py").write_text(package(version))
    (package_dir / "stats/__init__.py").write_text(STATS)
    return folder


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    print(stage(p.parse_args().destination))
