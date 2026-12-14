"""Timestamp construction from an asynchronous survey's UTC exposure clock."""

CASE = "time_datetime64_input"
SIZES = dict(smoke=2048, medium=100000, large=1000000, super=4194304, huge=10000000)


def estimate(tier):
    if tier not in SIZES:
        return float(1 << 31), True
    return 400 + SIZES[tier] * 324 / 2**20, tier in ("large", "super", "huge")


def generate(tier, seed):
    import numpy as np

    rng = np.random.default_rng(seed)
    n = SIZES[tier]
    start = np.datetime64("2016-12-30T00:00:00", "ns")
    # Increasing, irregular arrival times covering four UTC dates. NumPy
    # cannot spell 23:59:60, but normalization must still reflect that day.
    step = 4 * 86_400_000_000_000 // n
    tick = np.arange(n, dtype=np.int64) * step
    tick += rng.integers(0, step, size=n)
    tick[0] = 0
    tick[n // 2 - 1 : n // 2 + 2] = 2 * 86_400_000_000_000 + np.arange(-1, 2, dtype=np.int64)
    return start + tick


def direct_erfa(x):
    """Vectorized control using ERFA per row and Astropy day_frac."""
    import erfa
    import numpy as np
    from astropy.time.utils import day_frac

    days, rem = np.divmod(x.view(np.int64), 86_400_000_000_000)
    y, m, d, _ = erfa.jd2cal(2440587.5, days)
    second, ns = np.divmod(rem, 1_000_000_000)
    a, b = erfa.dtf2d(
        b"UTC",
        y,
        m,
        d,
        (second // 3600).astype("i4"),
        (second // 60 % 60).astype("i4"),
        second % 60 + ns / 1e9,
    )
    jd1, jd2 = day_frac(a, b)
    # The output contract here consists of the two normalized numeric
    # arrays. Using format='jd' would renormalize these values a second time.
    return dict(jd1=jd1, jd2=jd2)


def build_time_input(tier, seed):
    import hashlib

    from astropy.time import Time

    from rastropy.time import Time as Candidate

    from .workloads import Workload

    if tier not in SIZES:
        raise ValueError("datetime64 ingestion uses smoke through huge tiers")
    values = generate(tier, seed)

    def evaluate(cls):
        t = cls(values)
        if t.scale != "utc" or t.format != "datetime64" or t.shape != values.shape:
            raise AssertionError("timestamp metadata changed")
        return dict(jd1=t.jd1, jd2=t.jd2)

    return Workload(
        CASE,
        lambda: evaluate(Time),
        lambda: evaluate(Candidate),
        len(values),
        rtol=0,
        atol=0,
        category="time",
        description="Ingest irregular datetime64[ns] timestamps across the 2016 leap second",
        controls={"direct_erfa": lambda: direct_erfa(values)},
        fixture_metadata=dict(
            rows=len(values),
            first=str(values[0]),
            last=str(values[-1]),
            sha256=hashlib.sha256(values).hexdigest(),
            utc=True,
            observations=False,
            project_votes=0,
        ),
    )
