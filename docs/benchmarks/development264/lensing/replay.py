"""Replay the pinned cosmography notebook in a fresh process, without pip or a GUI."""

import argparse
import contextlib
import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import sys
import warnings
from pathlib import Path
from time import perf_counter_ns as clock

NOTEBOOK = "5261c41a7ebe1ccf50865a741bf3daeb326c32fdd09a67132a3c5c5cf109ab6c"
MISSING = "'KDELikelihood' object has no attribute 'logLikelihood'"
PACKAGES = (
    "astropy",
    "numpy",
    "scipy",
    "hierarc",
    "lenstronomy",
    "emcee",
    "corner",
    "matplotlib",
    "pandas",
    "numba",
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def program(path):
    raw = path.read_bytes()
    if sha(raw) != NOTEBOOK:
        raise ValueError("Unexpected notebook bytes")
    cells = ["".join(c["source"]) for c in json.loads(raw)["cells"]]
    imports, init = cells[2].split("# define a cosmology")
    imports = "import lenstronomy, hierarc\n" + imports[imports.index("from lenstronomy") :]
    sampling, plot = cells[4].split("corner.corner(")
    return [
        compile(src, f"<{label}>", "exec")
        for label, src in [
            ("setup", cells[1].replace("%matplotlib inline", "") + "\n" + imports),
            ("mock", init + "\n" + cells[3]),
            ("sample", sampling),
            ("plot", "corner.corner(" + plot),
        ]
    ]


@contextlib.contextmanager
def kde_alias(cls, enabled):
    if hasattr(cls, "logLikelihood"):
        raise ValueError("Expected lenstronomy 1.14.1 API")
    if enabled:
        cls.logLikelihood = cls.log_likelihood
    try:
        yield
    finally:
        if enabled:
            del cls.logLikelihood


def array(a):
    return {
        "shape": a.shape,
        "strides": a.strides,
        "dtype": a.dtype.str,
        "writable": a.flags.writeable,
        "sha256_c": sha(a.tobytes(order="C")),
    }


def random_state(np):
    alg, state, pos, cached, gaussian = np.random.get_state()
    return [alg, array(state), pos, cached, gaussian.hex()]


def observe(ns, failure):
    np = ns["np"]
    observed = {
        "failure": failure,
        "rng": random_state(np),
        "mock": [
            {k: array(v) if isinstance(v, np.ndarray) else v for k, v in row.items()}
            for row in ns["kwargs_lens_list"]
        ],
        "model": repr(ns["cosmo"]),
        "critical_density0": ns["cosmo"].critical_density0.value.item().hex(),
        "labels": ns["mcmc_sampler"].param_names(latex_style=True),
        "outputs_present": sorted(k for k in ("mcmc_samples", "log_prob_cosmo") if k in ns),
        "figures": ns["plt"].get_fignums(),
    }
    if failure is None:
        chain, logp = ns["mcmc_samples"], ns["log_prob_cosmo"]
        if chain.shape != (10000, 2) or logp.shape != (10000,):
            raise ValueError("Unexpected output dimensions")
        if not np.isfinite(chain).all() or not np.isfinite(logp).all():
            raise ValueError("Non-finite samples or likelihoods")
        fig = ns["plt"].gcf()
        observed.update(
            chain=array(chain),
            logp=array(logp),
            pixels=array(np.asarray(fig.canvas.buffer_rgba())),
            percentiles=np.percentile(chain, [16, 50, 84], axis=0).tolist(),
        )
    return observed


def run(path, backend, alias):
    setup, mock, sample, plot = program(path)
    ns = {}
    failure = None
    with warnings.catch_warnings(record=True) as caught:
        start = clock()
        exec(setup, ns)
        from lenstronomy.Cosmo.kde_likelihood import KDELikelihood

        if backend == "stock":
            scope = contextlib.nullcontext
        else:
            from rastropy import reuse_density_units as scope
        cls = ns["FlatLambdaCDM"]
        prior = vars(cls).get("critical_density0")
        with kde_alias(KDELikelihood, alias):
            begin = clock()
            with scope() as stats:
                exec(mock, ns)
                generated = clock()
                try:
                    exec(sample, ns)
                except AttributeError as exc:
                    if alias or str(exc) != MISSING:
                        raise
                    failure = [type(exc).__name__, str(exc)]
                else:
                    if not alias:
                        raise ValueError("Expected the original KDE method failure")
                sampled = clock()
                if alias:
                    exec(plot, ns)
                    ns["plt"].gcf().canvas.draw()
            end = clock()
        if vars(cls).get("critical_density0") is not prior or hasattr(
            KDELikelihood, "logLikelihood"
        ):
            raise ValueError("Binding restoration failed")
        if backend == "stock" and "rastropy" in sys.modules:
            raise ValueError("Contaminated stock process")
        observation = observe(ns, failure)
        observation["warnings"] = [[w.category.__name__, str(w.message)] for w in caught]
    return {
        "backend": backend,
        "alias": alias,
        "source": NOTEBOOK,
        "runner": sha(Path(__file__).read_bytes()),
        "lock": sha(Path(__file__).with_name("uv.lock").read_bytes()),
        "environment": {
            "python": platform.python_version(),
            "machine": platform.machine(),
            "affinity": sorted(os.sched_getaffinity(0)),
            "versions": {p: importlib.metadata.version(p) for p in PACKAGES},
            "settings": {
                k: os.environ.get(k)
                for k in (
                    "PYTHONHASHSEED",
                    "OMP_NUM_THREADS",
                    "OPENBLAS_NUM_THREADS",
                    "MKL_NUM_THREADS",
                    "RAYON_NUM_THREADS",
                    "NUMEXPR_NUM_THREADS",
                    "MPLBACKEND",
                    "TZ",
                    "SOURCE_DATE_EPOCH",
                )
            },
        },
        "ns": {
            "setup": begin - start,
            "mock_entry": generated - begin,
            "sampler": sampled - generated,
            "plot_exit": end - sampled,
            "total": end - begin,
        },
        "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "dispatch": None if stats is None else stats.snapshot(),
        "observed": observation,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notebook", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--backend", choices=("stock", "reuse"), required=True)
    parser.add_argument("--alias", action="store_true", help="Bridge the KDE method rename")
    args = parser.parse_args()
    report = run(args.notebook, args.backend, args.alias)
    with args.output.open("x") as stream:
        print(json.dumps(report, sort_keys=True, allow_nan=False, indent=2), file=stream)
