"""Pre-implementation profile of Python clock conversions on NEOWISE visits."""

import cProfile
import datetime
import pstats
import time
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from astropy.time import Time, TimeDelta

path = Path("benchmark-results/inputs/neowise-y1-k5-0.parquet")
table = next(
    pq.ParquetFile(path).iter_batches(batch_size=65536, columns=["mjd"], use_threads=False)
)
mjd = table.column(0).to_numpy()
t = Time(mjd, format="mjd", scale="utc")
dt = t - t[0]
print("mjd", mjd.min(), mjd.max(), t.size)
for label, fn in [
    ("delta", dt.to_datetime),
    ("time", t.to_datetime),
    ("utc", lambda: t.to_datetime(timezone=datetime.timezone.utc)),
    ("diff", lambda: (t[1:] - t[:-1]).to_datetime()),
]:
    start = time.perf_counter()
    value = fn()
    print(
        label,
        time.perf_counter() - start,
        value[:2],
        value.flags.num,
        value.strides,
        value.base is None,
    )
    if label in ("delta", "time"):
        cls = TimeDelta if label == "delta" else Time
        start = time.perf_counter()
        y = cls(value)
        print(
            "read",
            label,
            time.perf_counter() - start,
            np.max(np.abs(y.jd2 - (dt if label == "delta" else t).jd2)),
        )
p = cProfile.Profile()
p.runcall(dt[:8192].to_datetime)
pstats.Stats(p).strip_dirs().sort_stats("tottime").print_stats(10)
