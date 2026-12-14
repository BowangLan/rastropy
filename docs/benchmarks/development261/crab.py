"""Run a local H.E.S.S. event list through adaptive time and energy histograms."""

import hashlib
import json
import sys
import urllib.request
import warnings
from contextlib import nullcontext
from pathlib import Path

OBS = {
    23523: "a661f489cd2241ebdafbda8f40c59f1ae76fe2b9331ccf6b25dede3751dbc08c",
    23526: "fee41e52877cf4faf907ff1bb80c8db1f70d85e12e97fb65b8d6968b18b164cd",
    23559: "27dc9e51e3592adbc15817137b41e806a0a32ab00cc4826c4df01d22ebdd5c28",
    23592: "79df8ee6bece9b2ee01760091e2cbe70b7d20026094308aace0b10f471dfa230",
}
BASE = (
    "https://raw.githubusercontent.com/gammapy/gammapy-data/"
    "ee0df6ec99ae854b4f6ced884574782103e0d7b5/hess-dl3-dr1/data/"
)


def inputs(folder, fetch):
    if fetch:
        folder.mkdir(parents=True, exist_ok=True)
    for obs, expected in OBS.items():
        path = folder / f"hess_dl3_dr1_obs_id_{obs:06d}.fits.gz"
        if fetch and not path.exists():
            with urllib.request.urlopen(BASE + path.name, timeout=90) as source:
                payload = source.read()
            assert hashlib.sha256(payload).hexdigest() == expected
            with path.open("xb") as stream:
                stream.write(payload)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
        yield path


def digest(x):
    return [str(x.dtype), list(x.shape), hashlib.sha256(x.tobytes()).hexdigest()]


def run(path):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        event_list = EventList.read(path)
        energy = event_list.energy
        time = event_list.time
        elapsed = (time - time.min()).to_value("s")
        before = [digest(energy.value), digest(time.jd1), digest(time.jd2)]
        fig = plt.figure(figsize=(8, 3), dpi=90)
        try:
            first, second = fig.subplots(1, 2)
            energy_bins = bayesian_blocks(energy.to_value("TeV"))
            assert event_list.plot_energy(ax=first, bins=energy_bins) is first
            counts, times, patches = hist(elapsed, bins="blocks", ax=second)
            assert counts.sum() == len(event_list)
            fig.canvas.draw()
            pixels = hashlib.sha256(fig.canvas.buffer_rgba()).hexdigest()
        finally:
            plt.close(fig)
        after = [
            digest(event_list.energy.value),
            digest(event_list.time.jd1),
            digest(event_list.time.jd2),
        ]
        assert before == after
    return dict(
        rows=len(event_list),
        inputs=before,
        energy_edges=digest(energy_bins),
        time_edges=digest(times),
        counts=digest(counts),
        patches=len(patches),
        pixels=pixels,
        warnings=[[w.category.__name__, str(w.message)] for w in seen],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    mode, folder = sys.argv[1:]
    assert mode in ("fetch", "A", "C")
    files = list(inputs(Path(folder), mode == "fetch"))
    if mode == "fetch":
        raise SystemExit(0)
    import astropy
    import gammapy
    import matplotlib
    import matplotlib.pyplot as plt
    import numpy as np
    from astropy.stats import bayesian_blocks
    from astropy.utils import iers
    from astropy.visualization import hist
    from gammapy.data import EventList

    iers.conf.auto_download = False
    assert matplotlib.get_backend().lower() == "agg"
    assert gammapy.__version__ == "2.2" and astropy.__version__ == "7.2.4"
    if mode == "C":
        import rastropy as r

        scope = r.accelerate_bayesian_blocks()
        capture = r.capture_dispatch()
    else:
        scope = capture = nullcontext()
    with scope, capture as calls:
        outcomes = [run(path) for path in files]
    if mode == "C":
        assert calls["stats.bayesian_blocks", "rust", ""] == 2 * len(files), calls
        print(calls, file=sys.stderr)
    else:
        assert "rastropy" not in sys.modules
    print(
        json.dumps(
            dict(
                astropy=astropy.__version__,
                numpy=np.__version__,
                gammapy=gammapy.__version__,
                matplotlib=matplotlib.__version__,
                outputs=outcomes,
            ),
            indent=2,
        )
    )
